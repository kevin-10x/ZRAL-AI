"""Loopback-only durable staging entrypoint serving the existing React product.

No real customer data, public ingress, live provider keys, or production deployment.
Build frontend with VITE_DURABLE_STAGE=true and VITE_API_BASE_URL=/api/v1.
"""
from pathlib import Path
import os

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.engine import make_url
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.core.config import settings
from app.core.database import engine
from app.main import app

EXPECTED_REVISION = "0009_paystack_test_billing"


def validate_private_stage() -> None:
    try:
        db = make_url(settings.database_url)
    except Exception:
        raise RuntimeError("Private stage requires isolated loopback PostgreSQL") from None
    if not (
        settings.app_env == "billing-test"
        and settings.api_v1_prefix == "/api/v1"
        and db.get_backend_name() == "postgresql"
        and db.host in {"127.0.0.1", "localhost"}
        and db.database in {"zral_billing_stage", "zral_billing_ci"}
        and len(settings.secret_key) >= 32
        and not settings.openai_api_key and not os.getenv("GEMINI_API_KEY")
        and settings.paystack_billing_mode in {"disabled", "test", "central-test"}
        and not settings.paystack_secret_key.startswith("sk_live_")
        and (not settings.central_popup_test_enabled or settings.paystack_billing_mode == "central-test")
    ):
        raise RuntimeError("Private stage requires local staging configuration, synthetic DB, and no live AI/payment credentials")
    if engine is None:
        raise RuntimeError("Private stage requires PostgreSQL")
    try:
        with engine.connect() as conn:
            revision = conn.scalar(text("SELECT version_num FROM alembic_version"))
        if revision != EXPECTED_REVISION:
            raise ValueError("Incorrect revision")
    except Exception:
        raise RuntimeError("Private stage requires the current migrated schema") from None


def create_app():
    validate_private_stage()
    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if not (dist / "index.html").is_file() or not (dist / "assets").is_dir() or 'name="zral-durable-stage" content="true"' not in (dist / "index.html").read_text(encoding="utf-8"):
        raise RuntimeError("Build the existing frontend with VITE_DURABLE_STAGE=true first")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.middleware("http")
    async def stage_local_only(request: Request, call_next):
        if request.client is None or request.client.host not in {"127.0.0.1", "::1"}:
            return JSONResponse({"detail": "Private local staging only"}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        # The third-party SDK is allowed only in a private central billing
        # document, behind an explicit test flag. No wildcard origins or
        # direct provider API calls from the SPA; unverified dependencies
        # remain blocked and the user can choose same-intent hosted fallback.
        popup_document = (
            settings.central_popup_test_enabled
            and settings.paystack_billing_mode == "central-test"
            and request.method == "GET"
            and request.url.path == "/billing"
        )
        script = "'self' https://js.paystack.co/v2/inline.js" if popup_document else "'self'"
        frame = "https://checkout.paystack.com https://standard.paystack.co" if popup_document else "'none'"
        connect = "'self' https://checkout.paystack.com https://standard.paystack.co" if popup_document else "'self'"
        response.headers["Content-Security-Policy"] = (
            f"default-src 'self'; script-src {script}; style-src 'self' 'unsafe-inline'; "
            f"img-src 'self' data: blob:; font-src 'self' data:; connect-src {connect}; "
            f"frame-src {frame}; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        )
        return response

    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="stage-assets")

    @app.get("/{spa_path:path}", include_in_schema=False)
    def frontend(spa_path: str):
        if spa_path == "api" or spa_path.startswith("api/") or "." in spa_path:
            raise HTTPException(404, "Not found")
        return FileResponse(dist / "index.html", media_type="text/html")

    return app
