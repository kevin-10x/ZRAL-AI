"""Zral AI server-to-server adapter for Hauzral central billing's test contract.

Central billing owns its intents and synthetic test-pass ledger. This adapter never
writes a production or local direct-mode entitlement, nor calls Paystack directly.
"""
from datetime import datetime, timezone
import json
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener
from uuid import uuid4

import jwt
from fastapi import HTTPException

from app.core.config import Settings
from app.models.entities import WorkspaceMember, WorkspaceRole
from app.services.paystack_billing import NoRedirect, is_checkout_url

PRODUCT = "zral-ai"
AUDIENCE = "hauzral-central-billing-test"
AMOUNT_MINOR = 50000
PERIOD_DAYS = 30
REFERENCE = re.compile(r"hzb-test-[a-f0-9-]{36}\Z")
FIXTURE_EMAIL = re.compile(r"[a-zA-Z0-9._+-]+@example\.(com|org|net)\Z")
KEY = re.compile(r"[A-Za-z0-9_-]{43,128}\Z")
CHANNELS = {"card", "mobile_money"}
ACCESS_CODE = re.compile(r"(?!sk_|pk_|whsec_)[A-Za-z0-9_-]{8,128}\Z")
MAX_RESPONSE = 64 * 1024


def validate_settings(settings: Settings) -> None:
    try:
        origin = urlsplit(settings.central_billing_origin)
        valid_origin = (
            origin.scheme == "https" and bool(origin.hostname)
            and origin.netloc == origin.hostname and origin.path in ("", "/")
            and not origin.query and not origin.fragment
        )
    except ValueError:
        valid_origin = False
    if not (
        settings.app_env == "billing-test"
        and settings.paystack_billing_mode == "central-test"
        and settings.database_url.startswith("postgresql")
        and len(settings.secret_key) >= 32
        and valid_origin
        and KEY.fullmatch(settings.central_billing_assertion_key)
        and settings.central_billing_assertion_key != settings.secret_key
        # These modes must never be mixed. No direct provider key or caller-
        # configured amount in central mode; the central catalog owns price.
        and not settings.paystack_secret_key
        and not settings.paystack_callback_url
        and settings.paystack_monthly_amount_minor == 0
    ):
        raise HTTPException(503, "Central sandbox billing is disabled or not isolated")


def mint_assertion(settings: Settings, member: WorkspaceMember) -> str:
    validate_settings(settings)
    user = member.user
    # Resolve both actor and tenant from the durable membership validated by the
    # app's auth dependency. Do not use a browser header or payload as identity.
    if (
        member.role != WorkspaceRole.OWNER or user is None or not user.is_active
        or user.id != member.user_id or member.workspace_id is None
        or not FIXTURE_EMAIL.fullmatch(user.email) or len(user.email) > 120
    ):
        raise HTTPException(403, "Synthetic workspace owner required")
    now = int(time.time())
    return jwt.encode({
        "iss": PRODUCT, "aud": AUDIENCE, "scope": "billing:admin",
        "sub": "test-" + str(user.id), "tenant": "test-" + str(member.workspace_id),
        "email": user.email.lower(), "jti": "test-" + str(uuid4()),
        "iat": now, "exp": now + 90,
    }, settings.central_billing_assertion_key, algorithm="HS256", headers={"typ": "JWT"})


def _transport(url: str, token: str, payload: dict) -> tuple[int, dict]:
    """Single bounded, no-redirect HTTPS POST; never return upstream error text."""
    request = Request(
        url, data=json.dumps(payload, separators=(",", ":")).encode(),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"}, method="POST",
    )
    try:
        with build_opener(NoRedirect).open(request, timeout=10) as response:
            raw = response.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE:
                raise ValueError("Oversized central response")
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise ValueError("Invalid central response")
            return response.status, result
    except HTTPError as exc:
        # Never parse or relay the provider's body, which may include context or credentials.
        return exc.code, {}
    except (URLError, OSError, TypeError, ValueError):
        raise HTTPException(503, "Central sandbox unavailable; reconnect and check existing reference") from None


def _timestamp(value: object, *, optional: bool = False) -> str | None:
    if value is None and optional:
        return None
    if not isinstance(value, str) or len(value) > 40:
        raise ValueError()
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError()
    return parsed.astimezone(timezone.utc).isoformat()


def _reference(value: object) -> str:
    if not isinstance(value, str) or not REFERENCE.fullmatch(value):
        raise ValueError()
    return value


def _payment(record: dict, *, pending: bool) -> dict:
    if not isinstance(record, dict):
        raise ValueError()
    if record.get("currency") != "KES" or type(record.get("amountMinor")) is not int or record["amountMinor"] != AMOUNT_MINOR or record.get("channel") not in CHANNELS:
        raise ValueError()
    result = {"reference": _reference(record.get("reference")), "amount_minor": AMOUNT_MINOR, "channel": record["channel"]}
    if pending:
        status = record.get("status")
        url = record.get("checkoutUrl")
        if status not in {"awaiting-verification", "initialization-uncertain"}:
            raise ValueError()
        # Ownership is mandatory. A second owner may see/verify the same
        # workspace reference, but never gets its initiation capability.
        owner = record.get("ownerMayResume")
        popup = record.get("popupAvailable")
        if type(owner) is not bool or type(popup) is not bool or "accessCode" not in record:
            raise ValueError()
        code = record["accessCode"]
        if url is not None and not is_checkout_url(url):
            raise ValueError()
        if code is not None and (not isinstance(code, str) or not ACCESS_CODE.fullmatch(code)):
            raise ValueError()
        if not owner and (url is not None or code is not None or popup):
            raise ValueError()
        if status == "initialization-uncertain" and (url is not None or code is not None or popup):
            raise ValueError()
        if popup != bool(owner and status == "awaiting-verification" and url is not None and code is not None):
            raise ValueError()
        if code is not None and not popup:
            raise ValueError()
        result.update({
            "status": status, "checkout_url": url, "access_code": code,
            "owner_may_resume": owner, "popup_available": popup,
        })
    else:
        result["verified_at"] = _timestamp(record.get("verifiedAt"))
    return result


def validate_view(data: dict, action: str) -> dict:
    """Fail closed if price, product, mode or entitlement semantics ever drift."""
    try:
        if (
            data.get("mode") != "test" or data.get("product") != PRODUCT
            or data.get("priceStatus") != "approved-private-test-only"
            or type(data.get("amountMinor")) is not int or data["amountMinor"] != AMOUNT_MINOR
            or data.get("currency") != "KES" or type(data.get("intervalDays")) is not int
            or data["intervalDays"] != PERIOD_DAYS or data.get("autoRenew") is not False
            or data.get("productionEntitlement") is not False
            or not isinstance(data.get("testPass"), dict)
            or type(data["testPass"].get("active")) is not bool
            or "receipt" not in data or "pending" not in data
        ):
            raise ValueError()
        test_pass = data["testPass"]
        expiry = _timestamp(test_pass.get("expiresAt"), optional=True)
        if bool(data["receipt"] is not None) != bool(expiry is not None):
            raise ValueError()
        receipt = None if data["receipt"] is None else _payment(data["receipt"], pending=False)
        pending = None if data["pending"] is None else _payment(data["pending"], pending=True)
        if test_pass["active"] and (receipt is None or pending is not None):
            raise ValueError()
        if receipt and pending and receipt["reference"] == pending["reference"]:
            raise ValueError()
        verification = data.get("verification")
        if (action == "verify" and (verification not in {"confirmed", "pending"} or (verification == "confirmed" and receipt is None) or (verification == "pending" and pending is None))) or (action != "verify" and verification is not None):
            raise ValueError()
        return {
            "active": test_pass["active"], "expiry": expiry, "receipt": receipt,
            "pending": pending, "verification": verification,
        }
    except (AttributeError, KeyError, TypeError, ValueError):
        raise HTTPException(503, "Central sandbox response failed safety checks; no access presumed") from None


def call(settings: Settings, member: WorkspaceMember, action: str, payload: dict) -> dict:
    token = mint_assertion(settings, member)
    if action not in {"status", "checkout", "verify"}:
        raise HTTPException(400, "Unsupported billing operation")
    origin = settings.central_billing_origin.rstrip("/")
    status, data = _transport(origin + "/v1/products/" + PRODUCT + "/" + action, token, payload)
    if status != 200:
        if status in {400, 404, 409, 429}:
            message = {
                400: "Invalid sandbox request",
                404: "Payment reference not found",
                409: "Sandbox billing conflict; check existing reference",
                429: "Too many actions; wait and check existing reference",
            }[status]
            raise HTTPException(status, message)
        raise HTTPException(503, "Central sandbox unavailable; reconnect and check existing reference")
    view = validate_view(data, action)
    if action == "verify" and view["verification"] == "pending" and view["pending"]["reference"] != payload["reference"]:
        raise HTTPException(503, "Central sandbox response failed reference check; no access presumed")
    return view


def app_status(view: dict, settings: Settings) -> dict:
    """Only safe rendering fields; no signed assertion, email, key or production grants."""
    payments = []
    if view["pending"]:
        p = view["pending"]
        payments.append({
            "reference": p["reference"], "state": "unconfirmed", "amount_minor": AMOUNT_MINOR,
            "created_at": None, "access_until": None, "can_resume": p["owner_may_resume"] and (p["checkout_url"] is not None or (settings.central_popup_test_enabled and p["popup_available"])),
            "channel": p["channel"], "request_id": None,
        })
    if view["receipt"]:
        p = view["receipt"]
        payments.append({
            "reference": p["reference"], "state": "verified", "amount_minor": AMOUNT_MINOR,
            "created_at": p["verified_at"], "access_until": view["expiry"], "can_resume": False,
            "channel": p["channel"], "request_id": None,
        })
    return {
        "enabled": True, "mode": "test", "backend": "central", "currency": "KES",
        "amount_minor": AMOUNT_MINOR, "period_days": PERIOD_DAYS, "access_until": view["expiry"],
        "test_pass_active": view["active"], "production_entitlement": False,
        "pending_channel": view["pending"]["channel"] if view["pending"] else None,
        "pending_status": view["pending"]["status"] if view["pending"] else None,
        "pending_owner_may_resume": bool(view["pending"] and view["pending"]["owner_may_resume"]),
        "pending_popup_available": bool(settings.central_popup_test_enabled and view["pending"] and view["pending"]["popup_available"]),
        "pending_redirect_available": bool(view["pending"] and view["pending"]["owner_may_resume"] and view["pending"]["checkout_url"]),
        "payments": payments,
    }


def resume_capability(view: dict, settings: Settings, reference: str, flow: str) -> dict:
    """One same-intent capability, only after a fresh owner-scoped status read.

    This does not call initialize or verify. Browser must explicitly request
    one flow; never disclose both capabilities in status/history or checkout.
    """
    pending = view["pending"]
    if pending is None or pending["reference"] != reference or view["active"]:
        raise HTTPException(409, "This test reference is not pending; refresh status")
    if not pending["owner_may_resume"]:
        raise HTTPException(403, "Only the initiating owner can resume this test checkout")
    if pending["status"] != "awaiting-verification":
        raise HTTPException(409, "Checkout uncertain; verify the existing reference instead")
    response = {"mode": "test", "backend": "central", "production_entitlement": False, "reference": reference}
    if flow == "popup":
        if not settings.central_popup_test_enabled or not pending["popup_available"] or not pending["access_code"]:
            raise HTTPException(503, "Secure test Popup unavailable; check existing reference or use hosted fallback")
        response["access_code"] = pending["access_code"]
    elif flow == "redirect":
        if not pending["checkout_url"]:
            raise HTTPException(409, "Hosted test checkout unavailable; verify existing reference")
        response["authorization_url"] = pending["checkout_url"]
    else:
        raise HTTPException(422, "Choose a supported test checkout flow")
    return response
