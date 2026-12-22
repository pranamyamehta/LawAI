"""Local PostgreSQL connection and standalone connectivity check."""

import os

import psycopg


def connect() -> psycopg.Connection:
    return psycopg.connect(
        host="127.0.0.1",
        port=os.environ.get("POSTGRES_PORT", "5432"),
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        connect_timeout=5,
    )


if __name__ == "__main__":
    with connect() as connection:
        print(connection.execute("SELECT 1").fetchone()[0])
