
from fastapi import APIRouter

from app.api import (
    auth,
    chat,
    complaints,
    conversations,
    customers,
    messages,
    service_requests,
    test_drive_requests,
)

api_router = APIRouter(prefix="/api")

api_router.include_router(auth.router)
api_router.include_router(chat.router)
api_router.include_router(customers.router)
api_router.include_router(conversations.router)
api_router.include_router(messages.router)
api_router.include_router(service_requests.router)
api_router.include_router(test_drive_requests.router)
api_router.include_router(complaints.router)
