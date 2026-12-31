FROM apache/airflow:slim-3.4.1-python3.13@sha256:13e3372de201f19738c5be9600b723660a6db75ff837bb86d1b80d6f10ded2e0

RUN pip install --no-cache-dir "apache-airflow[postgres]==${AIRFLOW_VERSION}" \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-3.13.txt"

USER root
RUN install -d -o airflow -g 0 /opt/pumpspread /data /secrets
USER airflow

WORKDIR /opt/pumpspread
COPY --chown=airflow:0 pyproject.toml uv.lock README.md LICENSE ./
RUN env -u VIRTUAL_ENV uv sync --locked --no-dev --no-install-project --no-cache
COPY --chown=airflow:0 src src
COPY --chown=airflow:0 transform transform
RUN env -u VIRTUAL_ENV uv sync --locked --no-dev --no-cache

WORKDIR /opt/airflow
COPY --chown=airflow:0 --chmod=755 airflow/pumpspread.sh /home/airflow/.local/bin/pumpspread
COPY --chown=airflow:0 --chmod=755 airflow/check_dag.sh check_dag.sh
COPY --chown=airflow:0 airflow/dags dags
