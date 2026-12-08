from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.service_request import ServiceRequest
from app.schemas.service_request import ServiceRequestCreate, ServiceRequestStatus
from app.services.common import commit_and_refresh, ensure_customer_exists


def create_service_request(db: Session, payload: ServiceRequestCreate) -> ServiceRequest:
    """Create a new vehicle service booking request."""
    ensure_customer_exists(db, payload.customer_id)

    service_request = ServiceRequest(
        customer_id=payload.customer_id,
        customer_name=payload.customer_name,
        phone=payload.phone,
        vehicle_model=payload.vehicle_model,
        registration_number=payload.registration_number,
        service_type=payload.service_type,
        preferred_date=payload.preferred_date,
        status="pending",
    )
    db.add(service_request)
    return commit_and_refresh(
        db,
        service_request,
        conflict_detail="Could not create service request.",
    )


def list_service_requests(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    status_filter: ServiceRequestStatus | None = None,
) -> list[ServiceRequest]:
    """List service requests with optional status filtering."""
    stmt = select(ServiceRequest).order_by(ServiceRequest.id.desc())
    if status_filter is not None:
        stmt = stmt.where(ServiceRequest.status == status_filter)
    return list(db.scalars(stmt.offset(skip).limit(limit)).all())


def get_service_request(db: Session, request_id: int) -> ServiceRequest:
    """Fetch a service request by ID or raise 404."""
    service_request = db.get(ServiceRequest, request_id)
    if service_request is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Service request with id {request_id} not found.",
        )
    return service_request


def update_service_request_status(
    db: Session,
    request_id: int,
    new_status: ServiceRequestStatus,
) -> ServiceRequest:
    """Update the status of an existing service request."""
    service_request = get_service_request(db, request_id)
    service_request.status = new_status
    return commit_and_refresh(
        db,
        service_request,
        conflict_detail="Could not update service request status.",
    )


def delete_service_request(db: Session, request_id: int) -> None:
    """Delete a service request by ID."""
    service_request = get_service_request(db, request_id)
    db.delete(service_request)
    db.commit()
