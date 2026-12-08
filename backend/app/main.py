import logging

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.core.config import settings

logger = logging.getLogger(__name__)

OPENAPI_TAGS = [
    {"name": "Health", "description": "Service health check endpoint."},
    {"name": "Authentication", "description": "Customer session and staff admin login endpoints."},
    {"name": "AI Chat", "description": "Conversational AI and guided booking workflows."},
    {"name": "Customers", "description": "Manage customer profiles."},
    {"name": "Conversations", "description": "Manage customer chat sessions."},
    {"name": "Messages", "description": "Store and retrieve conversation messages."},
    {"name": "Service Requests", "description": "Vehicle service booking workflows."},
    {"name": "Test Drive Requests", "description": "Vehicle test-drive booking workflows."},
    {"name": "Complaints", "description": "Customer complaints and status tracking."},
]

class RequestSizeLimitMiddleware:
    """Pure ASGI middleware enforcing MAX_REQUEST_BODY_BYTES for header and streamed bodies."""

    def __init__(self, app_asgi):
        self.app_asgi = app_asgi

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app_asgi(scope, receive, send)
            return

        max_bytes = max(1, int(settings.max_request_body_bytes))
        headers = {
            k.decode("latin-1").lower(): v.decode("latin-1")
            for k, v in scope.get("headers", [])
        }

        content_length_raw = headers.get("content-length")
        if content_length_raw is not None:
            try:
                content_length = int(content_length_raw)
            except ValueError:
                response = JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content={"detail": "Invalid Content-Length header."},
                )
                await response(scope, receive, send)
                return

            if content_length > max_bytes:
                response = JSONResponse(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    content={
                        "detail": (
                            f"Request payload too large. Maximum allowed size is {max_bytes} bytes."
                        )
                    },
                )
                await response(scope, receive, send)
                return

        if scope.get("method", "GET").upper() not in {"POST", "PUT", "PATCH"}:
            await self.app_asgi(scope, receive, send)
            return

        chunks: list[bytes] = []
        total_bytes = 0
        more_body = True

        while more_body:
            message = await receive()
            if message["type"] == "http.disconnect":
                await self.app_asgi(scope, receive, send)
                return
            if message["type"] != "http.request":
                continue

            chunk = message.get("body", b"")
            total_bytes += len(chunk)
            if total_bytes > max_bytes:
                response = JSONResponse(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    content={
                        "detail": (
                            f"Request payload too large. Maximum allowed size is {max_bytes} bytes."
                        )
                    },
                )
                await response(scope, receive, send)
                return

            if chunk:
                chunks.append(chunk)
            more_body = message.get("more_body", False)

        buffered_body = b"".join(chunks)
        body_sent = False

        async def replay_receive():
            nonlocal body_sent
            if not body_sent:
                body_sent = True
                return {
                    "type": "http.request",
                    "body": buffered_body,
                    "more_body": False,
                }
            return await receive()

        await self.app_asgi(scope, replay_receive, send)


app = FastAPI(
    title="Car Agent AI API",
    description="Backend API for Car Agent AI (Tata Motors Passenger Vehicles).",
    version="0.2.0",
    openapi_tags=OPENAPI_TAGS,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)

app.add_middleware(RequestSizeLimitMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
    allow_headers=[
        "Accept",
        "Authorization",
        "Content-Type",
        "X-Admin-Key",
        "X-CSRF-Token",
        "X-Customer-Token",
    ],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Attach standard HTTP security headers to all responses."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Prevent internal exception details or stack traces from leaking to clients."""
    logger.error(
        "Unhandled error on %s %s: %s",
        request.method,
        request.url.path,
        exc.__class__.__name__,
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An internal server error occurred."},
    )


@app.get("/health", tags=["Health"], summary="Health check")
def health_check() -> dict[str, str]:
    """Verify that the FastAPI backend service is running."""
    return {
        "status": "ok",
        "service": "Car Agent AI Backend",
        "message": "Backend is running",
    }


app.include_router(api_router)
