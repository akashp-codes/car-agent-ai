from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.rate_limiter import rate_limit_write
from app.core.security import AuthActor, require_admin_access, require_admin_or_customer
from app.database.session import get_db
from app.schemas.test_drive_request import (
    TestDriveRequestCreate,
    TestDriveRequestResponse,
    TestDriveStatus,
    TestDriveStatusUpdate,
)
from app.services import test_drive_service

router = APIRouter(prefix="/test-drive-requests", tags=["Test Drive Requests"])


@router.post(
    "",
    response_model=TestDriveRequestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a test-drive request",
    dependencies=[Depends(rate_limit_write)],
)
def create_test_drive_request(
    payload: TestDriveRequestCreate,
    actor: AuthActor = Depends(require_admin_or_customer),
    db: Session = Depends(get_db),
) -> TestDriveRequestResponse:
    if actor.kind == "customer":
        if payload.customer_id is not None and payload.customer_id != actor.customer.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot create a test-drive request for another customer.",
            )
        payload = payload.model_copy(update={"customer_id": actor.customer.id})
    return test_drive_service.create_test_drive_request(db, payload)


@router.get(
    "",
    response_model=list[TestDriveRequestResponse],
    summary="List test-drive requests",
    dependencies=[Depends(require_admin_access)],
)
def list_test_drive_requests(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    status_filter: TestDriveStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> list[TestDriveRequestResponse]:
    return test_drive_service.list_test_drive_requests(
        db,
        skip=skip,
        limit=limit,
        status_filter=status_filter,
    )


@router.get(
    "/{request_id}",
    response_model=TestDriveRequestResponse,
    summary="Get a test-drive request by ID",
)
def get_test_drive_request(
    request_id: int,
    actor: AuthActor = Depends(require_admin_or_customer),
    db: Session = Depends(get_db),
) -> TestDriveRequestResponse:
    test_drive = test_drive_service.get_test_drive_request(db, request_id)
    if actor.kind == "customer" and test_drive.customer_id != actor.customer.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this test-drive request.",
        )
    return test_drive


@router.patch(
    "/{request_id}/status",
    response_model=TestDriveRequestResponse,
    summary="Update test-drive request status",
    dependencies=[Depends(require_admin_access)],
)
def update_test_drive_request_status(
    request_id: int,
    payload: TestDriveStatusUpdate,
    db: Session = Depends(get_db),
) -> TestDriveRequestResponse:
    return test_drive_service.update_test_drive_status(
        db,
        request_id,
        payload.status,
    )
