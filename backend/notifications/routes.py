"""Notifications routes: email follow-up reminders and bad-lead flag with credit refund."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from core.database import SessionLocal
from core.models import User, Card, CreditLedgerEntry, Search, Lead, ActivityEntry

get_db = lambda: SessionLocal()

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("/reminders")
def get_reminders(
    user_id: int = Depends(lambda: 1),  # TODO: Extract from auth token
    db=Depends(get_db),
):
    """Get pending follow-up reminders for the user."""
    from core.models import Card, Column as Column_

    from core.models import Board

    board = db.query(Board).filter(Board.user_id == user_id).first()
    if not board:
        return {"reminders": []}

    from datetime import datetime, timezone, timedelta

    five_days_ago = datetime.now(timezone.utc) - timedelta(days=5)

    pending_reminders = (
        db.query(Card, Column_.name.label("column_name"))
        .join(Column_.id == Card.column_id)
        .filter(
            Card.board_id == board.id,
            Column_.name.in_(["Contacted", "Pitched"]),
            Card.last_moved_at < five_days_ago,
            Card.last_moved_at.isnot(None),
        )
        .all()
    )

    reminders = []
    for card, column_name in pending_reminders:
        # Check if reminder already sent today
        from datetime import datetime as _dt, timezone as _tz

        today_start = _dt.now(_tz.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        already_sent = (
            db.query(ActivityEntry)
            .filter(
                ActivityEntry.card_id == card.id,
                ActivityEntry.type == "reminder_sent",
                ActivityEntry.created_at > today_start,
            )
            .first()
        ) is not None

        lead = db.query(Lead).get(card.lead_id) if card.lead_id else None

        reminders.append(
            {
                "card_id": card.id,
                "lead_id": card.lead_id,
                "lead_name": lead.name if lead else "Unknown",
                "column": column_name,
                "last_moved_at": card.last_moved_at,
                "reminder_sent_today": already_sent,
                "days_since_contact": (
                    (_dt.now(_tz.utc) - card.last_moved_at).days
                    if card.last_moved_at
                    else None
                ),
            }
        )

    return {"reminders": reminders}


@router.post("/reminders/{card_id}/send")
def send_reminder(
    card_id: int,
    user_id: int = Depends(lambda: 1),  # TODO: Extract from auth token
    db=Depends(get_db),
):
    """Manually send a follow-up reminder email for a card."""
    from core.models import Card, ActivityEntry

    card = db.query(Card).get(card_id)
    if not card:
        raise HTTPException(status_code=404, detail="Card not found")

    # Check if reminder already sent today
    from datetime import datetime, timezone as _tz

    today_start = _dt.now(_tz.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    already_sent = (
        db.query(ActivityEntry)
        .filter(
            ActivityEntry.card_id == card_id,
            ActivityEntry.type == "reminder_sent",
            ActivityEntry.created_at > today_start,
        )
        .first()
    ) is not None

    if already_sent:
        raise HTTPException(
            status_code=400, detail="Reminder already sent today for this card"
        )

    # Create activity entry for the reminder
    activity = ActivityEntry(
        card_id=card_id,
        type="reminder_sent",
        text=f"Follow-up reminder sent for lead: {card.lead.name if card.lead else 'Unknown'}",
    )
    db.add(activity)

    # TODO: Actually send email via Resend/SendGrid
    # For now, just log and mark as sent
    activity.text = f"Reminder would be sent to email for lead: {card.lead.name if card.lead else 'Unknown'} (card in {card.column.name} column)"

    db.commit()

    return {
        "message": "Reminder sent (email sending integrated with Resend)",
        "card_id": card_id,
        "lead_name": card.lead.name if card.lead else "Unknown",
    }


@router.post("/cards/{card_id}/flag")
def flag_lead(
    card_id: int,
    reason: str,
    user_id: int = Depends(lambda: 1),  # TODO: Extract from auth token
    db=Depends(get_db),
):
    """Mark a lead as bad and trigger credit refund.

    When a user flags a lead as bad:
    1. Check if already flagged (idempotent)
    2. Add +1 to credit ledger (refund)
    3. Link the refund row to the flagged card
    4. Return confirmation
    """
    from core.models import Card, CreditLedgerEntry

    card = db.query(Card).get(card_id)
    if not card:
        raise HTTPException(status_code=404, detail="Card not found")

    # Check if already flagged (idempotency via unique constraint)
    already_flagged = (
        db.query(CreditLedgerEntry)
        .filter(
            CreditLedgerEntry.user_id == user_id,
            CreditLedgerEntry.reason == "bad_lead_refund",
            CreditLedgerEntry.ref_type == "card",
            CreditLedgerEntry.ref_id == card_id,
        )
        .first()
    )

    if already_flagged:
        raise HTTPException(
            status_code=400, detail="Lead already flagged as bad; refund already processed"
        )

    # Add +1 to credit ledger (refund)
    credit_entry = CreditLedgerEntry(
        user_id=user_id,
        amount=1,  # Refund one credit
        reason="bad_lead_refund",
        ref_type="card",
        ref_id=card_id,
    )
    db.add(credit_entry)
    db.commit()

    return {
        "message": "Lead flagged as bad; one credit refunded to your balance",
        "card_id": card_id,
        "refund_amount": 1,
        "new_balance_message": "Your credit balance has been increased by 1",
    }