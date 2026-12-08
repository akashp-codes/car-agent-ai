from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.rate_limiter import rate_limit_write
from app.core.security import (
    AuthActor,
    require_admin_access,
    require_admin_or_customer,
    require_customer_session,
)
from app.database.session import get_db
from app.models.customer import Customer
from app.schemas.conversation import ConversationCreate, ConversationResponse
from app.schemas.message import MessageResponse
from app.services import conversation_service

router = APIRouter(prefix="/conversations", tags=["Conversations"])


@router.post(
    "",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new conversation",
    dependencies=[Depends(rate_limit_write)],
)
def create_conversation(
    payload: ConversationCreate,
    actor: AuthActor = Depends(require_admin_or_customer),
    db: Session = Depends(get_db),
) -> ConversationResponse:
    if actor.kind == "customer":
        if payload.customer_id is not None and payload.customer_id != actor.customer.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot create a conversation for another customer.",
            )
        payload = payload.model_copy(update={"customer_id": actor.customer.id})
    return conversation_service.create_conversation(db, payload)


@router.get(
    "/my",
    response_model=list[ConversationResponse],
    summary="List conversations belonging to the current customer",
)
def list_my_conversations(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    current_customer: Customer = Depends(require_customer_session),
    db: Session = Depends(get_db),
) -> list[ConversationResponse]:
    return conversation_service.list_conversations(
        db,
        skip=skip,
        limit=limit,
        customer_id=current_customer.id,
    )


@router.get(
    "",
    response_model=list[ConversationResponse],
    summary="List conversations",
    dependencies=[Depends(require_admin_access)],
)
def list_conversations(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    customer_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
) -> list[ConversationResponse]:
    return conversation_service.list_conversations(
        db,
        skip=skip,
        limit=limit,
        customer_id=customer_id,
    )


@router.get(
    "/{conversation_id}",
    response_model=ConversationResponse,
    summary="Get a conversation by ID",
)
def get_conversation(
    conversation_id: int,
    actor: AuthActor = Depends(require_admin_or_customer),
    db: Session = Depends(get_db),
) -> ConversationResponse:
    conversation = conversation_service.get_conversation(db, conversation_id)
    if actor.kind == "customer" and conversation.customer_id != actor.customer.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this conversation.",
        )
    return conversation


@router.get(
    "/{conversation_id}/messages",
    response_model=list[MessageResponse],
    summary="Get messages in a conversation",
)
def get_conversation_messages(
    conversation_id: int,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=500),
    actor: AuthActor = Depends(require_admin_or_customer),
    db: Session = Depends(get_db),
) -> list[MessageResponse]:
    conversation = conversation_service.get_conversation(db, conversation_id)
    if actor.kind == "customer" and conversation.customer_id != actor.customer.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access messages in this conversation.",
        )
    return conversation_service.get_conversation_messages(
        db,
        conversation_id,
        skip=skip,
        limit=limit,
    )
