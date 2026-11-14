"""Export docs/schema.sql with the PostgreSQL 18 pg_dump (DATA-03 deliverable).

Reads DATABASE_URL from the git-ignored env file through python-dotenv and passes the
connection to pg_dump through PG* environment variables, so the password never appears
on a command line, in output or in the exported file.
Run: uv run python tools/export_schema.py
"""
import os
import re
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

EXPECTED = {"users", "devices", "rooms", "sensors", "rules", "settings", "readings", "events", "alerts"}


def pg_dump_path():
    prefix = subprocess.run(
        ["brew", "--prefix", "postgresql@18"], capture_output=True, text=True, check=True
    ).stdout.strip()
    return str(Path(prefix) / "bin" / "pg_dump")


def main():
    raw = os.environ.get("DATABASE_URL")
    if not raw:
        print("Falta DATABASE_URL: defínelo en .env (ver .env.example)", file=sys.stderr)
        raise SystemExit(2)
    url = make_url(raw)
    env = dict(os.environ)
    env.update(
        PGHOST=url.host or "localhost",
        PGPORT=str(url.port or 5432),
        PGUSER=url.username or "",
        PGDATABASE=url.database or "",
    )
    if url.password:
        env["PGPASSWORD"] = url.password
    out = ROOT / "docs" / "schema.sql"
    subprocess.run(
        [pg_dump_path(), "--schema-only", "--no-owner", "--no-privileges", "--file", str(out)],
        env=env,
        check=True,
    )
    text = out.read_text(encoding="utf-8")
    tables = set(re.findall(r"^CREATE TABLE public[.](\w+) [(]", text, re.M))
    assert tables == EXPECTED, sorted(tables)
    assert "CREATE UNIQUE INDEX uq_alert_open" in text and "PostgreSQL database dump" in text
    for secret in filter(None, [url.password]):
        assert secret not in text
    assert "casa:" not in text
    print("schema ok", len(tables), "tablas")


if __name__ == "__main__":
    main()
