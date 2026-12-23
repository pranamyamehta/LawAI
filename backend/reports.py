"""Export one authenticated matter snapshot. Never fetch file bytes or OCR text."""

from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response

from auth import SessionDB
from matters import get_matter
from models import Matter
from report_docx import render

router = APIRouter(prefix="/api/matters/{matter_id}")
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

# A single statement keeps the register, links, decisions and gates consistent
# under READ COMMITTED. RLS also scopes every relation to the current member.
SNAPSHOT = """
SELECT m.name, statement_timestamp() AS generated,
ARRAY(SELECT to_jsonb(vs) FROM (
    SELECT d.name,d.id AS document_id,v.id AS version_id,v.version,v.kind,
           v.filename,v.processing_status,
           ARRAY(SELECT jsonb_build_object('reference',s->>'reference','status',s->>'status')
                 FROM jsonb_array_elements(f.segments) s) AS parts
    FROM documents d LEFT JOIN document_versions v ON (v.matter_id,v.document_id)=(d.matter_id,d.id)
    LEFT JOIN version_files f ON (f.matter_id,f.version_id)=(v.matter_id,v.id)
    WHERE d.matter_id=m.id ORDER BY d.name,d.id,v.version
) vs) AS inventory,
ARRAY(SELECT to_jsonb(f) || jsonb_build_object('risk',(
          SELECT a.risk FROM approvals a WHERE a.matter_id=m.id AND a.finding_code=f.code
          ORDER BY a.created_at DESC,a.id DESC LIMIT 1))
      FROM findings f WHERE f.matter_id=m.id ORDER BY length(code),code) AS findings,
ARRAY(SELECT to_jsonb(r) FROM rfis r WHERE r.matter_id=m.id ORDER BY length(code),code) AS rfis,
ARRAY(SELECT to_jsonb(l) FROM finding_rfis l WHERE l.matter_id=m.id
      ORDER BY finding_code,rfi_code) AS links,
ARRAY(SELECT jsonb_build_object('id',r.id,'created_at',r.created_at,'result',r.result-'findings')
      FROM reviews r WHERE r.matter_id=m.id ORDER BY created_at DESC,id DESC) AS reviews,
ARRAY(SELECT to_jsonb(c) FROM check_runs c WHERE c.matter_id=m.id
      ORDER BY created_at DESC,id DESC) AS runs,
ARRAY(SELECT to_jsonb(a) FROM audit_logs a WHERE a.matter_id=m.id
      AND action='internal_gate_waived' ORDER BY created_at,id) AS waivers
FROM matters m WHERE m.id=%s
"""


@router.get(
    "/report.docx", responses={200: {"content": {DOCX: {}}}}, response_class=Response
)
def export(matter: Annotated[Matter, Depends(get_matter)], conn: SessionDB):
    data = conn.execute(SNAPSHOT, (matter.id,)).fetchone()
    if not data:
        raise HTTPException(404, "Matter not found")
    export_id = uuid4()
    content = render(data, export_id)
    event = conn.execute(
        """INSERT INTO audit_logs (matter_id,user_id,action)
           SELECT matter_id,user_id,%s FROM memberships WHERE matter_id=%s RETURNING id""",
        (f"report_exported:{export_id}", matter.id),
    ).fetchone()
    if not event:
        raise HTTPException(404, "Matter not found")
    conn.commit()
    return Response(
        content,
        media_type=DOCX,
        headers={
            "Content-Disposition": f'attachment; filename="LawAI-{matter.id}.docx"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
