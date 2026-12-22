"""Matter-scoped checks and internal gate decisions, independent of model reviews."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg import errors
from psycopg.types.json import Jsonb
from pydantic import StringConstraints

from auth import SessionDB
from matters import get_matter
from models import Matter, Role
from reconcile import BLOCKED, Facts, Inputs, reconcile

router = APIRouter(prefix="/api/matters/{matter_id}")
Access = Annotated[Matter, Depends(get_matter)]
STAMP = "DRAFT – FOR ASSOCIATE/PARTNER REVIEW"


class Waiver(Inputs):
    reason: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=1000, pattern=r"^[^\x00]+$"
        ),
    ]


def require_lead(matter: Access):
    if matter.role not in (Role.PARTNER, Role.DEAL_LEAD):
        raise HTTPException(
            403, "Only a matter partner or deal lead may waive an internal gate"
        )
    return matter


Lead = Annotated[Matter, Depends(require_lead)]


@router.post("/checks", status_code=201)
def run_checks(facts: Facts, matter: Access, conn: SessionDB):
    result = reconcile(facts)
    run = conn.execute(
        """INSERT INTO check_runs (matter_id,user_id,facts,checks)
        SELECT matter_id,user_id,%s,%s FROM memberships WHERE matter_id=%s
        RETURNING id,created_at""",
        (Jsonb(facts.model_dump(mode="json")), Jsonb(result), matter.id),
    ).fetchone()
    if not run:
        raise HTTPException(404, "Matter not found")
    return {"stamp": STAMP, **run, "checks": result, "waivers": []}


@router.get("/checks/{run_id}")
def read_checks(run_id: UUID, matter: Access, conn: SessionDB):
    run = conn.execute(
        """SELECT id,created_at,facts,checks FROM check_runs
        WHERE matter_id=%s AND id=%s""",
        (matter.id, run_id),
    ).fetchone()
    if not run:
        raise HTTPException(404, "Check run not found")
    waivers = conn.execute(
        """SELECT check_key,user_id,created_at,reason FROM audit_logs
        WHERE matter_id=%s AND check_run_id=%s ORDER BY created_at""",
        (matter.id, run_id),
    ).fetchall()
    return {"stamp": STAMP, **run, "waivers": waivers}


def record_waiver(conn, matter_id, reason, *, run_id=None, key=None, code=None):
    try:
        event = conn.execute(
            """INSERT INTO audit_logs
            (matter_id,user_id,action,check_run_id,check_key,finding_code,reason)
            SELECT matter_id,user_id,'internal_gate_waived',%s,%s,%s,%s
            FROM memberships WHERE matter_id=%s AND role IN ('partner','deal_lead')
            RETURNING *""",
            (run_id, key, code, reason, matter_id),
        ).fetchone()
    except errors.UniqueViolation:
        raise HTTPException(409, "Gate already waived") from None
    except errors.InsufficientPrivilege:
        raise HTTPException(403, "Waiver not authorized") from None
    if not event:
        raise HTTPException(403, "Waiver not authorized")
    return {
        "stamp": STAMP,
        "internal_gate": "WAIVED",
        "defect_cured": False,
        "audit": event,
    }


@router.post("/checks/{run_id}/{key}/waive", status_code=201)
def waive_check(run_id: UUID, key: str, body: Waiver, matter: Lead, conn: SessionDB):
    row = conn.execute(
        """SELECT checks -> %s::text AS item FROM check_runs
                        WHERE matter_id=%s AND id=%s""",
        (key, matter.id, run_id),
    ).fetchone()
    if not row or not row["item"]:
        raise HTTPException(404, "Check not found")
    if row["item"]["gate"] != BLOCKED:
        raise HTTPException(409, "Check has no blocked gate")
    return record_waiver(conn, matter.id, body.reason, run_id=run_id, key=key)


@router.post("/findings/{code}/waive", status_code=201)
def waive_finding(code: str, body: Waiver, matter: Lead, conn: SessionDB):
    row = conn.execute(
        """SELECT verification_status FROM findings
                         WHERE matter_id=%s AND code=%s""",
        (matter.id, code),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Finding not found")
    if row["verification_status"] not in ("CONFLICTED", "MISSING"):
        raise HTTPException(409, "Finding has no blocked gate")
    return record_waiver(conn, matter.id, body.reason, code=code)
