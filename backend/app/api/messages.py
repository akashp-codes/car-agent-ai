from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.rate_limiter import rate_limit_write
from app.core.security import AuthActor, require_admin_or_customer
from app.database.session import get_db
from app.schemas.message import MessageCreate, MessageResponse
from app.services import conversation_service, message_service

router = APIRouter(prefix="/messages", tags=["Messages"])


@router.post(
    "",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Save a message in a conversation",
    dependencies=[Depends(rate_limit_write)],
)
def create_message(
    payload: MessageCreate,
    actor: AuthActor = Depends(require_admin_or_customer),
    db: Session = Depends(get_db),
) -> MessageResponse:
    if actor.kind == "customer":
        conversation = conversation_service.get_conversation(db, payload.conversation_id)
        if conversation.customer_id != actor.customer.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to post messages to this conversation.",
            )
    return message_service.create_message(db, payload)


@router.get(
    "/{message_id}",
    response_model=MessageResponse,
    summary="Get a message by ID",
)
def get_message(
    message_id: int,
    actor: AuthActor = Depends(require_admin_or_customer),
    db: Session = Depends(get_db),
) -> MessageResponse:
    message = message_service.get_message(db, message_id)
    if actor.kind == "customer":
        conversation = conversation_service.get_conversation(db, message.conversation_id)
        if conversation.customer_id != actor.customer.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this message.",
            )
    return message
