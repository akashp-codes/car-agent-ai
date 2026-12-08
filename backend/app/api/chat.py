
import re
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy.orm import Session

from app.core.rate_limiter import rate_limit_chat
from app.core.security import require_customer_session
from app.database.session import get_db
from app.models.conversation import Conversation
from app.models.customer import Customer

from app.schemas.common import validate_non_empty_text, validate_phone_number
from app.schemas.message import MessageCreate
from app.schemas.service_request import ServiceRequestCreate
from app.schemas.test_drive_request import TestDriveRequestCreate
from app.schemas.complaint import ComplaintCreate

from app.services import (
    conversation_service,
    message_service,
    service_request_service,
    test_drive_service,
    complaint_service,
)

from app.agents.supervisor.supervisor_agent import supervisor_agent
from app.agents.sales.sales_agent import sales_agent
from app.agents.service.service_agent import service_agent
from app.agents.rag_agent import generate_rag_answer


router = APIRouter(prefix="/chat", tags=["AI Chat"])


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    conversation_id: int | None = Field(default=None, gt=0)

    @field_validator("question")
    @classmethod
    def check_question(cls, value: str) -> str:
        return validate_non_empty_text(value, "question")


class ChatResponse(BaseModel):
    answer: str
    sources: list[dict]
    selected_agent: str
    reason: str
    conversation_id: int | None = None
    service_request_id: int | None = None
    test_drive_request_id: int | None = None
    complaint_id: int | None = None


# ==================================================
# SERVICE BOOKING CONFIGURATION
# ==================================================

SERVICE_FIELDS = {
    "customer_name": "What is your full name?",
    "phone": "Please provide your mobile number.",
    "vehicle_model": "Which Tata vehicle do you own?",
    "registration_number": "What is your vehicle registration number?",
    "service_type": (
        "What type of service do you need? "
        "For example, periodic maintenance or repair."
    ),
    "preferred_date": (
        "What date would you prefer for the service? "
        "Please use YYYY-MM-DD format."
    ),
}

SERVICE_FIELD_ORDER = [
    "customer_name",
    "phone",
    "vehicle_model",
    "registration_number",
    "service_type",
    "preferred_date",
]


# ==================================================
# TEST DRIVE CONFIGURATION
# ==================================================

TEST_DRIVE_FIELDS = {
    "customer_name": "What is your full name?",
    "phone": "Please provide your mobile number.",
    "vehicle_model": "Which Tata vehicle would you like to test drive?",
    "preferred_date": (
        "What date would you prefer for the test drive? "
        "Please use YYYY-MM-DD format."
    ),
    "preferred_location": (
        "Which showroom or location would you prefer "
        "for the test drive?"
    ),
}

TEST_DRIVE_FIELD_ORDER = [
    "customer_name",
    "phone",
    "vehicle_model",
    "preferred_date",
    "preferred_location",
]


# ==================================================
# COMPLAINT CONFIGURATION
# ==================================================

COMPLAINT_WORKFLOW_VERSION = 2

COMPLAINT_FIELDS = {
    "customer_name": "What is your full name?",
    "phone": "Please provide your mobile number.",
    "subject": (
        "What is the subject of your complaint? "
        "For example, Delayed service or Vehicle engine noise."
    ),
    "description": (
        "Please describe the issue in detail, including "
        "when it started and any relevant information."
    ),
}

COMPLAINT_FIELD_ORDER = [
    "customer_name",
    "phone",
    "subject",
    "description",
]


# ==================================================
# INTENT DETECTION
# ==================================================

def is_service_booking_request(question: str) -> bool:
    text = question.lower()

    booking_phrases = [
        "book a service",
        "book service",
        "service appointment",
        "schedule a service",
        "schedule service",
        "service booking",
        "request a service",
        "want my car serviced",
    ]

    return any(phrase in text for phrase in booking_phrases)


def is_test_drive_booking_request(question: str) -> bool:
    text = question.lower()

    booking_phrases = [
        "test drive",
        "test-drive",
        "book a drive",
        "book drive",
        "schedule a drive",
        "schedule test",
        "test drive appointment",
        "want to drive",
        "request a test",
    ]

    return any(phrase in text for phrase in booking_phrases)


def is_complaint_registration_request(question: str) -> bool:
    text = question.lower()

    complaint_phrases = [
        "register a complaint",
        "raise a complaint",
        "file a complaint",
        "submit a complaint",
        "make a complaint",
        "lodge a complaint",
        "complaint about my vehicle",
        "complaint about my car",
        "i want to complain",
    ]

    return any(phrase in text for phrase in complaint_phrases)


# ==================================================
# MESSAGE STORAGE
# ==================================================

def save_message(
    db: Session,
    conversation_id: int,
    sender: str,
    message: str,
    agent_name: str | None = None,
):
    payload = MessageCreate(
        conversation_id=conversation_id,
        sender=sender,
        message=message,
        agent_name=agent_name,
    )

    return message_service.create_message(db, payload)


# ==================================================
# COMMON INPUT VALIDATION
# ==================================================

def validate_common_booking_answer(
    field: str,
    answer: str,
    fields: dict,
) -> str | None:

    cleaned = answer.strip()
    normalized = cleaned.lower()

    if normalized == fields[field].strip().lower():
        return (
            "It looks like the question was sent instead of your answer. "
            "Please enter your actual information.\n\n"
            + fields[field]
        )

    if field == "customer_name":
        if len(cleaned) < 2 or not re.search(r"[A-Za-z]", cleaned):
            return "Please enter a valid name containing letters."

    elif field == "phone":
        try:
            validate_phone_number(cleaned)
        except ValueError:
            return (
                "Please enter a valid mobile number "
                "with 10 to 15 digits."
            )

    elif field == "vehicle_model":
        if re.search(r"\d{10,}", cleaned):
            return (
                "You entered a phone number instead of a vehicle model. "
                "Please enter a Tata vehicle name, "
                "for example Tata Harrier, Nexon or Punch."
            )

        if len(cleaned) < 2 or not re.search(r"[A-Za-z]", cleaned):
            return (
                "Please enter a valid Tata vehicle model, "
                "for example Tata Harrier."
            )

    elif field == "preferred_date":
        try:
            selected_date = date.fromisoformat(cleaned)
        except ValueError:
            return (
                "Please enter a valid date in YYYY-MM-DD format.\n\n"
                + fields[field]
            )

        if selected_date < date.today():
            return (
                "Please select today or a future date.\n\n"
                + fields[field]
            )

    return None


# ==================================================
# SERVICE BOOKING VALIDATION
# ==================================================

def validate_booking_answer(
    field: str,
    answer: str,
) -> str | None:

    error = validate_common_booking_answer(
        field,
        answer,
        SERVICE_FIELDS,
    )

    if error:
        return error

    cleaned = answer.strip()

    if field == "registration_number":
        if len(cleaned) < 4 or not re.search(r"[A-Za-z]", cleaned):
            return (
                "Please enter a valid vehicle registration number "
                "containing letters and numbers."
            )

    elif field == "service_type":
        if len(cleaned) < 3:
            return (
                "Please describe the service you need, "
                "such as Periodic Maintenance or Repair."
            )

    return None


# ==================================================
# START SERVICE BOOKING
# ==================================================

def start_service_booking(
    db: Session,
    conversation: Conversation,
) -> tuple[str, int | None]:

    data = {
        "active": True,
        "booking_type": "service",
        "pending_field": SERVICE_FIELD_ORDER[0],
    }

    conversation.service_request_data = data
    db.commit()

    return (
        "I'd be happy to help you request a Tata vehicle service appointment.\n\n"
        + SERVICE_FIELDS["customer_name"],
        None,
    )


# ==================================================
# HANDLE SERVICE BOOKING
# ==================================================

def handle_service_booking(
    db: Session,
    conversation: Conversation,
    question: str,
) -> tuple[str, int | None]:

    data = dict(conversation.service_request_data or {})
    answer = question.strip()
    normalized_answer = answer.lower()

    if normalized_answer in ["cancel", "stop", "cancel booking"]:
        conversation.service_request_data = None
        db.commit()

        return (
            "Your service request was cancelled. No request was created.",
            None,
        )

    if not data.get("active"):
        return start_service_booking(db, conversation)

    pending_field = data.get("pending_field")

    if pending_field == "confirmation":

        if normalized_answer in ["no", "n"]:
            conversation.service_request_data = None
            db.commit()

            return (
                "Your service request was cancelled. No request was created.",
                None,
            )

        if normalized_answer not in ["yes", "y", "confirm"]:
            return (
                "Please reply Yes to submit the request or No to cancel it.",
                None,
            )

        try:
            payload = ServiceRequestCreate.model_validate({
                "customer_id": conversation.customer_id,
                "customer_name": data["customer_name"],
                "phone": data["phone"],
                "vehicle_model": data["vehicle_model"],
                "registration_number": data["registration_number"],
                "service_type": data["service_type"],
                "preferred_date": data["preferred_date"],
            })

        except (ValidationError, KeyError) as error:

            if isinstance(error, ValidationError):
                first_error = error.errors()[0]
                loc = first_error.get("loc", ())
                field = loc[0] if loc else "customer_name"
                error_message = first_error["msg"]
            else:
                field = "customer_name"
                error_message = "A required booking detail is missing."

            if field in SERVICE_FIELDS:
                data["pending_field"] = field
                conversation.service_request_data = data
                db.commit()

                return (
                    f"That information needs correction.\n\n"
                    f"{error_message}\n\n"
                    f"{SERVICE_FIELDS[field]}",
                    None,
                )

            return (
                "Some booking details are invalid. "
                "Please cancel and start again.",
                None,
            )

        service_request = service_request_service.create_service_request(
            db,
            payload,
        )

        conversation.service_request_data = None
        db.commit()

        return (
            "Your service request has been successfully submitted!\n\n"
            f"Request ID: {service_request.id}\n"
            f"Vehicle: {service_request.vehicle_model}\n"
            f"Preferred date: {service_request.preferred_date}\n"
            f"Status: {service_request.status}\n\n"
            "Please note: this is a submitted service request, "
            "not a confirmed dealership appointment. "
            "The service centre must confirm the appointment.",
            service_request.id,
        )

    if pending_field not in SERVICE_FIELD_ORDER:
        conversation.service_request_data = None
        db.commit()

        return (
            "The previous service booking session was invalid. "
            "Please say 'Book a service' to start again.",
            None,
        )

    validation_error = validate_booking_answer(pending_field, answer)

    if validation_error:
        return validation_error, None

    if pending_field == "registration_number":
        answer = answer.upper()

    data[pending_field] = answer

    current_index = SERVICE_FIELD_ORDER.index(pending_field)
    next_index = current_index + 1

    if next_index < len(SERVICE_FIELD_ORDER):
        next_field = SERVICE_FIELD_ORDER[next_index]
        data["pending_field"] = next_field

        conversation.service_request_data = data
        db.commit()

        return SERVICE_FIELDS[next_field], None

    data["pending_field"] = "confirmation"
    conversation.service_request_data = data
    db.commit()

    summary = (
        "Please verify your service request details:\n\n"
        f"Name: {data['customer_name']}\n"
        f"Phone: {data['phone']}\n"
        f"Vehicle: {data['vehicle_model']}\n"
        f"Registration number: {data['registration_number']}\n"
        f"Service type: {data['service_type']}\n"
        f"Preferred date: {data['preferred_date']}\n\n"
        "Would you like me to submit this service request? "
        "Please reply Yes or No."
    )

    return summary, None


# ==================================================
# TEST DRIVE VALIDATION
# ==================================================

def validate_test_drive_answer(
    field: str,
    answer: str,
) -> str | None:

    error = validate_common_booking_answer(
        field,
        answer,
        TEST_DRIVE_FIELDS,
    )

    if error:
        return error

    cleaned = answer.strip()

    if field == "preferred_location":
        if len(cleaned) < 3 or not re.search(r"[A-Za-z]", cleaned):
            return (
                "Please enter a valid showroom name or location, "
                "for example Bengaluru Whitefield Showroom."
            )

    return None


# ==================================================
# START TEST DRIVE BOOKING
# ==================================================

def start_test_drive_booking(
    db: Session,
    conversation: Conversation,
) -> tuple[str, int | None]:

    data = {
        "active": True,
        "booking_type": "test_drive",
        "pending_field": TEST_DRIVE_FIELD_ORDER[0],
    }

    conversation.service_request_data = data
    db.commit()

    return (
        "I'd be happy to help you request a Tata vehicle test drive.\n\n"
        + TEST_DRIVE_FIELDS["customer_name"],
        None,
    )


# ==================================================
# HANDLE TEST DRIVE BOOKING
# ==================================================

def handle_test_drive_booking(
    db: Session,
    conversation: Conversation,
    question: str,
) -> tuple[str, int | None]:

    data = dict(conversation.service_request_data or {})
    answer = question.strip()
    normalized_answer = answer.lower()

    if normalized_answer in ["cancel", "stop", "cancel booking"]:
        conversation.service_request_data = None
        db.commit()

        return (
            "Your test-drive request was cancelled. No request was created.",
            None,
        )

    if not data.get("active"):
        return start_test_drive_booking(db, conversation)

    pending_field = data.get("pending_field")

    if pending_field == "confirmation":

        if normalized_answer in ["no", "n"]:
            conversation.service_request_data = None
            db.commit()

            return (
                "Your test-drive request was cancelled. No request was created.",
                None,
            )

        if normalized_answer not in ["yes", "y", "confirm"]:
            return (
                "Please reply Yes to submit the test-drive request "
                "or No to cancel it.",
                None,
            )

        try:
            payload = TestDriveRequestCreate.model_validate({
                "customer_id": conversation.customer_id,
                "customer_name": data["customer_name"],
                "phone": data["phone"],
                "vehicle_model": data["vehicle_model"],
                "preferred_date": data["preferred_date"],
                "preferred_location": data["preferred_location"],
            })

        except (ValidationError, KeyError) as error:

            if isinstance(error, ValidationError):
                first_error = error.errors()[0]
                loc = first_error.get("loc", ())
                field = loc[0] if loc else "customer_name"
                error_message = first_error["msg"]
            else:
                field = "customer_name"
                error_message = "A required booking detail is missing."

            if field in TEST_DRIVE_FIELDS:
                data["pending_field"] = field
                conversation.service_request_data = data
                db.commit()

                return (
                    f"That information needs correction.\n\n"
                    f"{error_message}\n\n"
                    f"{TEST_DRIVE_FIELDS[field]}",
                    None,
                )

            return (
                "Some test-drive details are invalid. "
                "Please cancel and start again.",
                None,
            )

        test_drive = test_drive_service.create_test_drive_request(
            db,
            payload,
        )

        conversation.service_request_data = None
        db.commit()

        return (
            "Your test-drive request has been submitted successfully!\n\n"
            f"Request ID: {test_drive.id}\n"
            f"Vehicle: {test_drive.vehicle_model}\n"
            f"Preferred date: {test_drive.preferred_date}\n"
            f"Preferred location: {test_drive.preferred_location}\n"
            f"Status: {test_drive.status}\n\n"
            "Please note: this is a submitted test-drive request, "
            "not a confirmed appointment. "
            "The showroom must confirm the test drive.",
            test_drive.id,
        )

    if pending_field not in TEST_DRIVE_FIELD_ORDER:
        conversation.service_request_data = None
        db.commit()

        return (
            "The previous test-drive booking session was invalid. "
            "Please say 'Book a test drive' to start again.",
            None,
        )

    validation_error = validate_test_drive_answer(
        pending_field,
        answer,
    )

    if validation_error:
        return validation_error, None

    data[pending_field] = answer

    current_index = TEST_DRIVE_FIELD_ORDER.index(pending_field)
    next_index = current_index + 1

    if next_index < len(TEST_DRIVE_FIELD_ORDER):
        next_field = TEST_DRIVE_FIELD_ORDER[next_index]
        data["pending_field"] = next_field

        conversation.service_request_data = data
        db.commit()

        return TEST_DRIVE_FIELDS[next_field], None

    data["pending_field"] = "confirmation"
    conversation.service_request_data = data
    db.commit()

    summary = (
        "Please verify your test-drive request details:\n\n"
        f"Name: {data['customer_name']}\n"
        f"Phone: {data['phone']}\n"
        f"Vehicle: {data['vehicle_model']}\n"
        f"Preferred date: {data['preferred_date']}\n"
        f"Preferred location: {data['preferred_location']}\n\n"
        "Would you like me to submit this test-drive request? "
        "Please reply Yes or No."
    )

    return summary, None


# ==================================================
# START COMPLAINT REGISTRATION
# ==================================================

def start_complaint_registration(
    db: Session,
    conversation: Conversation,
) -> tuple[str, int | None]:

    data = {
        "active": True,
        "booking_type": "complaint",
        "workflow_version": COMPLAINT_WORKFLOW_VERSION,
        "pending_field": COMPLAINT_FIELD_ORDER[0],
    }

    conversation.service_request_data = data
    db.commit()

    return (
        "I'm sorry you're experiencing an issue with your Tata vehicle. "
        "I'll help you register a complaint so the support team can review it.\n\n"
        + COMPLAINT_FIELDS["customer_name"],
        None,
    )


# ==================================================
# COMPLAINT VALIDATION
# ==================================================

def validate_complaint_answer(
    field: str,
    answer: str,
) -> str | None:

    if field in ["customer_name", "phone"]:
        return validate_common_booking_answer(
            field,
            answer,
            COMPLAINT_FIELDS,
        )

    cleaned = answer.strip()

    if field == "subject":

        if len(cleaned) < 3:
            return (
                "Please enter a complaint subject with at least 3 characters.\n\n"
                + COMPLAINT_FIELDS[field]
            )

        if re.fullmatch(r"[+\d\s()-]+", cleaned):
            return (
                "A phone number cannot be used as the complaint subject. "
                "Please describe the complaint briefly.\n\n"
                + COMPLAINT_FIELDS[field]
            )

    elif field == "description":

        if len(cleaned) < 5:
            return (
                "Please provide a little more detail about the issue.\n\n"
                + COMPLAINT_FIELDS[field]
            )

    return None


# ==================================================
# HANDLE COMPLAINT REGISTRATION
# ==================================================

def handle_complaint_registration(
    db: Session,
    conversation: Conversation,
    question: str,
) -> tuple[str, int | None]:

    data = dict(conversation.service_request_data or {})
    answer = question.strip()
    normalized_answer = answer.lower()

    if normalized_answer in ["cancel", "stop", "cancel complaint"]:
        conversation.service_request_data = None
        db.commit()

        return (
            "Your complaint registration was cancelled. "
            "No complaint was created.",
            None,
        )

    if not data.get("active"):
        return start_complaint_registration(db, conversation)

    # Protect against old complaint sessions.
    if data.get("workflow_version") != COMPLAINT_WORKFLOW_VERSION:
        conversation.service_request_data = None
        db.commit()

        return (
            "Your previous complaint registration session was outdated. "
            "Let's start a new registration.\n\n"
            + start_complaint_registration(db, conversation)[0],
            None,
        )

    pending_field = data.get("pending_field")

    # --------------------------------------------------
    # CONFIRMATION
    # --------------------------------------------------

    if pending_field == "confirmation":

        if normalized_answer in ["no", "n"]:
            conversation.service_request_data = None
            db.commit()

            return (
                "Your complaint registration was cancelled. "
                "No complaint was created.",
                None,
            )

        if normalized_answer not in ["yes", "y", "confirm"]:
            return (
                "Please reply Yes to register the complaint or No to cancel it.",
                None,
            )

        try:
            payload = ComplaintCreate.model_validate({
                "customer_id": conversation.customer_id,
                "customer_name": data["customer_name"],
                "phone": data["phone"],
                "subject": data["subject"],
                "description": data["description"],
            })

        except (ValidationError, KeyError) as error:

            if isinstance(error, ValidationError):
                first_error = error.errors()[0]
                loc = first_error.get("loc", ())
                field = loc[0] if loc else "customer_name"
                error_message = first_error["msg"]
            else:
                field = "customer_name"
                error_message = "A required complaint detail is missing."

            if field in COMPLAINT_FIELDS:
                data["pending_field"] = field
                conversation.service_request_data = data
                db.commit()

                return (
                    f"That information needs correction.\n\n"
                    f"{error_message}\n\n"
                    f"{COMPLAINT_FIELDS[field]}",
                    None,
                )

            return (
                "Some complaint details are invalid. "
                "Please cancel and start again.",
                None,
            )

        complaint = complaint_service.create_complaint(
            db,
            payload,
        )

        conversation.service_request_data = None
        db.commit()

        return (
            "Your complaint has been successfully registered!\n\n"
            f"Complaint ID: {complaint.id}\n"
            f"Subject: {complaint.subject}\n"
            f"Status: {complaint.status}\n\n"
            "The complaint has been submitted to the system. "
            "The support team will review it and contact you. "
            "This does not mean the issue has already been resolved.",
            complaint.id,
        )

    # --------------------------------------------------
    # FIELD VALIDATION
    # --------------------------------------------------

    if pending_field not in COMPLAINT_FIELD_ORDER:
        conversation.service_request_data = None
        db.commit()

        return (
            "The previous complaint registration session was invalid. "
            "Please say 'Register a complaint' to start again.",
            None,
        )

    validation_error = validate_complaint_answer(
        pending_field,
        answer,
    )

    if validation_error:
        return validation_error, None

    # Save answer to the exact expected field.
    data[pending_field] = answer

    # Move to the next field.
    current_index = COMPLAINT_FIELD_ORDER.index(pending_field)
    next_index = current_index + 1

    if next_index < len(COMPLAINT_FIELD_ORDER):

        next_field = COMPLAINT_FIELD_ORDER[next_index]
        data["pending_field"] = next_field

        conversation.service_request_data = data
        db.commit()

        return COMPLAINT_FIELDS[next_field], None

    # --------------------------------------------------
    # FINAL CONFIRMATION
    # --------------------------------------------------

    data["pending_field"] = "confirmation"

    conversation.service_request_data = data
    db.commit()

    summary = (
        "Please verify your complaint details:\n\n"
        f"Name: {data['customer_name']}\n"
        f"Phone: {data['phone']}\n"
        f"Subject: {data['subject']}\n"
        f"Description: {data['description']}\n\n"
        "Would you like me to register this complaint? "
        "Please reply Yes or No."
    )

    return summary, None


# ==================================================
# MAIN CHAT ENDPOINT
# ==================================================

@router.post(
    "",
    response_model=ChatResponse,
    summary="Ask the Car Agent AI assistant",
    dependencies=[Depends(rate_limit_chat)],
)
def chat_with_ai(
    request: ChatRequest,
    current_customer: Customer = Depends(require_customer_session),
    db: Session = Depends(get_db),
):

    conversation = None

    if request.conversation_id is not None:
        conversation = conversation_service.get_conversation(
            db,
            request.conversation_id,
        )
        if conversation.customer_id != current_customer.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this conversation.",
            )

        save_message(
            db,
            conversation.id,
            "customer",
            request.question,
        )

    question = request.question

    selected_agent = "service"
    reason = "Vehicle service or customer support question."
    sources = []

    service_request_id = None
    test_drive_request_id = None
    complaint_id = None

    # --------------------------------------------------
    # CONTINUE EXISTING WORKFLOW
    # --------------------------------------------------

    if conversation and conversation.service_request_data:

        booking_data = conversation.service_request_data or {}
        booking_type = booking_data.get("booking_type", "service")

        if booking_type == "test_drive":

            answer, test_drive_request_id = handle_test_drive_booking(
                db,
                conversation,
                question,
            )

            reason = "Continuing an existing test-drive booking."

        elif booking_type == "complaint":

            answer, complaint_id = handle_complaint_registration(
                db,
                conversation,
                question,
            )

            reason = "Continuing an existing complaint registration."

        else:

            answer, service_request_id = handle_service_booking(
                db,
                conversation,
                question,
            )

            reason = "Continuing an existing service booking."

        selected_agent = "service"

    # --------------------------------------------------
    # START NEW COMPLAINT
    # --------------------------------------------------

    elif is_complaint_registration_request(question):

        if conversation is None:
            answer = (
                "Please create a conversation first so I can "
                "save your complaint details. "
                "Then send your complaint registration request again."
            )

        else:
            answer, complaint_id = start_complaint_registration(
                db,
                conversation,
            )

        selected_agent = "service"
        reason = "Customer requested complaint registration."

    # --------------------------------------------------
    # START NEW TEST DRIVE
    # --------------------------------------------------

    elif is_test_drive_booking_request(question):

        if conversation is None:
            answer = (
                "Please create a conversation first so I can "
                "save your test-drive booking details. "
                "Then send your test-drive request again."
            )

        else:
            answer, test_drive_request_id = start_test_drive_booking(
                db,
                conversation,
            )

        selected_agent = "service"
        reason = "Customer requested a test-drive appointment."

    # --------------------------------------------------
    # START NEW SERVICE BOOKING
    # --------------------------------------------------

    elif is_service_booking_request(question):

        if conversation is None:
            answer = (
                "Please create a conversation first so I can "
                "save your service booking details. "
                "Then send your service booking request again."
            )

        else:
            answer, service_request_id = start_service_booking(
                db,
                conversation,
            )

        selected_agent = "service"
        reason = "Customer requested a service appointment."

    # --------------------------------------------------
    # NORMAL AI AGENT ROUTING
    # --------------------------------------------------

    else:

        routing_result = supervisor_agent.invoke({
            "question": question,
            "selected_agent": "",
            "reason": "",
        })

        selected_agent = routing_result["selected_agent"]
        reason = routing_result["reason"]

        if selected_agent == "knowledge":

            result = generate_rag_answer(question)
            answer = result["answer"]
            sources = result["sources"]

        elif selected_agent == "sales":

            result = sales_agent.invoke({
                "question": question,
                "answer": "",
            })

            answer = result["answer"]

        elif selected_agent == "service":

            result = service_agent.invoke({
                "question": question,
                "answer": "",
            })

            answer = result["answer"]

        else:
            answer = "Sorry, I could not identify the appropriate agent."

    # --------------------------------------------------
    # SAVE ASSISTANT RESPONSE
    # --------------------------------------------------

    if conversation:

        save_message(
            db,
            conversation.id,
            "assistant",
            answer,
            agent_name=selected_agent,
        )

    return ChatResponse(
        answer=answer,
        sources=sources,
        selected_agent=selected_agent,
        reason=reason,
        conversation_id=conversation.id if conversation else None,
        service_request_id=service_request_id,
        test_drive_request_id=test_drive_request_id,
        complaint_id=complaint_id,
    )
