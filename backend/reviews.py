"""Authenticated, atomic matter reviews."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg import errors
from psycopg.types.json import Jsonb

from auth import SessionDB
from llm import ProviderError, RateLimited, ReviewClient, get_client
from matters import get_matter
from models import Matter
from review import review

router = APIRouter(prefix="/api/matters/{matter_id}/reviews")
Access = Annotated[Matter, Depends(get_matter)]


def snapshot(conn, matter_id):
    # One statement binds aliases to immutable segments. Never load original bytes.
    with conn.cursor(name="evidence") as cursor:
        cursor.itersize = 10
        cursor.execute(
            """
            SELECT v.id,v.document_id,v.version,v.kind,v.filename,s.segment,s.ordinal
            FROM document_versions v JOIN version_files f
              ON (f.matter_id,f.version_id)=(v.matter_id,v.id)
            CROSS JOIN LATERAL jsonb_array_elements(f.segments)
                WITH ORDINALITY AS s(segment,ordinal)
            WHERE v.matter_id=%s
            ORDER BY v.document_id,v.version DESC,s.ordinal LIMIT 501
            """,
            (matter_id,),
        )
        rows = []
        chars = 0
        for row in cursor:
            chars += len(row["segment"]["text"])
            if chars > 120_000 or len(rows) >= 500:
                raise HTTPException(
                    413, "Review exceeds 500 segments or 120,000 characters"
                )
            rows.append(row)
    return rows


def save(conn, matter_id, result):
    conn.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended(%s,1))", (str(matter_id),)
    )
    last = conn.execute(
        "SELECT coalesce(max(substring(code from 4)::bigint),0) AS number FROM findings WHERE matter_id=%s",
        (matter_id,),
    ).fetchone()["number"]
    for number, item in enumerate(result["findings"], last + 1):
        item["code"] = f"DD-{number:02d}"
    run = conn.execute(
        """INSERT INTO reviews (matter_id,user_id,result)
        SELECT matter_id,user_id,%s FROM memberships WHERE matter_id=%s
        RETURNING id,created_at""",
        (Jsonb(result), matter_id),
    ).fetchone()
    if not run:
        raise HTTPException(404, "Matter not found")
    for item in result["findings"]:
        conn.execute(
            """INSERT INTO findings
            (matter_id,review_id,code,workstream,summary,version_id,evidence_tier,
             verification_status,statute_tag,citations)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (
                matter_id,
                run["id"],
                item["code"],
                item["workstream"],
                item["summary"],
                item["version_id"],
                item["evidence_tier"],
                item["verification_status"],
                item["statute_tag"],
                Jsonb(item["citations"]),
            ),
        )
    conn.execute(
        """INSERT INTO audit_logs (matter_id,user_id,action)
                    SELECT matter_id,user_id,%s FROM memberships WHERE matter_id=%s""",
        (f"reviewed:{run['id']}", matter_id),
    )
    return {**run, **result}


@router.post("", status_code=201)
def start_review(
    matter: Access,
    conn: SessionDB,
    client: Annotated[ReviewClient, Depends(get_client)],
):
    rows = snapshot(conn, matter.id)
    try:
        result = review(rows, client)
    except RateLimited as exc:
        raise HTTPException(
            429, str(exc), headers={"Retry-After": str(exc.seconds)}
        ) from None
    except ProviderError as exc:
        raise HTTPException(503, str(exc)) from None
    except (ValueError, RecursionError):
        raise HTTPException(
            502, "Invalid review output or unsupported citation"
        ) from None
    try:
        return save(conn, matter.id, result)
    except errors.InsufficientPrivilege:
        raise HTTPException(404, "Matter not found") from None


@router.get("/{review_id}")
def read_review(review_id: UUID, matter: Access, conn: SessionDB):
    row = conn.execute(
        """SELECT id,created_at,result FROM reviews
        WHERE matter_id=%s AND id=%s""",
        (matter.id, review_id),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Review not found")
    return {"id": row["id"], "created_at": row["created_at"], **row["result"]}


@router.get("")
def review_history(matter: Access, conn: SessionDB):
    rows = conn.execute(
        """SELECT id,created_at FROM reviews WHERE matter_id=%s
                          ORDER BY created_at DESC,id DESC""",
        (matter.id,),
    ).fetchall()
    return {"stamp": "DRAFT – FOR ASSOCIATE/PARTNER REVIEW", "items": rows}
