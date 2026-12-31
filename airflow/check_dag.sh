#!/usr/bin/env bash
set -euo pipefail
airflow dags reserialize
test "$(airflow dags list-import-errors --output json)" = "[]"
airflow tasks list fuel_price_history | grep --quiet load_half_year
pumpspread update --help > /dev/null
