from typing import Annotated, Generic, TypeVar
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg import sql
from pydantic import BaseModel, Field, StringConstraints

from auth import SessionDB
from models import (
    RFI,
    Approval,
    AuditLog,
    Document,
    DocumentVersion,
    Finding,
    FindingRFI,
    Matter,
)

router = APIRouter(prefix="/api/matters")
# Membership RLS resolves the caller and excludes revoked assignments.
VISIBLE = (
    "SELECT m.id, m.name, a.role FROM matters m JOIN memberships a ON a.matter_id=m.id"
)


@router.get("")
def list_matters(conn: SessionDB) -> list[Matter]:
    return conn.execute(VISIBLE + " ORDER BY m.id").fetchall()


@router.get("/{matter_id}")
def get_matter(matter_id: UUID, conn: SessionDB) -> Matter:
    row = conn.execute(VISIBLE + " WHERE m.id=%s", (matter_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Matter not found")
    return Matter(**row)


T = TypeVar("T")


class Collection(BaseModel, Generic[T]):
    stamp: str = "DRAFT – FOR ASSOCIATE/PARTNER REVIEW"
    items: list[T]


def register_collection(table, model):
    query = sql.SQL("SELECT * FROM {} WHERE matter_id=%s").format(sql.Identifier(table))

    if model is Finding:
        query = sql.SQL("""
            SELECT f.*, EXISTS (
                SELECT 1 FROM audit_logs a
                WHERE a.matter_id=f.matter_id AND a.finding_code=f.code
                  AND a.action='internal_gate_waived'
            ) AS internal_gate_waived
            FROM findings f WHERE f.matter_id=%s
        """)

    @router.get(
        "/{matter_id}/" + table.replace("_", "-"),
        response_model=Collection[model],
        name="list_" + table,
    )
    def collection(matter: Annotated[Matter, Depends(get_matter)], conn: SessionDB):
        return {"items": conn.execute(query, (matter.id,)).fetchall()}


for table, model in [
    ("documents", Document),
    ("document_versions", DocumentVersion),
    ("findings", Finding),
    ("rfis", RFI),
    ("finding_rfis", FindingRFI),
    ("approvals", Approval),
    ("audit_logs", AuditLog),
]:
    register_collection(table, model)


class DraftRequest(BaseModel, extra="forbid"):
    request: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=2000, pattern=r"^[^\x00]+$"
        ),
    ]
    findings: list[Annotated[str, Field(pattern=r"^DD-[0-9]{2,}$")]] = Field(
        min_length=1, max_length=100
    )


@router.post("/{matter_id}/rfis", status_code=201)
def draft_request(
    body: DraftRequest, matter: Annotated[Matter, Depends(get_matter)], conn: SessionDB
):
    """Create a linked draft for the local report. Nothing is sent externally."""
    conn.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended(%s,2))", (str(matter.id),)
    )
    codes = sorted(set(body.findings))
    found = conn.execute(
        "SELECT code FROM findings WHERE matter_id=%s AND code=ANY(%s)",
        (matter.id, codes),
    ).fetchall()
    if len(found) != len(codes):
        raise HTTPException(404, "Finding not found in this matter")
    last = conn.execute(
        "SELECT coalesce(max(substring(code from 5)::numeric),0) AS n FROM rfis WHERE matter_id=%s",
        (matter.id,),
    ).fetchone()["n"]
    code = f"RFI-{int(last) + 1:02d}"
    conn.execute(
        "INSERT INTO rfis(matter_id,code,request) VALUES (%s,%s,%s)",
        (matter.id, code, body.request),
    )
    conn.execute(
        """INSERT INTO finding_rfis(matter_id,finding_code,rfi_code)
        SELECT matter_id,code,%s FROM findings WHERE matter_id=%s AND code=ANY(%s)""",
        (code, matter.id, codes),
    )
    event = conn.execute(
        """INSERT INTO audit_logs(matter_id,user_id,action)
        SELECT matter_id,user_id,%s FROM memberships WHERE matter_id=%s RETURNING id""",
        (f"rfi_drafted:{code}", matter.id),
    ).fetchone()
    if not event:
        raise HTTPException(404, "Matter not found")
    return {"stamp": "DRAFT – FOR ASSOCIATE/PARTNER REVIEW", "code": code}
