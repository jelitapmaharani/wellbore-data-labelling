"""Small helper so every script connects to PostgreSQL the same way.

Set the DATABASE_URL environment variable to point at your own database, e.g.
    export DATABASE_URL="postgresql://postgres:yourpassword@localhost:5432/wellbore"
"""
import os

import psycopg2

DEFAULT_URL = "postgresql://postgres:postgres@localhost:5432/wellbore"


def database_url():
    return os.environ.get("DATABASE_URL", DEFAULT_URL)


def sqlalchemy_url():
    """Same address, but tells SQLAlchemy to use the psycopg2 driver we installed."""
    return database_url().replace("postgresql://", "postgresql+psycopg2://", 1)


def connect():
    return psycopg2.connect(database_url())


def run_sql_file(conn, path):
    with open(path, encoding="utf-8") as f, conn.cursor() as cur:
        cur.execute(f.read())
    conn.commit()
