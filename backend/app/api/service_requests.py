from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.rate_limiter import rate_limit_write
from app.core.security import AuthActor, require_admin_access, require_admin_or_customer
from app.database.session import get_db
from app.schemas.service_request import (
    ServiceRequestCreate,
    ServiceRequestResponse,
    ServiceRequestStatus,
    ServiceRequestStatusUpdate,
)
from app.services import service_request_service

router = APIRouter(prefix="/service-requests", tags=["Service Requests"])


@router.post(
    "",
    response_model=ServiceRequestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a service request",
    dependencies=[Depends(rate_limit_write)],
)
def create_service_request(
    payload: ServiceRequestCreate,
    actor: AuthActor = Depends(require_admin_or_customer),
    db: Session = Depends(get_db),
) -> ServiceRequestResponse:
    if actor.kind == "customer":
        if payload.customer_id is not None and payload.customer_id != actor.customer.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot create a service request for another customer.",
            )
        payload = payload.model_copy(update={"customer_id": actor.customer.id})
    return service_request_service.create_service_request(db, payload)


@router.get(
    "",
    response_model=list[ServiceRequestResponse],
    summary="List service requests",
    dependencies=[Depends(require_admin_access)],
)
def list_service_requests(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    status_filter: ServiceRequestStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> list[ServiceRequestResponse]:
    return service_request_service.list_service_requests(
        db,
        skip=skip,
        limit=limit,
        status_filter=status_filter,
    )


@router.get(
    "/{request_id}",
    response_model=ServiceRequestResponse,
    summary="Get a service request by ID",
)
def get_service_request(
    request_id: int,
    actor: AuthActor = Depends(require_admin_or_customer),
    db: Session = Depends(get_db),
) -> ServiceRequestResponse:
    service_request = service_request_service.get_service_request(db, request_id)
    if actor.kind == "customer" and service_request.customer_id != actor.customer.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this service request.",
        )
    return service_request


@router.patch(
    "/{request_id}/status",
    response_model=ServiceRequestResponse,
    summary="Update service request status",
    dependencies=[Depends(require_admin_access)],
)
def update_service_request_status(
    request_id: int,
    payload: ServiceRequestStatusUpdate,
    db: Session = Depends(get_db),
) -> ServiceRequestResponse:
    return service_request_service.update_service_request_status(
        db,
        request_id,
        payload.status,
    )
