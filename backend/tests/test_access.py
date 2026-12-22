from uuid import uuid4

import httpx
import psycopg
import pytest
from psycopg import sql

import db
from auth import digest, password_hash
from main import app
from migrate import migrate
from models import Role

TABLES = [
    "documents",
    "document_versions",
    "findings",
    "rfis",
    "finding_rfis",
    "approvals",
    "audit_logs",
]
PASSWORD = "synthetic-test-password"
pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module")
def dataset():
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
            hashed = password_hash(PASSWORD)
            data = {}
            with db.connect(runtime=False) as conn:
                for role in Role:
                    user, matter, doc = uuid4(), uuid4(), uuid4()
                    data[role] = (user, matter, doc)
                    conn.execute(
                        "INSERT INTO users VALUES (%s,%s,%s)",
                        (user, role.value, hashed),
                    )
                    conn.execute(
                        "INSERT INTO matters VALUES (%s,%s)", (matter, role.value)
                    )
                    conn.execute(
                        "INSERT INTO memberships VALUES (%s,%s,%s)",
                        (matter, user, role.value),
                    )
                    conn.execute(
                        "INSERT INTO documents VALUES (%s,%s,'synthetic')",
                        (matter, doc),
                    )
                    conn.execute(
                        """INSERT INTO document_versions (matter_id,document_id,version,kind)
                                    VALUES (%s,%s,1,'draft')""",
                        (matter, doc),
                    )
                    for i in ("01", "02"):
                        conn.execute(
                            """INSERT INTO findings (matter_id,code,summary,evidence_tier)
                                        VALUES (%s,%s,'sample','EXCERPT')""",
                            (matter, "DD-" + i),
                        )
                        conn.execute(
                            "INSERT INTO rfis VALUES (%s,%s,'sample')",
                            (matter, "RFI-" + i),
                        )
                    conn.execute(
                        """INSERT INTO finding_rfis
                                    SELECT %s,f.code,r.code FROM findings f CROSS JOIN rfis r
                                    WHERE f.matter_id=%s AND r.matter_id=%s""",
                        (matter, matter, matter),
                    )
                    conn.execute(
                        """INSERT INTO approvals (matter_id,finding_code,user_id,approved)
                                    VALUES (%s,'DD-01',%s,false)""",
                        (matter, user),
                    )
                    conn.execute(
                        "INSERT INTO audit_logs (matter_id,user_id,action) VALUES (%s,%s,'test')",
                        (matter, user),
                    )
            yield data
    finally:
        with original(runtime=False) as owner:
            owner.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))


@pytest.fixture
async def client(dataset):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


async def login(client, role):
    result = await client.post(
        "/api/login", json={"username": role.value, "password": PASSWORD}
    )
    assert result.status_code == 200
    assert "password_hash" not in result.text
    token = result.json()["access_token"]
    client.headers["Authorization"] = "Bearer " + token
    return token


@pytest.mark.parametrize("role", list(Role))
async def test_matter_isolation(client, dataset, role):
    token = await login(client, role)
    _, own, _ = dataset[role]
    visible = (await client.get("/api/matters")).json()
    assert visible == [{"id": str(own), "name": role.value, "role": role.value}]
    for _, matter, _ in dataset.values():
        root = f"/api/matters/{matter}"
        detail = await client.get(root)
        assert detail.status_code == (200 if matter == own else 404)
        for table in TABLES:
            result = await client.get(root + "/" + table.replace("_", "-"))
            if matter != own:
                assert result.status_code == 404
                assert str(matter) not in result.text
            else:
                rows = result.json()["items"]
                assert {r["matter_id"] for r in rows} == {str(own)}
                if table == "finding_rfis":
                    assert len(rows) == 4

    # Deliberately omit WHERE to exercise PostgreSQL independently of HTTP filters.
    with db.connect(runtime=True) as conn:
        assert not conn.execute("SELECT * FROM matters").fetchall()
        conn.execute(
            "SELECT set_config('app.digest', %s, true)", (digest(token).hex(),)
        )
        for table in TABLES + ["memberships"]:
            query = sql.SQL("SELECT DISTINCT matter_id FROM {}").format(
                sql.Identifier(table)
            )
            assert conn.execute(query).fetchall() == [(own,)]
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("DELETE FROM audit_logs")


async def test_authentication(client):
    assert (await client.get("/api/matters")).status_code == 401
    client.headers["Authorization"] = "Bearer invalid"
    assert (await client.get("/api/matters")).status_code == 401
    bad = await client.post(
        "/api/login", json={"username": "partner", "password": "wrong"}
    )
    assert bad.status_code == 401
    await login(client, Role.PARTNER)
    assert (await client.post("/api/logout")).status_code == 204
    assert (await client.get("/api/matters")).status_code == 401
    token = await login(client, Role.PARTNER)
    with db.connect(runtime=False) as conn:
        conn.execute(
            "UPDATE sessions SET expires_at=now() WHERE digest=%s", (digest(token),)
        )
    assert (await client.get("/api/matters")).status_code == 401


async def test_live_membership(client, dataset):
    user, own, _ = dataset[Role.ASSOCIATE]
    other = dataset[Role.PARTNER][1]
    await login(client, Role.ASSOCIATE)
    try:
        with db.connect(runtime=False) as conn:
            conn.execute(
                "INSERT INTO memberships VALUES (%s,%s,'deal_lead')", (other, user)
            )
        assert (await client.get(f"/api/matters/{other}")).json()["role"] == "deal_lead"
        for matter in (other, own):
            response = await client.get(f"/api/matters/{matter}/findings")
            assert {r["matter_id"] for r in response.json()["items"]} == {str(matter)}
        with db.connect(runtime=False) as conn:
            conn.execute(
                "UPDATE memberships SET active=false WHERE matter_id=%s AND user_id=%s",
                (other, user),
            )
        assert (await client.get(f"/api/matters/{other}/findings")).status_code == 404
        assert (await client.get(f"/api/matters/{own}")).status_code == 200
    finally:
        with db.connect(runtime=False) as conn:
            conn.execute(
                "DELETE FROM memberships WHERE matter_id=%s AND user_id=%s",
                (other, user),
            )


def test_foreign_keys(dataset):
    _, own, _ = dataset[Role.ASSOCIATE]
    _, other, doc = dataset[Role.PARTNER]
    with db.connect(runtime=False) as conn:
        conn.execute("INSERT INTO rfis VALUES (%s,'RFI-99','sample')", (other,))
        with pytest.raises(psycopg.errors.ForeignKeyViolation), conn.transaction():
            conn.execute(
                "INSERT INTO finding_rfis VALUES (%s,'DD-01','RFI-99')", (own,)
            )
        with pytest.raises(psycopg.errors.ForeignKeyViolation), conn.transaction():
            conn.execute(
                "INSERT INTO document_versions (matter_id,document_id,version,kind) VALUES (%s,%s,2,'draft')",
                (own, doc),
            )
