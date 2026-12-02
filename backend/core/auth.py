"""Auth service: password hashing, token generation, email verification."""

import secrets
from datetime import datetime, timezone

from passlib.context import CryptContext

pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")


def generate_verification_token() -> str:
    """Generate a random verification token (URL-safe base64)."""
    return secrets.token_urlsafe(32)


def send_verification_email(email: str, token: str) -> None:
    """Send email verification email.

    In production, this would use Resend or another email provider.
    For now, we just log the token.
    """
    # TODO: Integrate with Resend or SendGrid
    # For now, print the verification link that would be sent
    verification_url = f"https://your-domain.com/auth/verify-email?token={token}"
    print(f"VERIFICATION EMAIL would be sent to: {email}")
    print(f"Verification link: {verification_url}")
    print(f"Token: {token}")


class _AuthService:
    """Namespace for auth service functions."""

    @staticmethod
    def generate_verification_token() -> str:
        """Generate a random verification token (URL-safe base64)."""
        import secrets
        return secrets.token_urlsafe(32)

    @staticmethod
    def send_verification_email(email: str, token: str) -> None:
        """Send email verification email."""
        verification_url = f"https://your-domain.com/auth/verify-email?token={token}"
        print(f"VERIFICATION EMAIL would be sent to: {email}")
        print(f"Verification link: {verification_url}")
        print(f"Token: {token}")


auth_service = _AuthService()  # instance for "from core.auth import auth_service"