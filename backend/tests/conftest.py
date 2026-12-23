"""Module-local PostgreSQL schemas with production migrations and RLS."""

from uuid import uuid4

import pytest
from psycopg import sql

import db
from migrate import migrate


@pytest.fixture(scope="module")
def isolated_db():
    schema = sql.Identifier("test_" + uuid4().hex)
    original = db.connect
    with original(runtime=False) as owner:
        owner.execute(sql.SQL("CREATE SCHEMA {}").format(schema))

    def isolated(**kwargs):
        conn = original(**kwargs)
        conn.execute(sql.SQL("SET search_path TO {}").format(schema))
        return conn

    try:
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(db, "connect", isolated)
            migrate()
            migrate()
            yield
    finally:
        with original(runtime=False) as owner:
            owner.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))
