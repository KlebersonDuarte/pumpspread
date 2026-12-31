import json
from datetime import timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

with DAG(
    dag_id="fuel_price_history",
    description="Loads every half-year of the ANP survey since 2004 and exports the results",
    schedule=None,
    catchup=False,
    max_active_runs=1,
    default_args={
        "retries": 4,
        "retry_delay": timedelta(minutes=1),
        "retry_exponential_backoff": True,
        "max_retry_delay": timedelta(minutes=15),
    },
):
    list_half_years = BashOperator(
        task_id="list_half_years",
        bash_command="pumpspread half-years",
        output_processor=json.loads,
        execution_timeout=timedelta(minutes=5),
    )

    load_half_year = BashOperator.partial(
        task_id="load_half_year",
        bash_command='pumpspread ingest --tier half_year --period "$PERIOD"',
        append_env=True,
        max_active_tis_per_dag=1,
        map_index_template="{{ task.env['PERIOD'] }}",
        execution_timeout=timedelta(minutes=10),
    ).expand(env=list_half_years.output.map(lambda period: {"PERIOD": period}))

    calculate = BashOperator(
        task_id="calculate",
        bash_command=(
            'output="/data/history/$(date -u +%Y%m%d-%H%M%S)" && '
            'pumpspread update --stored --output "$output" && echo "$output"'
        ),
        execution_timeout=timedelta(minutes=30),
    )

    check_attention = BashOperator(
        task_id="check_attention",
        bash_command='! cat "$OUTPUT/attention.txt"',
        env={"OUTPUT": "{{ ti.xcom_pull(task_ids='calculate') }}"},
        append_env=True,
        retries=0,
    )

    load_half_year >> calculate >> check_attention
