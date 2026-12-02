"""Auth routes: signup, login, email verification."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from core.database import SessionLocal, engine, Base
from core.models import User
from core.auth import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


get_db = lambda: SessionLocal()


@router.post("/signup")
def signup(
    email: str,
    password: str,
    role: str = "freelancer",
    db=Depends(get_db),
):
    """Register a new user. Email verification required before credits."""
    from passlib.context import CryptContext
    pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")

    # Check if user already exists
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    # Hash password
    hashed_password = pwd_ctx.hash(password)

    # Create user with unverified status
    verification_token = auth_service.generate_verification_token()
    user = User(
        email=email,
        password_hash=hashed_password,
        role=role,
        verification_token=verification_token,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # TODO: Send verification email with token
    # auth_service.send_verification_email(user.email, verification_token)

    return {
        "id": user.id,
        "email": user.email,
        "role": user.role,
        "email_verified": user.email_verified_at is not None,
    }


@router.post("/login")
def login(
    email: str,
    password: str,
    db=Depends(get_db),
):
    """Authenticate user and return session."""
    from passlib.context import CryptContext
    pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")

    user = db.query(User).filter(User.email == email).first()
    if not user or not pwd_ctx.verify(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    return {
        "id": user.id,
        "email": user.email,
        "role": user.role,
        "email_verified": user.email_verified_at is not None,
    }


@router.get("/verify-email")
def verify_email(
    token: str,
    db=Depends(get_db),
):
    """Verify email token and grant 10 free credits."""
    user = db.query(User).filter(User.verification_token == token).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification token",
        )

    if user.email_verified_at is not None:
        return {"message": "Email already verified", "id": user.id}

    # Mark email as verified
    from datetime import timezone
    user.email_verified_at = datetime.now(timezone.utc)
    user.verification_token = None  # Token used, clear it

    # Add +10 to credit ledger
    from core.models import CreditLedgerEntry
    from sqlalchemy import inspect

    # Check if +10 already granted (idempotency via unique constraint)
    existing = (
        db.query(CreditLedgerEntry)
        .filter(
            CreditLedgerEntry.user_id == user.id,
            CreditLedgerEntry.reason == "email_verification",
            CreditLedgerEntry.ref_type == "user",
            CreditLedgerEntry.ref_id == user.id,
        )
        .first()
    )

    if not existing:
        credit_entry = CreditLedgerEntry(
            user_id=user.id,
            amount=10,
            reason="email_verification",
            ref_type="user",
            ref_id=user.id,
        )
        db.add(credit_entry)

    db.commit()
    db.refresh(user)

    return {
        "message": "Email verified and 10 free credits granted",
        "id": user.id,
        "email_verified": True,
        "credit_balance": _get_credit_balance(user.id, db),
    }


def _get_credit_balance(user_id: int, db) -> int:
    """Calculate credit balance as sum of ledger rows."""
    result = db.query(CreditLedgerEntry.amount).filter(
        CreditLedgerEntry.user_id == user_id
    ).all()
    return sum(row[0] for row in result)