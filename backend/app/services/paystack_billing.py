"""Paystack test checkout only. Never accept or store card/M-Pesa credentials."""
from datetime import UTC, datetime, timedelta
import hashlib
import hmac
import json
import re
from urllib.error import URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.entities import BillingPayment, Workspace

REFERENCE = re.compile(r"zral-[a-f0-9]{32}\Z")
MAX_BODY = 64 * 1024
PERIOD_DAYS = 30


def is_checkout_url(value: object) -> bool:
    if not isinstance(value, str) or len(value) > 2048:
        return False
    try:
        url = urlsplit(value)
        return url.scheme == "https" and url.netloc == "checkout.paystack.com" and bool(url.path.strip("/")) and not url.fragment
    except ValueError:
        return False


def validate_settings(settings: Settings) -> None:
    try:
        callback = urlsplit(settings.paystack_callback_url)
        valid_callback = (
            callback.scheme == "https" and callback.hostname and callback.netloc == callback.hostname
            and callback.path.endswith("/billing") and not callback.query and not callback.fragment
        )
    except ValueError:
        valid_callback = False
    if not (
        settings.app_env == "billing-test"
        and settings.paystack_billing_mode == "test"
        and not settings.central_billing_origin and not settings.central_billing_assertion_key and not settings.central_popup_test_enabled
        and settings.paystack_secret_key.startswith("sk_test_")
        and len(settings.paystack_secret_key) > 20
        and settings.database_url.startswith("postgresql")
        and len(settings.secret_key) >= 32
        and 0 < settings.paystack_monthly_amount_minor <= 1_000_000_000
        and valid_callback
    ):
        raise HTTPException(503, "Sandbox billing is disabled; isolated PostgreSQL staging is required")


def require_durable_db(db: Session) -> None:
    if db.get_bind().dialect.name != "postgresql":
        raise HTTPException(503, "Sandbox billing requires durable PostgreSQL")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def call_paystack(settings: Settings, path: str, body: dict | None = None) -> dict:
    """Use a fixed origin and no redirects, keeping the test key server-side."""
    validate_settings(settings)
    if path != "/transaction/initialize" and not (
        path.startswith("/transaction/verify/") and REFERENCE.fullmatch(path.removeprefix("/transaction/verify/"))
    ):
        raise HTTPException(400, "Invalid Paystack operation")
    headers = {"Authorization": "Bearer " + settings.paystack_secret_key, "Content-Type": "application/json"}
    request = Request("https://api.paystack.co" + path, data=json.dumps(body).encode() if body is not None else None, headers=headers)
    try:
        with build_opener(NoRedirect).open(request, timeout=6) as response:
            raw = response.read(MAX_BODY + 1)
            if len(raw) > MAX_BODY:
                raise ValueError("Oversized response")
            result = json.loads(raw)
        if not isinstance(result, dict) or result.get("status") is not True or not isinstance(result.get("data"), dict):
            raise ValueError("Invalid response")
        return result["data"]
    except (URLError, ValueError, OSError, TypeError):
        raise HTTPException(502, "Test checkout provider unavailable; verify existing reference before retry") from None


def signature_valid(settings: Settings, body: bytes, signature: str | None) -> bool:
    if not signature or not re.fullmatch(r"[a-f0-9]{128}", signature):
        return False
    expected = hmac.new(settings.paystack_secret_key.encode(), body, hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected, signature)


def utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def latest_access(db: Session, workspace_id: UUID) -> datetime | None:
    return utc(db.scalar(select(func.max(BillingPayment.access_until)).where(BillingPayment.workspace_id == workspace_id)))


def workspace_lock(db: Session, workspace_id: UUID) -> None:
    if db.scalar(select(Workspace.id).where(Workspace.id == workspace_id).with_for_update()) is None:
        raise HTTPException(404, "Workspace not found")


def initialize(db: Session, settings: Settings, workspace_id: UUID, payer_email: str, request_id: UUID) -> BillingPayment:
    # Serialize new intents and renewal grants per workspace.
    workspace_lock(db, workspace_id)
    existing = db.scalar(select(BillingPayment).where(BillingPayment.workspace_id == workspace_id, BillingPayment.request_id == request_id).with_for_update())
    if existing is not None:
        if existing.payer_email != payer_email or existing.paid_at is not None or not is_checkout_url(existing.checkout_url):
            raise HTTPException(409, "Existing checkout cannot be retried; verify its reference or contact staging support")
        db.commit()
        return existing

    payment = BillingPayment(
        reference="zral-" + uuid4().hex, request_id=request_id, workspace_id=workspace_id,
        payer_email=payer_email, amount_minor=settings.paystack_monthly_amount_minor, currency="KES",
    )
    db.add(payment)
    # Persist intent BEFORE contacting Paystack. Do not resend an ambiguous request.
    db.commit()
    callback = settings.paystack_callback_url + "?" + urlencode({"workspace_id": str(workspace_id)})
    data = call_paystack(settings, "/transaction/initialize", {
        "email": payer_email, "amount": str(payment.amount_minor), "currency": "KES",
        "reference": payment.reference, "callback_url": callback,
        "metadata": {"product": "zral-ai", "purpose": "sandbox-workspace-access"},
    })
    checkout = data.get("authorization_url")
    if data.get("reference") != payment.reference or not is_checkout_url(checkout):
        raise HTTPException(502, "Invalid test checkout response")
    payment.checkout_url = checkout
    db.commit()
    return payment


def confirm(db: Session, settings: Settings, reference: str, workspace_id: UUID | None = None) -> BillingPayment | None:
    if not REFERENCE.fullmatch(reference):
        return None
    statement = select(BillingPayment.workspace_id).where(BillingPayment.reference == reference)
    if workspace_id is not None:
        statement = statement.where(BillingPayment.workspace_id == workspace_id)
    actual_workspace_id = db.scalar(statement)
    if actual_workspace_id is None:
        return None
    # Scope to persisted workspace, serialize grants; duplicate webhooks cannot extend twice.
    workspace_lock(db, actual_workspace_id)
    payment = db.scalar(select(BillingPayment).where(BillingPayment.reference == reference, BillingPayment.workspace_id == actual_workspace_id).with_for_update())
    if payment is None:
        return None
    if payment.paid_at is not None:
        db.commit()
        return payment
    data = call_paystack(settings, "/transaction/verify/" + reference)
    if data.get("status") != "success":
        db.commit()
        return payment
    customer = data.get("customer")
    if (
        data.get("domain") != "test" or data.get("reference") != reference
        or type(data.get("amount")) is not int or data["amount"] != payment.amount_minor
        or data.get("currency") != payment.currency
        or not isinstance(customer, dict) or not isinstance(customer.get("email"), str)
        or customer["email"].casefold() != payment.payer_email.casefold()
    ):
        raise HTTPException(409, "Verified payment does not match sandbox intent")
    now = datetime.now(UTC)
    payment.paid_at = now
    payment.access_until = max(now, latest_access(db, payment.workspace_id) or now) + timedelta(days=PERIOD_DAYS)
    db.commit()
    return payment
