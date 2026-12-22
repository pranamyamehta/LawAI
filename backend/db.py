"""Local PostgreSQL connection and standalone connectivity check."""

import os

import psycopg


def connect(*, runtime=True) -> psycopg.Connection:
    return psycopg.connect(
        host="127.0.0.1",
        port=os.environ.get("POSTGRES_PORT", "5432"),
        dbname=os.environ["POSTGRES_DB"],
        user="lawai_runtime" if runtime else os.environ["POSTGRES_USER"],
        password=os.environ["LAWAI_APP_PASSWORD" if runtime else "POSTGRES_PASSWORD"],
        connect_timeout=5,
    )


if __name__ == "__main__":
    with connect(runtime=False) as connection:
        print(connection.execute("SELECT 1").fetchone()[0])
