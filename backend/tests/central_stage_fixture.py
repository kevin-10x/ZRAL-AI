"""Local browser fixture for the exact central Worker. No actual payment traffic."""
import json
import os
from pathlib import Path
import subprocess

from app.core.config import settings
from app.services import central_billing
from app.staging import create_app as create_private_app


def create_app():
    if (
        os.environ.get("ZRAL_CENTRAL_STAGE_FIXTURE") != "1"
        or settings.central_billing_assertion_key != "Z" * 43
        or settings.paystack_billing_mode != "central-test"
        or not settings.central_popup_test_enabled
        or settings.central_billing_origin != "https://billing.example.test"
        or settings.paystack_secret_key
    ):
        raise RuntimeError("Central browser fixture cannot start without explicit fixture settings")
    source = Path(os.environ["ZRAL_CENTRAL_REPO"]).resolve()
    database = os.environ["ZRAL_STAGE_CENTRAL_DATABASE"]
    control = os.environ["ZRAL_STAGE_FIXTURE_CONTROL"]
    audit = os.environ["ZRAL_STAGE_FIXTURE_AUDIT"]
    bridge = Path(__file__).with_name("central_worker_bridge.mjs")
    if not (source / "src/worker.mjs").is_file():
        raise RuntimeError("Exact central candidate checkout required")

    def fake_transport(url, token, payload):
        run = subprocess.run(
            ["node", str(bridge), str(source), database, control, audit],
            input=json.dumps({"url": url, "token": token, "body": payload}),
            text=True, capture_output=True, timeout=15, check=True,
        )
        response = json.loads(run.stdout)
        return response["status"], response["body"]

    central_billing._transport = fake_transport
    return create_private_app()
