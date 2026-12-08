from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.rate_limiter import rate_limit_write
from app.core.security import AuthActor, require_admin_access, require_admin_or_customer
from app.database.session import get_db
from app.schemas.complaint import (
    ComplaintCreate,
    ComplaintResponse,
    ComplaintStatus,
    ComplaintStatusUpdate,
)
from app.services import complaint_service

router = APIRouter(prefix="/complaints", tags=["Complaints"])


@router.post(
    "",
    response_model=ComplaintResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new complaint",
    dependencies=[Depends(rate_limit_write)],
)
def create_complaint(
    payload: ComplaintCreate,
    actor: AuthActor = Depends(require_admin_or_customer),
    db: Session = Depends(get_db),
) -> ComplaintResponse:
    if actor.kind == "customer":
        if payload.customer_id is not None and payload.customer_id != actor.customer.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot register a complaint for another customer.",
            )
        payload = payload.model_copy(update={"customer_id": actor.customer.id})
    return complaint_service.create_complaint(db, payload)


@router.get(
    "",
    response_model=list[ComplaintResponse],
    summary="List complaints",
    dependencies=[Depends(require_admin_access)],
)
def list_complaints(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    status_filter: ComplaintStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> list[ComplaintResponse]:
    return complaint_service.list_complaints(
        db,
        skip=skip,
        limit=limit,
        status_filter=status_filter,
    )


@router.get(
    "/{complaint_id}",
    response_model=ComplaintResponse,
    summary="Get a complaint by ID",
)
def get_complaint(
    complaint_id: int,
    actor: AuthActor = Depends(require_admin_or_customer),
    db: Session = Depends(get_db),
) -> ComplaintResponse:
    complaint = complaint_service.get_complaint(db, complaint_id)
    if actor.kind == "customer" and complaint.customer_id != actor.customer.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this complaint.",
        )
    return complaint


@router.patch(
    "/{complaint_id}/status",
    response_model=ComplaintResponse,
    summary="Update complaint status",
    dependencies=[Depends(require_admin_access)],
)
def update_complaint_status(
    complaint_id: int,
    payload: ComplaintStatusUpdate,
    db: Session = Depends(get_db),
) -> ComplaintResponse:
    return complaint_service.update_complaint_status(
        db,
        complaint_id,
        payload.status,
    )
