"""Isolated Paystack sandbox endpoints with existing workspace authorization."""
import json
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.dependencies.auth import require_workspace_role
from app.models.entities import BillingPayment, WorkspaceMember, WorkspaceRole
from app.services import paystack_billing as billing, central_billing as central

router = APIRouter(tags=["sandbox billing"])
Owner = Annotated[WorkspaceMember, Depends(require_workspace_role(WorkspaceRole.OWNER))]
DB = Annotated[Session, Depends(get_db)]


def configured() -> None:
    if settings.paystack_billing_mode == "central-test":
        central.validate_settings(settings)
    else:
        billing.validate_settings(settings)


def billing_db(_: Annotated[None, Depends(configured)], db: DB) -> Session:
    billing.require_durable_db(db)
    return db


BillingDB = Annotated[Session, Depends(billing_db)]


class CheckoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    channel: Literal["card", "mobile_money"] | None = None


class VerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reference: str = Field(min_length=37, max_length=45, pattern=r"^(zral-[a-f0-9]{32}|hzb-test-[a-f0-9-]{36})$")


@router.get("/workspaces/{workspace_id}/billing")
def status(_: Annotated[None, Depends(configured)], member: Owner, db: BillingDB) -> dict:
    if settings.paystack_billing_mode == "central-test":
        return central.app_status(central.call(settings, member, "status", {}))
    payments = db.scalars(
        select(BillingPayment).where(BillingPayment.workspace_id == member.workspace_id)
        .order_by(BillingPayment.created_at.desc(), BillingPayment.reference.desc()).limit(10)
    ).all()
    return {
        "enabled": True, "mode": "test", "currency": "KES",
        "amount_minor": settings.paystack_monthly_amount_minor,
        "period_days": billing.PERIOD_DAYS,
        "access_until": billing.latest_access(db, member.workspace_id),
        "payments": [
            {
                "reference": payment.reference,
                "state": "verified" if payment.paid_at else "unconfirmed",
                "amount_minor": payment.amount_minor,
                "created_at": billing.utc(payment.created_at),
                "access_until": billing.utc(payment.access_until),
                "can_resume": not payment.paid_at and payment.payer_email == member.user.email
                    and billing.is_checkout_url(payment.checkout_url),
                # Only the original payer may resume using their idempotency request.
                "request_id": payment.request_id if payment.payer_email == member.user.email and not payment.paid_at else None,
            }
            for payment in payments
        ],
    }


@router.post("/workspaces/{workspace_id}/billing/checkout")
def checkout(payload: CheckoutRequest, _: Annotated[None, Depends(configured)], member: Owner, db: BillingDB) -> dict:
    if settings.paystack_billing_mode == "central-test":
        if payload.channel is None:
            raise HTTPException(422, "Choose a test payment channel")
        view = central.call(settings, member, "checkout", {"idempotencyKey": str(payload.request_id), "channel": payload.channel})
        pending = view["pending"]
        return {
            "mode": "test", "backend": "central",
            "reference": pending["reference"] if pending else None,
            "authorization_url": pending["checkout_url"] if pending else None,
            "pending_status": pending["status"] if pending else None,
            "test_pass_active": view["active"], "production_entitlement": False,
        }
    if payload.channel is not None:
        raise HTTPException(422, "Select channels only in central sandbox mode")
    payment = billing.initialize(db, settings, member.workspace_id, member.user.email, payload.request_id)
    return {"mode": "test", "reference": payment.reference, "authorization_url": payment.checkout_url}


@router.post("/workspaces/{workspace_id}/billing/verify")
def verify(payload: VerifyRequest, _: Annotated[None, Depends(configured)], member: Owner, db: BillingDB) -> dict:
    if settings.paystack_billing_mode == "central-test":
        if not central.REFERENCE.fullmatch(payload.reference):
            raise HTTPException(422, "Central test reference required")
        view = central.call(settings, member, "verify", {"reference": payload.reference})
        return {
            "mode": "test", "backend": "central",
            "status": "success" if view["verification"] == "confirmed" else "pending",
            "access_until": view["expiry"], "test_pass_active": view["active"],
            "production_entitlement": False,
        }
    if not billing.REFERENCE.fullmatch(payload.reference):
        raise HTTPException(422, "Direct test reference required")
    payment = billing.confirm(db, settings, payload.reference, member.workspace_id)
    if payment is None:
        raise HTTPException(404, "Payment reference not found")
    return {"mode": "test", "status": "success" if payment.paid_at else "pending", "access_until": billing.utc(payment.access_until)}


@router.post("/billing/paystack/webhook")
async def webhook(request: Request, db: BillingDB) -> dict:
    # Central billing has exactly one separate merchant webhook; do not
    # ingest or relay any direct provider events in central-test mode.
    if settings.paystack_billing_mode == "central-test":
        raise HTTPException(503, "Direct Paystack webhook is disabled in central sandbox mode")
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > billing.MAX_BODY:
            raise HTTPException(413, "Webhook body too large")
    if not billing.signature_valid(settings, bytes(raw), request.headers.get("x-paystack-signature")):
        raise HTTPException(401, "Invalid webhook signature")
    try:
        event = json.loads(raw)
        if not isinstance(event, dict) or not isinstance(event.get("data"), dict):
            raise ValueError()
    except (ValueError, TypeError):
        raise HTTPException(400, "Invalid webhook payload") from None
    if event.get("event") == "charge.success":
        reference = event["data"].get("reference")
        if isinstance(reference, str) and billing.REFERENCE.fullmatch(reference):
            billing.confirm(db, settings, reference)
    # Other product references are safely ignored, no provider call.
    return {"received": True}
