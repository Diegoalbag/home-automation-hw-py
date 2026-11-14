"""Engine factory for the local PostgreSQL server (DEC-05).

The URL comes only from DATABASE_URL (no default, no credentials in code) and must use
the postgresql+psycopg driver. Nothing here prints, logs or embeds the URL, because it
carries the password. PostgreSQL enforces foreign keys natively: no pragmas needed.
"""
import os

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

DRIVER = "postgresql+psycopg"


def make_engine(url=None):
    url = url or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("Falta DATABASE_URL: defínelo en .env (ver .env.example)")
    try:
        driver = make_url(url).drivername
    except Exception:
        # Never chain the original error: its text may quote the URL.
        raise ValueError("DATABASE_URL no es una URL válida; debe usar postgresql+psycopg://") from None
    if driver != DRIVER:
        raise ValueError("DATABASE_URL debe usar postgresql+psycopg://")
    return create_engine(url, pool_pre_ping=True)


def make_sessionmaker(engine):
    return sessionmaker(engine, expire_on_commit=False)
