"""Matter-scoped checks and internal gate decisions, independent of model reviews."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg import errors
from psycopg.types.json import Jsonb
from pydantic import StrictBool, StringConstraints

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


def require_partner(matter: Access):
    if matter.role != Role.PARTNER:
        raise HTTPException(403, "Only a matter partner can perform this action")
    return matter


Partner = Annotated[Matter, Depends(require_partner)]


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
            FROM memberships WHERE matter_id=%s AND role='partner'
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
def waive_check(run_id: UUID, key: str, body: Waiver, matter: Partner, conn: SessionDB):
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
def waive_finding(code: str, body: Waiver, matter: Partner, conn: SessionDB):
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


class Decision(Inputs):
    approved: StrictBool
    risk: Literal["Low", "Medium", "High", "Critical"]


@router.post("/findings/{code}/decisions", status_code=201)
def decide(code: str, body: Decision, matter: Partner, conn: SessionDB):
    """Review the draft only. Never change verification status or waive a gate."""
    try:
        event = conn.execute(
            """
            INSERT INTO approvals (matter_id,user_id,finding_code,approved,risk,created_at)
            SELECT f.matter_id,m.user_id,f.code,%s,%s,clock_timestamp()
            FROM findings f JOIN memberships m ON m.matter_id=f.matter_id
            WHERE f.matter_id=%s AND f.code=%s AND m.role='partner'
            RETURNING *""",
            (body.approved, body.risk, matter.id, code),
        ).fetchone()
    except errors.InsufficientPrivilege:
        raise HTTPException(409, "Cannot approve with an unresolved gate") from None
    if not event:
        raise HTTPException(404, "Finding not found")
    conn.execute(
        "INSERT INTO audit_logs (matter_id,user_id,action) VALUES (%s,%s,%s)",
        (matter.id, event["user_id"], f"decision:{event['id']}:{code}"),
    )
    return {"stamp": STAMP, "decision": event}


@router.get("/check-gates")
def check_gates(matter: Access, conn: SessionDB):
    items = conn.execute(
        """
        SELECT r.id, r.created_at, c.key, c.value AS outcome, a.reason
        FROM check_runs r CROSS JOIN LATERAL jsonb_each(r.checks) c
        LEFT JOIN audit_logs a ON a.matter_id=r.matter_id AND a.check_run_id=r.id
            AND a.check_key=c.key
        WHERE r.matter_id=%s AND c.value->>'gate'='BLOCKED_PENDING_EVIDENCE'
        ORDER BY r.created_at DESC, c.key""",
        (matter.id,),
    ).fetchall()
    return {"stamp": STAMP, "items": items}


@router.get("/checks")
def check_history(matter: Access, conn: SessionDB):
    rows = conn.execute(
        """SELECT id,created_at FROM check_runs WHERE matter_id=%s
                          ORDER BY created_at DESC,id DESC""",
        (matter.id,),
    ).fetchall()
    return {"stamp": STAMP, "items": rows}
