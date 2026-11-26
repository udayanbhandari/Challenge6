"""FastAPI Application entry point for Urban Air Quality Assistant."""

import json
import logging
import time
from collections import defaultdict
from collections.abc import AsyncGenerator, Awaitable, Callable, MutableMapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from starlette.types import Scope

from app.config import get_settings
from app.constants import DEFAULT_RATE_LIMIT_PER_MINUTE
from app.routes import api_router

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
logger = logging.getLogger(__name__)
ASGISend = Callable[[MutableMapping[str, Any]], Awaitable[None]]
ASGIReceive = Callable[[], Awaitable[MutableMapping[str, Any]]]
ASGICallable = Callable[[Scope, ASGIReceive, ASGISend], Awaitable[None]]

SECURITY_HEADERS = [
    (
        b"content-security-policy",
        (
            b"default-src 'self'; script-src 'self'; style-src 'self'; "
            b"img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self';"
        ),
    ),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"strict-origin-when-cross-origin"),
    (
        b"permissions-policy",
        b"geolocation=(), camera=(), microphone=(), payment=()",
    ),
]


class SecurityHeadersMiddleware:
    """Attach hardened HTTP security headers (strict CSP without inline scripts)."""

    def __init__(self, app: ASGICallable) -> None:
        """Initialize middleware with target ASGI callable."""
        self.app = app

    async def __call__(
        self, scope: Scope, receive: ASGIReceive, send: ASGISend
    ) -> None:
        """Add CSP, nosniff, and frame guard headers to HTTP responses."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = str(scope.get("path", ""))

        async def send_with_headers(message: MutableMapping[str, Any]) -> None:
            if message["type"] == "http.response.start":
                existing: list[tuple[bytes, bytes]] = list(message.get("headers", []))
                existing.extend(SECURITY_HEADERS)
                if path.startswith("/static/"):
                    existing.append((b"cache-control", b"public, max-age=86400"))
                elif path.startswith("/api/"):
                    existing.append((b"cache-control", b"no-store"))
                message["headers"] = existing
            await send(message)

        await self.app(scope, receive, send_with_headers)


class RateLimitMiddleware:
    """Sliding-window token rate limiter per client host IP."""

    def __init__(
        self, app: ASGICallable, max_requests: int = DEFAULT_RATE_LIMIT_PER_MINUTE
    ) -> None:
        """Initialize rate limiter with configured request budget."""
        self.app = app
        self.max_requests = max_requests
        self.requests_log: dict[str, list[float]] = defaultdict(list)

    async def __call__(
        self, scope: Scope, receive: ASGIReceive, send: ASGISend
    ) -> None:
        """Reject client IP if request count in rolling 60s exceeds limit."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        client = scope.get("client")
        client_ip = (
            client[0] if isinstance(client, tuple | list) and client else "127.0.0.1"
        )
        now = time.time()
        window_start = now - 60.0

        timestamps = [t for t in self.requests_log[client_ip] if t > window_start]
        self.requests_log[client_ip] = timestamps

        if len(timestamps) >= self.max_requests:
            logger.warning("Rate limit exceeded for client IP: %s", client_ip)
            body = json.dumps(
                {
                    "detail": "Rate limit exceeded. Please wait a moment before sending more requests."
                }
            ).encode("utf-8")
            err = Response(
                content=body,
                status_code=429,
                media_type="application/json",
                headers={"Retry-After": "60"},
            )
            await err(scope, receive, send)
            return

        self.requests_log[client_ip].append(now)
        await self.app(scope, receive, send)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Pre-warm configuration singleton on startup and close shared clients on shutdown."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logging.getLogger("app").setLevel(logging.INFO)
    settings = get_settings()
    logger.info("Loaded GEMINI_MODEL: %s", settings.gemini_model)
    yield
    from app.services.air_quality import close_shared_client

    await close_shared_client()


def _mount_static_files(app: FastAPI) -> None:
    """Mount static asset directory and register index landing handler."""
    if not STATIC_DIR.exists():
        return
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    async def serve_index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/favicon.ico", include_in_schema=False)
    async def serve_favicon() -> Response:
        svg_favicon = (
            "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'>"
            "<text y='.9em' font-size='90'>☁️</text></svg>"
        )
        return Response(content=svg_favicon, media_type="image/svg+xml")


def create_app() -> FastAPI:
    """Instantiate and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title="Urban Air Quality Assistant",
        description="GenAI-powered personalized winter smog defense for families",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    app.add_middleware(RateLimitMiddleware, max_requests=settings.rate_limit_per_minute)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:8000", "http://127.0.0.1:8000"],
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )
    app.include_router(api_router)
    _mount_static_files(app)
    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    cfg = get_settings()
    uvicorn.run("app.main:app", host=cfg.app_host, port=cfg.app_port, reload=cfg.debug)
