from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.conversation import Conversation
from app.models.message import Message
from app.schemas.message import MessageCreate
from app.services.common import commit_and_refresh


def create_message(db: Session, payload: MessageCreate) -> Message:
    """Persist a new message inside an existing conversation."""
    conversation = db.get(Conversation, payload.conversation_id)
    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation with id {payload.conversation_id} not found.",
        )

    message = Message(
        conversation_id=payload.conversation_id,
        sender=payload.sender,
        message=payload.message,
        agent_name=payload.agent_name,
    )
    db.add(message)
    return commit_and_refresh(
        db,
        message,
        conflict_detail="Could not save message due to a constraint conflict.",
    )


def get_message(db: Session, message_id: int) -> Message:
    """Fetch a single message by ID or raise 404."""
    message = db.get(Message, message_id)
    if message is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Message with id {message_id} not found.",
        )
    return message


def list_messages(db: Session, conversation_id: int, skip: int = 0, limit: int = 200) -> list[Message]:
    """List messages for a specific conversation."""
    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.id.asc())
        .offset(skip)
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def delete_message(db: Session, message_id: int) -> None:
    """Delete a message by ID."""
    message = get_message(db, message_id)
    db.delete(message)
    db.commit()
