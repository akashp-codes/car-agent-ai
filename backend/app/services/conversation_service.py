from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.conversation import Conversation
from app.models.message import Message
from app.schemas.conversation import ConversationCreate
from app.services.common import commit_and_refresh, ensure_customer_exists


def create_conversation(db: Session, payload: ConversationCreate) -> Conversation:
    """Create a conversation session with a unique session_id."""
    ensure_customer_exists(db, payload.customer_id)

    existing = db.scalar(
        select(Conversation).where(Conversation.session_id == payload.session_id)
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Conversation with session_id '{payload.session_id}' already exists.",
        )

    conversation = Conversation(
        customer_id=payload.customer_id,
        session_id=payload.session_id,
        title=payload.title,
    )
    db.add(conversation)
    return commit_and_refresh(
        db,
        conversation,
        conflict_detail="Conversation session_id already exists.",
    )


def list_conversations(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    customer_id: int | None = None,
) -> list[Conversation]:
    """Return conversations, optionally filtered by customer_id."""
    stmt = select(Conversation).order_by(Conversation.id.desc())
    if customer_id is not None:
        stmt = stmt.where(Conversation.customer_id == customer_id)
    return list(db.scalars(stmt.offset(skip).limit(limit)).all())


def get_conversation(db: Session, conversation_id: int) -> Conversation:
    """Fetch a conversation by ID or raise 404."""
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation with id {conversation_id} not found.",
        )
    return conversation


def get_conversation_messages(
    db: Session,
    conversation_id: int,
    skip: int = 0,
    limit: int = 200,
) -> list[Message]:
    """Fetch ordered messages for a conversation."""
    get_conversation(db, conversation_id)
    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.id.asc())
        .offset(skip)
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def delete_conversation(db: Session, conversation_id: int) -> None:
    """Delete a conversation and its cascaded messages."""
    conversation = get_conversation(db, conversation_id)
    db.delete(conversation)
    db.commit()
