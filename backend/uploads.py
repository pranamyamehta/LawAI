"""Matter-scoped, immutable file uploads. No LLM or external parsing service."""

import asyncio
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore
from typing import Annotated, Literal
from urllib.parse import quote, unquote
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from psycopg import errors
from psycopg.types.json import Jsonb
from starlette.concurrency import run_in_threadpool

from auth import SessionDB
from matters import get_matter
from models import Matter

router = APIRouter(prefix="/api/matters/{matter_id}/files")
Access = Annotated[Matter, Depends(get_matter)]
LIMIT = 10 * 1024**2
SLOTS = BoundedSemaphore(2)
STAMP = "DRAFT – FOR ASSOCIATE/PARTNER REVIEW"
TYPES = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpeg": "image/jpeg",
    "jpg": "image/jpeg",
    "eml": "message/rfc822",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def worker_environment(tmp):
    env = {"OMP_THREAD_LIMIT": "1", "TMPDIR": tmp}
    if sys.platform != "win32":
        return {**env, "PATH": "/usr/bin:/bin"}
    root = os.environ["SystemRoot"]
    exe = shutil.which("tesseract.exe") or str(
        Path(os.environ["ProgramFiles"]) / "Tesseract-OCR" / "tesseract.exe"
    )
    return {
        **env,
        "SystemRoot": root,
        "TEMP": tmp,
        "TMP": tmp,
        "PATH": str(Path(root) / "System32"),
        "LAWAI_OCR_EXE": exe,
    }


def extract(data, ext):
    # Never inherit credentials, use a shell or pass user-controlled paths.
    with TemporaryDirectory() as tmp:
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    str(Path(__file__).with_name("extract.py").resolve()),
                    ext,
                ],
                input=data,
                check=False,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                cwd=tmp,
                env=worker_environment(tmp),
                timeout=45,
            )
        except subprocess.TimeoutExpired:
            raise HTTPException(422, "Processing time limit exceeded") from None
    if result.returncode == 2:
        raise HTTPException(503, "OCR unavailable or timed out")
    if result.returncode:
        raise HTTPException(422, "Invalid, unsupported or overly complex document")
    return json.loads(result.stdout)


def store(conn, matter, document_id, kind, name, ext, data):
    if (
        document_id
        and not conn.execute(
            "SELECT 1 FROM documents WHERE matter_id=%s AND id=%s",
            (matter, document_id),
        ).fetchone()
    ):
        raise HTTPException(404, "Document not found")
    parts = extract(data, ext)
    status = "ILLEGIBLE" if any(p["status"] == "ILLEGIBLE" for p in parts) else "READY"
    try:
        if not document_id:
            document_id = conn.execute(
                "INSERT INTO documents (matter_id,name) VALUES (%s,%s) RETURNING id",
                (matter, name),
            ).fetchone()["id"]
        # Serialize revisions of this document without granting UPDATE on prior versions.
        conn.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
            (f"{matter}/{document_id}",),
        )
        row = conn.execute(
            """
            INSERT INTO document_versions
                (matter_id,document_id,kind,filename,processing_status,byte_size,version)
            SELECT %s,%s,%s,%s,%s,%s,coalesce(max(version),0)+1 FROM document_versions
            WHERE matter_id=%s AND document_id=%s RETURNING *
        """,
            (matter, document_id, kind, name, status, len(data), matter, document_id),
        ).fetchone()
        conn.execute(
            "INSERT INTO version_files VALUES (%s,%s,%s,%s)",
            (matter, row["id"], data, Jsonb(parts)),
        )
        conn.execute(
            """INSERT INTO audit_logs (matter_id,user_id,action)
                        SELECT matter_id,user_id,%s FROM memberships WHERE matter_id=%s""",
            (f"uploaded:{row['id']}", matter),
        )
    except errors.InsufficientPrivilege:
        raise HTTPException(404, "Matter not found") from None
    return {"stamp": STAMP, **row}


@router.post("", status_code=201)
async def upload(
    request: Request,
    matter: Access,
    conn: SessionDB,
    kind: Literal["draft", "conformed", "executed", "tracker", "registry"],
    document_id: UUID | None = None,
):
    name = unquote(request.headers.get("x-filename", ""))
    if not name.isprintable() or len(name) > 200 or "/" in name or "\\" in name:
        raise HTTPException(400, "Invalid filename")
    ext = Path(name).suffix[1:].lower()
    mime = request.headers.get("content-type", "").split(";")[0].lower()
    if ext not in TYPES or mime not in ("", "application/octet-stream", TYPES[ext]):
        raise HTTPException(415, "Unsupported or mismatched file type")
    length = request.headers.get("content-length")
    if length and (not length.isdecimal() or len(length) > 10 or int(length) > LIMIT):
        raise HTTPException(413, "Maximum file size is 10 MiB")
    if not SLOTS.acquire(blocking=False):
        raise HTTPException(429, "Processors busy. Please retry.")
    try:
        data = bytearray()
        async with asyncio.timeout(60):
            async for chunk in request.stream():
                if len(data) + len(chunk) > LIMIT:
                    raise HTTPException(413, "Maximum file size is 10 MiB")
                data.extend(chunk)
        if not data:
            raise HTTPException(400, "Empty file")
        return await run_in_threadpool(
            store, conn, matter.id, document_id, kind, name, ext, bytes(data)
        )
    except TimeoutError:
        raise HTTPException(408, "Upload timed out") from None
    finally:
        SLOTS.release()


@router.get("/{version_id}")
def extracted(version_id: UUID, matter: Access, conn: SessionDB):
    row = conn.execute(
        """SELECT v.*, f.segments FROM document_versions v
        JOIN version_files f ON f.matter_id=v.matter_id AND f.version_id=v.id
        WHERE v.matter_id=%s AND v.id=%s""",
        (matter.id, version_id),
    ).fetchone()
    if not row:
        raise HTTPException(404, "File not found")
    return {"stamp": STAMP, "untrusted": True, **row}


@router.get("/{version_id}/download")
def download(version_id: UUID, matter: Access, conn: SessionDB):
    row = conn.execute(
        """SELECT v.filename, f.original FROM document_versions v
        JOIN version_files f ON f.matter_id=v.matter_id AND f.version_id=v.id
        WHERE v.matter_id=%s AND v.id=%s""",
        (matter.id, version_id),
    ).fetchone()
    if not row:
        raise HTTPException(404, "File not found")
    return Response(
        row["original"],
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": "attachment; filename*=UTF-8''"
            + quote(row["filename"], safe=""),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
