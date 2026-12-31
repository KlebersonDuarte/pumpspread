#!/usr/bin/env bash
exec env -u PYTHONPATH /opt/pumpspread/.venv/bin/pumpspread "$1" --data-dir /data "${@:2}"
