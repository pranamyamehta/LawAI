import hashlib
import secrets
from threading import BoundedSemaphore
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import BaseModel, Field, SecretStr

import db
from models import User

router = APIRouter(prefix="/api")
bearer = HTTPBearer(auto_error=False)
# Bound concurrent scrypt memory consumption per worker.
password_slots = BoundedSemaphore(2)


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: SecretStr = Field(min_length=1, max_length=256)


def password_hash(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    with password_slots:
        key = hashlib.scrypt(
            password.encode(),
            salt=bytes.fromhex(salt),
            n=2**17,
            r=8,
            p=1,
            maxmem=256 * 1024**2,
        )
    return f"{salt}:{key.hex()}"


def digest(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


@router.post("/login")
def login(data: Login, response: Response):
    with db.connect(runtime=True) as conn:
        conn.row_factory = dict_row
        conn.execute("SELECT set_config('app.username', %s, true)", (data.username,))
        row = conn.execute(
            "SELECT id, username, password_hash FROM users WHERE username=%s",
            (data.username,),
        ).fetchone()
        salt = row["password_hash"].split(":")[0] if row else None
        candidate = password_hash(data.password.get_secret_value(), salt)
        if not row or not secrets.compare_digest(candidate, row["password_hash"]):
            raise HTTPException(401, "Invalid credentials")
        token = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO sessions (digest,user_id) VALUES (%s,%s)",
            (digest(token), row["id"]),
        )
        response.headers["Cache-Control"] = "no-store"
        return {"access_token": token, "token_type": "bearer", "user": User(**row)}


def authenticated(
    response: Response,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
):
    if not credentials:
        raise HTTPException(401, "Login required")
    with db.connect(runtime=True) as conn:
        conn.row_factory = dict_row
        conn.execute(
            "SELECT set_config('app.digest', %s, true)",
            (digest(credentials.credentials).hex(),),
        )
        if not conn.execute(
            "SELECT 1 FROM sessions WHERE expires_at > now()"
        ).fetchone():
            raise HTTPException(401, "Invalid or expired session")
        response.headers["Cache-Control"] = "no-store"
        yield conn


SessionDB = Annotated[Connection, Depends(authenticated)]


@router.post("/logout", status_code=204)
def logout(conn: SessionDB):
    conn.execute(
        "DELETE FROM sessions WHERE digest=decode(current_setting('app.digest'),'hex')"
    )
