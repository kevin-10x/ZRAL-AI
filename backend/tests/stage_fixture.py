"""Only for local/CI UI tests. Never run against actual Paystack."""
import json
import os
from pathlib import Path

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.entities import BillingPayment
from app.services import paystack_billing as billing
from app.staging import create_app as create_private_app


def create_app():
    if os.environ.get("ZRAL_STAGE_UI_FIXTURE") != "1" or settings.paystack_secret_key != "sk_test_synthetic_ui_fixture_never_real":
        raise RuntimeError("Synthetic UI provider fixture cannot start without explicit fixture settings")
    control = Path(os.environ["ZRAL_STAGE_FIXTURE_CONTROL"])
    audit = Path(os.environ["ZRAL_STAGE_FIXTURE_AUDIT"])

    def fake_provider(_settings, endpoint, data=None):
        with audit.open("a") as log:
            log.write(("initialize" if data else "verify") + "\n")
        if endpoint == "/transaction/initialize":
            with SessionLocal() as db:
                payment = db.get(BillingPayment, data["reference"])
                assert payment is not None and payment.currency == "KES" and str(payment.amount_minor) == data["amount"]
            return {"reference": data["reference"], "authorization_url": "https://checkout.paystack.com/fixture-" + data["reference"]}
        reference = endpoint.rsplit("/", 1)[1]
        with SessionLocal() as db:
            payment = db.get(BillingPayment, reference)
            assert payment is not None
            state = json.loads(control.read_text())["state"]
            return {
                "status": state, "domain": "test", "reference": reference,
                "amount": payment.amount_minor, "currency": "KES", "customer": {"email": payment.payer_email},
            }

    billing.call_paystack = fake_provider
    return create_private_app()
