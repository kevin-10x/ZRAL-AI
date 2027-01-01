from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import hashlib
import hmac
import json
import os
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import create_access_token
from app.main import app
from app.models.entities import BillingPayment, User, Workspace, WorkspaceMember, WorkspaceRole, WorkspaceType
from app.services import paystack_billing as billing


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    # Local SQLite fixture exercises actual API/auth/SQLAlchemy transaction paths.
    # Its guard is explicitly replaced only in these request tests; production
    # requires PostgreSQL (and a separate test below verifies the guard).
    pg_url = os.getenv("ZRAL_BILLING_TEST_DB_URL")
    pg_control = None
    schema = "billing_test_" + uuid4().hex
    if pg_url:
        from sqlalchemy.engine import make_url
        parsed = make_url(pg_url)
        if parsed.host not in {"localhost", "127.0.0.1"} or parsed.database != "zral_billing_ci":
            raise RuntimeError("Billing tests require isolated local zral_billing_ci")
        pg_control = create_engine(pg_url)
        with pg_control.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        engine = create_engine(pg_url, connect_args={"options": f"-csearch_path={schema}"})
    else:
        engine = create_engine(f"sqlite:///{tmp_path / 'billing.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine, tables=[User.__table__, Workspace.__table__, WorkspaceMember.__table__, BillingPayment.__table__])
    SessionLocal = sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(settings, "app_env", "billing-test")
    monkeypatch.setattr(settings, "database_url", "postgresql://fake:fake@127.0.0.1/staging")
    monkeypatch.setattr(settings, "secret_key", "synthetic-test-signing-secret-not-for-deployment")
    monkeypatch.setattr(settings, "paystack_billing_mode", "test")
    monkeypatch.setattr(settings, "paystack_secret_key", "sk_test_synthetic_fixture_not_a_real_key")
    monkeypatch.setattr(settings, "paystack_monthly_amount_minor", 10000)
    monkeypatch.setattr(settings, "paystack_callback_url", "https://staging.example.test/billing")
    if not pg_url:
        monkeypatch.setattr(billing, "require_durable_db", lambda _: None)

    with SessionLocal() as db:
        owner = User(full_name="Example Owner", email="owner@example.org", password_hash="fixture", is_active=True)
        viewer = User(full_name="Example Viewer", email="viewer@example.org", password_hash="fixture", is_active=True)
        outsider = User(full_name="Other Owner", email="other@example.org", password_hash="fixture", is_active=True)
        ws = Workspace(name="Demo", workspace_type=WorkspaceType.TEAM)
        other_ws = Workspace(name="Other", workspace_type=WorkspaceType.TEAM)
        db.add_all([owner, viewer, outsider, ws, other_ws])
        db.flush()
        db.add_all([
            WorkspaceMember(user_id=owner.id, workspace_id=ws.id, role=WorkspaceRole.OWNER),
            WorkspaceMember(user_id=viewer.id, workspace_id=ws.id, role=WorkspaceRole.VIEWER),
            WorkspaceMember(user_id=outsider.id, workspace_id=other_ws.id, role=WorkspaceRole.OWNER),
        ])
        db.commit()
        owner_id, viewer_id, outsider_id, ws_id, other_id = owner.id, viewer.id, outsider.id, ws.id, other_ws.id

    def override():
        with SessionLocal() as db:
            yield db

    app.dependency_overrides[get_db] = override

    calls = []
    verified = {}
    options = {}

    def fake_paystack(_settings, endpoint, data=None):
        calls.append((endpoint, data))
        if endpoint == "/transaction/initialize":
            with SessionLocal() as db:
                assert db.get(BillingPayment, data["reference"]) is not None, "Intent must already be durable"
            verified[data["reference"]] = {
                "status": "success", "domain": "test", "amount": int(data["amount"]),
                "currency": "KES", "reference": data["reference"], "customer": {"email": data["email"]},
            }
            return {"reference": data["reference"], "authorization_url": options.get("checkout_url", "https://checkout.paystack.com/example")}
        return verified[endpoint.rsplit("/", 1)[1]]

    monkeypatch.setattr(billing, "call_paystack", fake_paystack)
    try:
        with TestClient(app) as client:
            def headers(user_id):
                return {"Authorization": "Bearer " + create_access_token(user_id)[0]}

            yield {
                "client": client, "base": f"/api/v1/workspaces/{ws_id}/billing",
                "other_base": f"/api/v1/workspaces/{other_id}/billing",
                "owner": headers(owner_id), "viewer": headers(viewer_id), "outsider": headers(outsider_id),
                "calls": calls, "verified": verified, "options": options, "session": SessionLocal,
            }
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
        if pg_control is not None:
            with pg_control.begin() as connection:
                connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            pg_control.dispose()


def create_checkout(f, request_id=None):
    request_id = request_id or str(uuid4())
    response = f["client"].post(f["base"] + "/checkout", json={"request_id": request_id}, headers=f["owner"])
    assert response.status_code == 200, response.text
    return response.json()


def verify(f, reference, *, base=None, headers=None):
    return f["client"].post((base or f["base"]) + "/verify", json={"reference": reference}, headers=headers or f["owner"])


def web(f, reference, *, signed=True, event="charge.success"):
    body = json.dumps({"event": event, "data": {"reference": reference}}, separators=(",", ":")).encode()
    sig = hmac.new(settings.paystack_secret_key.encode(), body, hashlib.sha512).hexdigest()
    return f["client"].post("/api/v1/billing/paystack/webhook", content=body, headers={"x-paystack-signature": sig if signed else "a"*128})


def test_disabled_default():
    client = TestClient(app)
    assert client.get(f"/api/v1/workspaces/{uuid4()}/billing").status_code == 503


@pytest.mark.parametrize(("setting", "value"), [
    ("app_env", "production"),
    ("paystack_billing_mode", "live"),
    ("paystack_secret_key", "sk_live_not_permitted_even_for_testing"),
    ("paystack_monthly_amount_minor", 0),
    ("database_url", "sqlite:///temporary"),
    ("secret_key", ""),
    ("paystack_callback_url", "http://localhost/billing"),
    ("paystack_callback_url", "https://user:password@example.org/billing"),
    ("paystack_callback_url", "https://example.org/billing?redirect=bad"),
])
def test_config_fail_closed(sandbox, monkeypatch, setting, value):
    monkeypatch.setattr(settings, setting, value)
    assert sandbox["client"].get(sandbox["base"], headers=sandbox["owner"]).status_code == 503
    assert sandbox["calls"] == []


def test_durable_postgres_guard():
    with Session(create_engine("sqlite://")) as db, pytest.raises(Exception) as exc:
        billing.require_durable_db(db)
    assert exc.value.status_code == 503


def test_owner_only_and_server_amount(sandbox):
    f = sandbox
    assert f["client"].get(f["base"]).status_code == 401
    assert f["client"].get(f["base"], headers=f["viewer"]).status_code == 403
    assert f["client"].get(f["base"], headers=f["outsider"]).status_code == 404
    assert f["client"].post(f["base"] + "/checkout", json={"request_id": str(uuid4()), "amount": 1}, headers=f["owner"]).status_code == 422
    assert f["calls"] == []
    r = f["client"].get(f["base"], headers=f["owner"])
    assert r.json() == {"enabled": True, "mode": "test", "currency": "KES", "amount_minor": 10000, "period_days": 30, "access_until": None, "payments": []}


def test_initialize_persists_and_retries_idempotently(sandbox):
    f = sandbox
    req = str(uuid4())
    a = create_checkout(f, req)
    b = create_checkout(f, req)
    assert a == b and len(f["calls"]) == 1
    _, data = f["calls"][0]
    assert data["amount"] == "10000" and data["currency"] == "KES"
    assert data["email"] == "owner@example.org" and data["reference"] == a["reference"]
    assert data["callback_url"].startswith("https://staging.example.test/billing?workspace_id=")
    assert "plan" not in data and "subscription" not in data


def test_bad_checkout_url_not_exposed(sandbox):
    f = sandbox
    f["options"]["checkout_url"] = "https://checkout.paystack.com.evil.example/steal"
    req = str(uuid4())
    body = {"request_id": req}
    response = f["client"].post(f["base"] + "/checkout", json=body, headers=f["owner"])
    assert response.status_code == 502 and "evil" not in response.text
    assert f["client"].post(f["base"] + "/checkout", json=body, headers=f["owner"]).status_code == 409
    assert len(f["calls"]) == 1


def test_verify_isolation_pending_and_duplicate_events(sandbox):
    f = sandbox
    ref = create_checkout(f)["reference"]
    assert verify(f, ref, base=f["other_base"], headers=f["outsider"]).status_code == 404
    assert len(f["calls"]) == 1
    f["verified"][ref]["status"] = "pending"
    assert verify(f, ref).json()["status"] == "pending"
    assert web(f, ref, signed=False).status_code == 401
    f["verified"][ref]["status"] = "success"
    assert web(f, ref).status_code == 200
    first = verify(f, ref).json()
    assert first["status"] == "success"
    before = len(f["calls"])
    assert web(f, ref).status_code == 200
    assert verify(f, ref).json() == first
    assert len(f["calls"]) == before
    with f["session"]() as db:
        payment = db.get(BillingPayment, ref)
        assert payment.access_until - payment.paid_at == timedelta(days=30)
    assert f["client"].get(f["base"], headers=f["owner"]).json()["access_until"] == first["access_until"]


@pytest.mark.parametrize(("field", "value"), [
    ("domain", "live"), ("amount", 1), ("amount", "10000"), ("currency", "USD"),
    ("reference", "different"), ("customer", {"email": "somebody@example.org"}),
])
def test_mismatched_verification_cannot_grant_access(sandbox, field, value):
    f = sandbox
    ref = create_checkout(f)["reference"]
    f["verified"][ref][field] = value
    assert verify(f, ref).status_code == 409
    assert f["client"].get(f["base"], headers=f["owner"]).json()["access_until"] is None


def test_renewal_adds_exactly_30_days(sandbox):
    f = sandbox
    a = create_checkout(f)["reference"]
    assert verify(f, a).status_code == 200
    b = create_checkout(f)["reference"]
    assert verify(f, b).status_code == 200
    with f["session"]() as db:
        assert db.get(BillingPayment, b).access_until - db.get(BillingPayment, a).access_until == timedelta(days=30)


def test_unknown_and_other_product_webhook_ignored(sandbox):
    f = sandbox
    assert web(f, "erp-" + uuid4().hex).status_code == 200
    assert web(f, "zral-" + uuid4().hex).status_code == 200
    assert f["calls"] == []


def test_malformed_and_invalid_signature(sandbox):
    f = sandbox
    body = b"not json"
    sign = hmac.new(settings.paystack_secret_key.encode(), body, hashlib.sha512).hexdigest()
    path = "/api/v1/billing/paystack/webhook"
    assert f["client"].post(path, content=body, headers={"x-paystack-signature": sign}).status_code == 400
    assert f["client"].post(path, content=body, headers={"x-paystack-signature": "x"*128}).status_code == 401
    assert f["client"].post(path, content=b"a"*(billing.MAX_BODY+1)).status_code == 413
    assert f["calls"] == []


@pytest.mark.skipif(not os.getenv("ZRAL_BILLING_TEST_DB_URL"), reason="Requires isolated local PostgreSQL")
def test_postgres_concurrent_duplicate_and_renewal(sandbox):
    f = sandbox
    a = create_checkout(f)["reference"]
    b = create_checkout(f)["reference"]
    # Distinct grants are serialized against the same workspace. Replays of
    # each reference must not duplicate grant or provider verification.
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(lambda ref: verify(f, ref), [a, b, a, b]))
    assert all(r.status_code == 200 for r in responses)
    with f["session"]() as db:
        pa, pb = db.get(BillingPayment, a), db.get(BillingPayment, b)
        assert abs(pa.access_until - pb.access_until) == timedelta(days=30)
    assert len([call for call in f["calls"] if "/verify/" in call[0]]) == 2


def test_lost_checkout_response_recoverable_from_owner_ledger(sandbox):
    f = sandbox
    request_id = str(uuid4())
    checkout = create_checkout(f, request_id)
    status = f["client"].get(f["base"], headers=f["owner"]).json()
    assert len(status["payments"]) == 1
    payment = status["payments"][0]
    assert payment["reference"] == checkout["reference"]
    assert payment["request_id"] == request_id
    assert payment["state"] == "unconfirmed" and payment["can_resume"] is True
    other = f["client"].get(f["other_base"], headers=f["outsider"]).json()
    assert other["payments"] == [] and "payer_email" not in payment and "checkout_url" not in payment
    assert create_checkout(f, request_id) == checkout
    assert len(f["calls"]) == 1
    assert verify(f, checkout["reference"]).json()["status"] == "success"
    after = f["client"].get(f["base"], headers=f["owner"]).json()["payments"][0]
    assert after["state"] == "verified" and after["request_id"] is None and after["can_resume"] is False
