import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


class Severity(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class ReviewStatus(str, enum.Enum):
    pending = "pending"      # waiting for a human
    approved = "approved"    # human accepted the AI redline
    edited = "edited"        # human changed the redline
    rejected = "rejected"    # human dismissed the finding


class Policy(Base):
    """One uploaded policy / playbook document."""
    __tablename__ = "policies"
    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(255))
    source_filename: Mapped[str] = mapped_column(String(255))
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    clauses: Mapped[list["PolicyClause"]] = relationship(back_populates="policy", cascade="all, delete-orphan")


class PolicyClause(Base):
    """A chunk of a policy. Its embedding lives in Qdrant under qdrant_point_id."""
    __tablename__ = "policy_clauses"
    id: Mapped[uuid.UUID] = uuid_pk()
    policy_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("policies.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    heading: Mapped[str | None] = mapped_column(String(500))
    text: Mapped[str] = mapped_column(Text)
    qdrant_point_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), unique=True)
    policy: Mapped[Policy] = relationship(back_populates="clauses")


class Contract(Base):
    """A contract under review."""
    __tablename__ = "contracts"
    id: Mapped[uuid.UUID] = uuid_pk()
    filename: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(50), default="uploaded")  # uploaded/analyzing/in_review/done
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    clauses: Mapped[list["ContractClause"]] = relationship(back_populates="contract", cascade="all, delete-orphan")


class ContractClause(Base):
    __tablename__ = "contract_clauses"
    id: Mapped[uuid.UUID] = uuid_pk()
    contract_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contracts.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    heading: Mapped[str | None] = mapped_column(String(500))   # NEW: short title, e.g. "Late Payment"
    text: Mapped[str] = mapped_column(Text)
    contract: Mapped[Contract] = relationship(back_populates="clauses")
    findings: Mapped[list["Finding"]] = relationship(back_populates="contract_clause", cascade="all, delete-orphan")

class Finding(Base):
    """An AI-detected violation, plus the human decision (HITL)."""
    __tablename__ = "findings"
    id: Mapped[uuid.UUID] = uuid_pk()
    contract_clause_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contract_clauses.id", ondelete="CASCADE"), index=True)
    policy_clause_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("policy_clauses.id", ondelete="SET NULL"))
    severity: Mapped[Severity] = mapped_column(Enum(Severity, name="severity"))
    issue: Mapped[str] = mapped_column(Text)
    suggested_redline: Mapped[str | None] = mapped_column(Text)
    review_status: Mapped[ReviewStatus] = mapped_column(Enum(ReviewStatus, name="review_status"), default=ReviewStatus.pending)
    final_redline: Mapped[str | None] = mapped_column(Text)   # what the human actually approved
    reviewer: Mapped[str | None] = mapped_column(String(255))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    contract_clause: Mapped[ContractClause] = relationship(back_populates="findings")


class AuditLog(Base):
    """Append-only trail: never update or delete rows here."""
    __tablename__ = "audit_log"
    id: Mapped[uuid.UUID] = uuid_pk()
    actor: Mapped[str] = mapped_column(String(255))          # "system", "agent", or a user
    action: Mapped[str] = mapped_column(String(100))         # e.g. "finding.approved"
    entity_type: Mapped[str] = mapped_column(String(100))
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    payload: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())