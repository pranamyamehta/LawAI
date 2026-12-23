from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel


class Role(StrEnum):
    ASSOCIATE = "associate"
    PARTNER = "partner"
    DEAL_LEAD = "deal_lead"


class Evidence_Tier(StrEnum):
    EXCERPT = "EXCERPT"
    EXECUTED_DOC = "EXECUTED_DOC"
    REGISTRY = "REGISTRY"
    MGMT_CLAIM = "MGMT_CLAIM"


class Verification_Status(StrEnum):
    VERIFIED = "VERIFIED"
    UNVERIFIED = "UNVERIFIED"
    CONFLICTED = "CONFLICTED"
    ILLEGIBLE = "ILLEGIBLE"
    MISSING = "MISSING"


class User(BaseModel):
    id: UUID
    username: str


class Matter(BaseModel):
    id: UUID
    name: str
    role: Role


class MatterRecord(BaseModel):
    matter_id: UUID


class Document(MatterRecord):
    id: UUID
    name: str


class DocumentVersion(MatterRecord):
    id: UUID
    document_id: UUID
    version: int
    kind: str
    filename: str | None = None
    processing_status: str | None = None
    byte_size: int | None = None


class Finding(MatterRecord):
    internal_gate_waived: bool
    review_id: UUID | None = None
    workstream: int | None = None
    citations: list[dict] | None = None
    statute_tag: str | None = None
    code: str
    summary: str
    version_id: UUID | None
    evidence_tier: Evidence_Tier
    verification_status: Verification_Status


class RFI(MatterRecord):
    code: str
    request: str


class FindingRFI(MatterRecord):
    finding_code: str
    rfi_code: str


class AuditLog(MatterRecord):
    check_run_id: UUID | None = None
    check_key: str | None = None
    finding_code: str | None = None
    reason: str | None = None
    id: UUID
    user_id: UUID
    action: str
    created_at: datetime


class Approval(MatterRecord):
    risk: str | None = None
    id: UUID
    user_id: UUID
    finding_code: str
    approved: bool
    created_at: datetime
