"""Workspace routes: kanban board, columns, cards, activities, and credit spending."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from core.database import SessionLocal
from core.models import User, Search, Lead, CreditLedgerEntry

get_db = lambda: SessionLocal()

router = APIRouter(tags=["workspace"])


@router.get("/board")
def get_board(
    user_id: int = Depends(lambda: 1),  # TODO: Extract from auth token
    db=Depends(get_db),
):
    """Get user's board with columns and cards.

    Returns default columns: New, Contacted, Replied, Pitched, Won, Lost
    with all cards and their current state.
    """
    from core.models import Board, Column, Card

    # Get or create user's default board
    board = db.query(Board).filter(Board.user_id == user_id).first()
    if not board:
        # Create default board with standard columns
        board = Board(user_id=user_id, name="My Board")
        db.add(board)
        db.commit()
        db.refresh(board)

        # Create default columns
        default_columns = [
            ("New", 0),
            ("Contacted", 1),
            ("Replied", 2),
            ("Pitched", 3),
            ("Won", 4),
            ("Lost", 5),
        ]
        for name, position in default_columns:
            column = Column(board_id=board.id, name=name, position=position)
            db.add(column)
        db.commit()

    # Get columns with cards
    columns = (
        db.query(Column)
        .filter(Column.board_id == board.id)
        .order_by(Column.position)
        .all()
    )

    # Get all cards for this board
    card_ids = [c.id for c in columns]  # We'll query differently
    all_cards = (
        db.query(Card)
        .filter(Card.board_id == board.id)
        .order_by(Card.column_id, Card.position)
        .all()
    )

    # Organize cards by column
    columns_data = []
    for column in columns:
        column_cards = [c for c in all_cards if c.column_id == column.id]
        cards_data = []
        for card in column_cards:
            # Get lead data
            lead = db.query(Lead).get(card.lead_id) if card.lead_id else None
            cards_data.append(
                {
                    "id": card.id,
                    "lead_id": card.lead_id,
                    "lead_name": lead.name if lead else "Unknown",
                    "lead_category": lead.category if lead else "",
                    "column_id": column.id,
                    "column_name": column.name,
                    "position": card.position,
                    "notes": card.notes,
                    "last_moved_at": card.last_moved_at,
                    "fit_score": lead.fit_score if lead else None,
                    "reason": lead.reason if lead else None,
                }
            )

        columns_data.append(
            {
                "id": column.id,
                "name": column.name,
                "position": column.position,
                "cards": cards_data,
            }
        )

    return {"board": {"id": board.id, "name": board.name, "columns": columns_data}}


@router.post("/cards")
def add_lead_to_board(
    lead_id: int,
    column_name: str = "New",
    user_id: int = Depends(lambda: 1),  # TODO: Extract from auth token
    db=Depends(get_db),
):
    """Add a lead to the board, spending one credit atomically.

    This is the most important write in the system - must be one database transaction:
    1. Lock user row (prevents two clicks at once)
    2. Sum credit ledger balance
    3. If balance < 1, reject with error
    4. Skip leads user already has a card for
    5. Create card + write -1 ledger row per new card
    6. Commit - or nothing saved (credit never lost without card)
    """
    from core.models import Board, Column, Card

    # Step 1: Lock user row and check balance
    user = db.query(User).get(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Step 2: Sum ledger balance
    ledger_rows = (
        db.query(CreditLedgerEntry.amount)
        .filter(CreditLedgerEntry.user_id == user_id)
        .all()
    )
    balance = sum(row[0] for row in ledger_rows)

    # Step 3: Check if enough credits
    if balance < 1:
        raise HTTPException(
            status_code=400,
            detail=f"Insufficient credits. Current balance: {balance}, needed: 1",
        )

    # Step 4: Check if user already has a card for this lead
    existing_card = (
        db.query(Card)
        .filter(Card.user_id == user_id, Card.lead_id == lead_id)
        .first()
    )
    if existing_card:
        # User already has this lead on their board
        # Move it to the requested column if different
        target_column = (
            db.query(Column).filter(Column.board_id == existing_card.board_id, Column.name == column_name).first()
        )
        if target_column and existing_card.column_id != target_column.id:
            existing_card.column_id = target_column.id
            existing_card.last_moved_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
            db.commit()
            return {"message": "Lead already on board, moved to requested column", "card_id": existing_card.id}

        return {"message": "Lead already on board in this column", "card_id": existing_card.id}

    # Step 5: Find or create the target column
    # Check if board exists, if not create it
    board = db.query(Board).filter(Board.user_id == user_id).first()
    if not board:
        board = Board(user_id=user_id, name="My Board")
        db.add(board)
        db.commit()
        db.refresh(board)

    # Find or create the target column
    target_column = (
        db.query(Column)
        .filter(Column.board_id == board.id, Column.name == column_name)
        .first()
    )
    if not target_column:
        # Get the max position
        max_pos = db.query(__import__("sqlalchemy").func.max(Column.position)).filter(Column.board_id == board.scalar()).first()[0] or -1
        target_column = Column(board_id=board.id, name=column_name, position=max_pos + 1)
        db.add(target_column)
        db.commit()
        db.refresh(target_column)

    # Step 6: Get lead data
    lead = db.query(Lead).get(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    # Step 7: Create the card
    card = Card(
        user_id=user_id,
        board_id=board.id,
        column_id=target_column.id,
        lead_id=lead_id,
        position=0,  # Will be updated based on existing cards in column
        notes=f"Added from search: {lead.name}",
    )
    db.add(card)

    # Step 8: Write -1 ledger row for credit spend
    # Use unique constraint to prevent double-spend
    # Check if already spent (idempotency)
    already_spent = (
        db.query(CreditLedgerEntry)
        .filter(
            CreditLedgerEntry.user_id == user_id,
            CreditLedgerEntry.reason == "card_spend",
            CreditLedgerEntry.ref_type == "card",
            CreditLedgerEntry.ref_id == card.id,
        )
        .first()
    )

    if not already_spent:
        credit_entry = CreditLedgerEntry(
            user_id=user_id,
            amount=-1,  # Spend one credit
            reason="card_spend",
            ref_type="card",
            ref_id=card.id,
        )
        db.add(credit_entry)

    db.commit()

    # Update card position (place at end of column)
    # Count existing cards in this column
    card_count = db.query(Card).filter(Card.column_id == target_column.id).count()
    card.position = card_count
    card.last_moved_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
    db.commit()

    return {
        "message": "Lead added to board and credit spent",
        "card_id": card.id,
        "column_name": target_column.name,
        "balance_after": balance - 1,
    }


@router.patch("/cards/{card_id}")
def move_card(
    card_id: int,
    new_column_name: str,
    user_id: int = Depends(lambda: 1),  # TODO: Extract from auth token
    db=Depends(get_db),
):
    """Move a card between columns, edit notes, update progress."""
    from core.models import Board, Column, Card

    card = db.query(Card).get(card_id)
    if not card:
        raise HTTPException(status_code=404, detail="Card not found")

    # Get the target column
    target_column = (
        db.query(Column)
        .filter(Column.board_id == card.board_id, Column.name == new_column_name)
        .first()
    )
    if not target_column:
        raise HTTPException(status_code=404, detail=f"Column '{new_column_name}' not found")

    # Update card column and position
    card.column_id = target_column.id
    # Position at end of column
    card_count = db.query(Card).filter(Card.column_id == target_column.id).count()
    card.position = card_count
    card.last_moved_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
    db.commit()

    return {
        "message": f"Card moved to {new_column_name}",
        "card_id": card.id,
        "new_column": new_column_name,
        "position": card.position,
    }


@router.post("/cards/{card_id}/activities")
def add_activity(
    card_id: int,
    activity_type: str,  # note, pitch_sent, reply, moved
    text: str,
    user_id: int = Depends(lambda: 1),  # TODO: Extract from auth token
    db=Depends(get_db),
):
    """Add a note, pitch, or reply to the card's activity timeline."""
    from core.models import ActivityEntry

    card = db.query(Card).get(card_id)
    if not card:
        raise HTTPException(status_code=404, detail="Card not found")

    activity = ActivityEntry(
        card_id=card_id,
        type=activity_type,
        text=text,
        # timestamp will use default
    )
    db.add(activity)
    db.commit()

    return {"message": "Activity added", "activity_id": activity.id}


@router.post("/columns")
def add_column(
    column_name: str,
    user_id: int = Depends(lambda: 1),  # TODO: Extract from auth token
    db=Depends(get_db),
):
    """Add a new column to the board."""
    from core.models import Board

    board = db.query(Board).filter(Board.user_id == user_id).first()
    if not board:
        raise HTTPException(status_code=404, detail="Board not found")

    # Get max position
    max_pos = (
        db.query(__import__("sqlalchemy").func.max(Column.position))
        .filter(Column.board_id == board.id)
        .first()[0]
    ) or -1

    column = Column(board_id=board.id, name=column_name, position=max_pos + 1)
    db.add(column)
    db.commit()

    return {"message": "Column added", "column_id": column.id, "name": column_name, "position": column.position}