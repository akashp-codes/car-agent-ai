from datetime import date, timedelta

from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import session as db_session_module
from app.main import app
from app.models import (
    Complaint,
    Conversation,
    Customer,
    Message,
    ServiceRequest,
    TestDriveRequest as TestDriveRequestModel,
)
from app.schemas.common import (
    validate_future_or_today_date,
    validate_non_empty_text,
    validate_phone_number,
)
from app.schemas.complaint import ComplaintCreate
from app.schemas.conversation import ConversationCreate
from app.schemas.customer import CustomerCreate, CustomerUpdate
from app.schemas.message import MessageCreate
from app.schemas.service_request import ServiceRequestCreate
from app.schemas.test_drive_request import TestDriveRequestCreate as TestDriveRequestCreateSchema


def test_common_validators() -> None:
    assert validate_non_empty_text("  Tata Harrier  ", "model") == "Tata Harrier"
    with pytest.raises(ValueError, match="cannot be blank"):
        validate_non_empty_text("   ", "model")

    assert validate_phone_number("+91 (987) 654-3210") == "+919876543210"
    with pytest.raises(ValueError, match="10 to 15 digits"):
        validate_phone_number("12345")
    with pytest.raises(ValueError, match="10 to 15 digits"):
        validate_phone_number("98765+43210")

    today = date.today()
    assert validate_future_or_today_date(today) == today
    assert validate_future_or_today_date(today + timedelta(days=1)) == today + timedelta(days=1)
    with pytest.raises(ValueError, match="in the past"):
        validate_future_or_today_date(today - timedelta(days=1))


def test_schema_extra_fields_and_whitespace_validation() -> None:
    with pytest.raises(ValidationError):
        CustomerCreate(name="Aarav", phone="9876543210", extra_field="nope")

    with pytest.raises(ValidationError):
        CustomerUpdate(name=" ")

    with pytest.raises(ValidationError):
        ConversationCreate(session_id="  ")

    with pytest.raises(ValidationError):
        MessageCreate(conversation_id=1, sender="customer", message="   ")

    with pytest.raises(ValidationError):
        ServiceRequestCreate(
            customer_name="Priya Nair",
            phone="9876543210",
            vehicle_model="Tata Harrier",
            registration_number="ab",
            service_type="Repair",
            preferred_date=date.today(),
        )

    with pytest.raises(ValidationError):
        TestDriveRequestCreateSchema(
            customer_name="Rohan",
            phone="9876543210",
            vehicle_model="Tata Nexon",
            preferred_date=date.today() - timedelta(days=1),
            preferred_location="Pune",
        )

    with pytest.raises(ValidationError):
        ComplaintCreate(
            customer_name="Meera",
            phone="9876543210",
            subject="No",
            description="Short",
        )


def test_orm_relationships_cascades_and_constraints(db_session: Session) -> None:
    customer = Customer(name="Ananya Sen", email="ananya@example.com", phone="9876543210")
    db_session.add(customer)
    db_session.commit()
    db_session.refresh(customer)

    conversation = Conversation(
        customer_id=customer.id,
        session_id="sess_rel_001",
        title="Relationship test",
        service_request_data={"active": True, "booking_type": "service"},
    )
    service_req = ServiceRequest(
        customer_id=customer.id,
        customer_name=customer.name,
        phone=customer.phone,
        vehicle_model="Tata Harrier",
        registration_number="MH12XY9999",
        service_type="Periodic Maintenance",
        preferred_date=date.today() + timedelta(days=2),
    )
    test_drive = TestDriveRequestModel(
        customer_id=customer.id,
        customer_name=customer.name,
        phone=customer.phone,
        vehicle_model="Tata Safari",
        preferred_date=date.today() + timedelta(days=3),
        preferred_location="Mumbai Worli",
    )
    complaint = Complaint(
        customer_id=customer.id,
        customer_name=customer.name,
        phone=customer.phone,
        subject="AC cooling issue",
        description="Cabin cooling is slow in afternoon traffic.",
    )
    db_session.add_all([conversation, service_req, test_drive, complaint])
    db_session.commit()

    msg = Message(conversation_id=conversation.id, sender="customer", message="Hello")
    db_session.add(msg)
    db_session.commit()

    db_session.refresh(customer)
    assert len(customer.conversations) == 1
    assert len(customer.service_requests) == 1
    assert len(customer.test_drive_requests) == 1
    assert len(customer.complaints) == 1
    assert conversation.service_request_data == {"active": True, "booking_type": "service"}
    assert service_req.status == "pending"
    assert test_drive.status == "pending"
    assert complaint.status == "open"

    # Deleting customer sets customer_id to NULL on related records (ON DELETE SET NULL).
    db_session.delete(customer)
    db_session.commit()
    db_session.expire_all()

    refreshed_conv = db_session.get(Conversation, conversation.id)
    assert refreshed_conv is not None
    assert refreshed_conv.customer_id is None
    assert db_session.get(ServiceRequest, service_req.id).customer_id is None
    assert db_session.get(TestDriveRequestModel, test_drive.id).customer_id is None
    assert db_session.get(Complaint, complaint.id).customer_id is None

    # Deleting conversation cascades and deletes messages.
    db_session.delete(refreshed_conv)
    db_session.commit()
    assert db_session.scalars(select(Message).where(Message.id == msg.id)).first() is None


def test_db_check_constraint_rejects_invalid_status(db_session: Session) -> None:
    bad_complaint = Complaint(
        customer_name="Test",
        phone="9876543210",
        subject="Invalid status",
        description="Testing check constraint enforcement.",
        status="bogus",
    )
    db_session.add(bad_complaint)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_database_generic_sqlalchemy_error_returns_500(monkeypatch) -> None:
    class BrokenSession:
        def execute(self, *_args, **_kwargs):
            raise SQLAlchemyError("unexpected transaction failure")

        def rollback(self):
            pass

        def close(self):
            pass

    app.dependency_overrides.clear()
    monkeypatch.setattr(db_session_module, "SessionLocal", lambda: BrokenSession())

    with TestClient(app) as raw_client:
        response = raw_client.get("/api/customers")

    assert response.status_code == 500
    assert "database error occurred" in response.json()["detail"].lower()
