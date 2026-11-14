"""Prove the venv's psycopg reaches the local PostgreSQL server (test database).

Prints only the server version and database name, never the URL or password.
Run: uv run python tools/check_postgres.py
"""
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg import pq

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

assert psycopg.__version__ == "3.3.9" and pq.__impl__ == "binary", (psycopg.__version__, pq.__impl__)
conn = psycopg.connect(os.environ["TEST_DATABASE_URL"].replace("+psycopg", "", 1))
version = conn.info.server_version
dbname = conn.info.dbname
conn.close()
assert version >= 180000 and dbname == "casa_test", (version, dbname)
print("postgres ok", version, dbname)
