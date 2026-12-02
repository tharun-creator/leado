"""Billing routes: credit balance, credit packs, and payment webhooks."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from core.database import SessionLocal, redis_client
from core.models import User, CreditLedgerEntry

get_db = lambda: SessionLocal()

router = APIRouter(prefix="/api/billing", tags=["billing"])


@router.get("/credits")
def get_credits(
    user_id: int = Depends(lambda: 1),  # TODO: Extract from auth token
    db=Depends(get_db),
):
    """Get current credit balance and recent ledger rows.

    Balance is calculated as the sum of all ledger rows for the user.
    No stored balance column — always recomputed for auditability.
    """
    from core.models import CreditLedgerEntry as Cle

    # Sum all ledger rows for this user
    ledger_rows = (
        db.query(Cle.amount)
        .filter(Cle.user_id == user_id)
        .all()
    )
    balance = sum(row[0] for row in ledger_rows)

    # Get recent ledger rows (last 10)
    recent = (
        db.query(Cle)
        .filter(Cle.user_id == user_id)
        .order_by(Cle.created_at.desc())
        .limit(10)
        .all()
    )

    recent_list = []
    for row in recent:
        recent_list.append(
            {
                "id": row.id,
                "amount": row.amount,
                "reason": row.reason,
                "ref_type": row.ref_type,
                "ref_id": row.ref_id,
                "created_at": row.created_at,
            }
        )

    return {
        "balance": balance,
        "recent_ledger": recent_list,
        "credit_source": "freelancer_lead_platform",
    }


@router.post("/checkout")
def create_checkout(
    amount: int,  # amount in credits (or currency subunits)
    user_id: int = Depends(lambda: 1),  # TODO: Extract from auth token
    db=Depends(get_db),
):
    """Create a payment session with the provider.

    In a real implementation, this would:
    1. Determine the provider (Razorpay for India, Stripe for international)
    2. Create a checkout session with the provider API
    3. Return the session ID / redirect URL

    For v1, we simulate the checkout creation and return a payment URL.
    """
    from datetime import datetime, timezone

    # TODO: Integrate with actual payment provider
    # For now, simulate checkout creation

    # Record a pending payment intent
    # In production: create payment record with status="pending"

    # Simulate redirect to payment provider
    # razorpay_url = f"https://rzp.io/pay/{amount}"
    # stripe_url = f"https://checkout.stripe.com/pay/cs_test_{amount}"

    # For now, return a simulated response
    import uuid
    session_id = str(uuid.uuid4())[:12]

    return {
        "session_id": session_id,
        "amount": amount,
        "currency": "INR" if amount < 500 else "USD",  # simulated
        "payment_url": f"https://your-payment-gateway.com/pay/{session_id}",
        "message": "Payment session created. Redirect user to complete payment.",
    }


@router.post("/webhooks/payments")
def payments_webhook(
    provider: str = "razorpay",  # "razorpay" or "stripe"
    event_id: str = None,
    amount: int = None,
    user_id: int = None,
    db=Depends(get_db),
):
    """Handle payment provider webhook.

    Validates the webhook, checks idempotency (event_id), and on valid new event:
    - Records the payment
    - Writes +N ledger rows for credits granted
    - Returns success

    Key: event_id is the idempotency key. If we've already seen this event_id,
    we ignore it (return 200) to prevent double-crediting the user.
    """
    from core.models import CreditLedgerEntry

    # Idempotency check: have we already processed this event?
    if event_id:
        already_processed = (
            db.query(CreditLedgerEntry)
            .filter(CreditLedgerEntry.ref_type == "payment", CreditLedgerEntry.ref_id == event_id)
            .first()
        ) is not None

        if already_processed:
            # Already processed this event — don't double-credit
            return {"status": "ignored", "message": "Event already processed", "event_id": event_id}

    # Validate required parameters
    if not user_id or amount is None:
        raise HTTPException(status_code=400, detail="Missing required parameters: user_id, amount")

    # Determine credits to grant based on amount
    # Simulated pricing: different pack sizes
    if amount >= 500:
        credits_granted = 50  # Large pack
    elif amount >= 200:
        credits_granted = 20  # Medium pack
    else:
        credits_granted = 10  # Small pack / top-up

    # Record payment and grant credits in one transaction
    # 1. Write +N ledger rows (one per credit, or one row with reason="payment_topup")
    # 2. For auditability, each credit is its own row or we use a batch reason

    # Using batch reason: "payment_topup" with ref_id = event_id
    # But unique constraint is on (reason, ref_type, ref_id), so we can only have one
    # For v1, we'll use a single ledger row per webhook call

    credit_entry = CreditLedgerEntry(
        user_id=user_id,
        amount=credits_granted,  # positive amount = grant
        reason="payment_topup",
        ref_type="payment",
        ref_id=event_id,  # event_id for idempotency
    )
    db.add(credit_entry)
    db.commit()

    return {
        "status": "success",
        "message": f"{credits_granted} credits granted via payment webhook",
        "credits_granted": credits_granted,
        "event_id": event_id,
        "new_balance_message": "Your credit balance has been topped up",
    }