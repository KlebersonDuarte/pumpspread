import secrets
from pathlib import Path

path = Path(__file__).with_name(".env")
names = ("POSTGRES_PASSWORD", "AIRFLOW_JWT_SECRET", "AIRFLOW_API_SECRET")
try:
    with path.open("x", encoding="utf-8", newline="\n") as file:
        file.writelines(f"{name}={secrets.token_urlsafe(48)}\n" for name in names)
    print(f"created {path}")
except FileExistsError:
    print(f"kept {path}")
