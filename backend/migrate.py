"""Apply ordered SQL migrations atomically with the Compose owner."""

import os
from pathlib import Path

from psycopg import sql

import db


def migrate():
    with db.connect(runtime=False) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(120041)")
        if not conn.execute(
            "SELECT 1 FROM pg_roles WHERE rolname='lawai_runtime'"
        ).fetchone():
            conn.execute(
                sql.SQL("CREATE ROLE lawai_runtime LOGIN PASSWORD {}").format(
                    sql.Literal(os.environ["LAWAI_APP_PASSWORD"])
                )
            )
        unsafe = conn.execute("""SELECT rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb
            OR EXISTS (SELECT 1 FROM pg_auth_members WHERE member=pg_roles.oid)
            FROM pg_roles WHERE rolname='lawai_runtime'""").fetchone()[0]
        if unsafe:
            raise RuntimeError("lawai_runtime must be an unprivileged database role")
        schema = conn.execute("SELECT current_schema()").fetchone()[0]
        conn.execute(
            sql.SQL("GRANT USAGE ON SCHEMA {} TO lawai_runtime").format(
                sql.Identifier(schema)
            )
        )
        conn.execute("CREATE TABLE IF NOT EXISTS migrations (name text PRIMARY KEY)")
        for path in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
            if not conn.execute(
                "SELECT 1 FROM migrations WHERE name=%s", (path.name,)
            ).fetchone():
                conn.execute(path.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO migrations VALUES (%s)", (path.name,))


if __name__ == "__main__":
    migrate()
