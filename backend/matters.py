from typing import Annotated, Generic, TypeVar
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg import sql
from pydantic import BaseModel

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
