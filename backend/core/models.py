"""SQLAlchemy models for Auth, Billing, Discovery, and Workspace modules."""

from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    UniqueConstraint,
    func,
)

from .database import Base


def generate_verification_token() -> str:
    """Generate a random verification token."""
    import secrets
    return secrets.token_urlsafe(32)


class User(Base):
    """User account with email verification."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    role = Column(
        String,
        nullable=False,
        comment="Role: web_designer or social_media_manager",
    )
    email_verified_at = Column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
        comment="Timestamp when email was verified; null if not yet verified.",
    )
    verification_token = Column(
        String,
        unique=True,
        nullable=True,
        comment="Token for email verification; used once and then cleared.",
    )
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
    )

    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
    )


class CreditLedgerEntry(Base):
    """Credit ledger entry — never updated or deleted.

    Each row represents one credit addition or subtraction.
    Balance is the sum of all rows for a user; no stored balance column.
    Unique on (reason, ref_type, ref_id) to prevent double-granting/spending.
    """

    __tablename__ = "credit_ledger"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    amount = Column(Integer, nullable=False)  # positive or negative integer (cents/credits)
    reason = Column(String, nullable=False)
    ref_type = Column(String, nullable=False)  # e.g., "email_verification", "payment", "refund"
    ref_id = Column(Integer, nullable=False)  # ID of the referencing record
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
    )

    __table_args__ = (
        UniqueConstraint(
            "reason", "ref_type", "ref_id", name="uq_credit_ledger_reason_ref_type_ref_id",
        ),
    )


class Search(Base):
    """User search query - cached for freshness and cache hits."""

    __tablename__ = "searches"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    niche = Column(String, nullable=False)
    city = Column(String, nullable=False)
    filters = Column(String, nullable=True)
    status = Column(String, nullable=False, default="queued")  # queued, running, done, failed
    result_count = Column(Integer, nullable=False, default=0)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
    )
    finished_at = Column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )


class Lead(Base):
    """A business lead - shared across users, reusable data."""

    __tablename__ = "leads"

    place_key = Column(String, unique=True, nullable=False, primary_key=True, index=True)
    name = Column(String, nullable=False)
    category = Column(String, nullable=False)
    city = Column(String, nullable=False)
    phone = Column(String, nullable=False)
    website_url = Column(String, nullable=True)
    website_status = Column(String, nullable=False, default="unknown")
    review_count = Column(Integer, nullable=True)
    price_level = Column(String, nullable=True)
    instagram_handle = Column(String, nullable=True)
    social_activity = Column(String, nullable=True)
    fit_score = Column(Integer, nullable=True)  # 0-100 score
    reason = Column(String, nullable=True)  # one-line reason
    search_id = Column(Integer, nullable=True, index=True)  # which search returned this
    fetched_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
    )


class Board(Base):
    """User's kanban board."""

    __tablename__ = "boards"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    name = Column(String, nullable=False, default="My Board")
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
    )


class Column_(Base):
    """A column within a board (New, Contacted, Replied, Pitched, Won, Lost)."""

    __tablename__ = "board_columns"

    id = Column(Integer, primary_key=True, index=True)
    board_id = Column(Integer, nullable=False, index=True)
    name = Column(String, nullable=False)
    position = Column(Integer, nullable=False, default=0)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
    )


class Card(Base):
    """A card within a board - represents a user's work on a specific lead."""

    __tablename__ = "cards"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False, index=True)
    board_id = Column(Integer, nullable=False, index=True)
    column_id = Column(Integer, nullable=False, index=True)
    lead_id = Column(String, nullable=True, index=True)  # FK to leads.place_key
    position = Column(Integer, nullable=False, default=0)
    notes = Column(String, nullable=True)
    last_moved_at = Column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
    )


class ActivityEntry(Base):
    """Timeline entry within a card - notes, pitches, replies, moves."""

    __tablename__ = "activities"

    id = Column(Integer, primary_key=True, index=True)
    card_id = Column(Integer, nullable=False, index=True)
    type = Column(String, nullable=False)  # note, pitch_sent, reply, moved
    text = Column(String, nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
    )