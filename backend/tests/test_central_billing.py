"""Central contract tests through the real Zral API and workspace authorization.

Set ZRAL_CENTRAL_REPO to execute the exact candidate Worker with persistent
SQLite and simulated Paystack. Otherwise the deterministic contract fixture
validates the same wire shape/identity/guard semantics in ordinary CI.
"""
from datetime import UTC, datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sqlite3
import subprocess
from uuid import uuid4

import jwt
import pytest
from sqlalchemy import select

from app.core.config import settings
from app.models.entities import BillingPayment, User, WorkspaceMember, WorkspaceRole
from app.services import central_billing as central
from tests.test_paystack_billing import sandbox  # existing synthetic auth + durable session fixture


@pytest.fixture
def central_stage(sandbox, tmp_path, monkeypatch):
    f = sandbox
    monkeypatch.setattr(settings, "paystack_billing_mode", "central-test")
    monkeypatch.setattr(settings, "paystack_secret_key", "")
    monkeypatch.setattr(settings, "paystack_monthly_amount_minor", 0)
    monkeypatch.setattr(settings, "paystack_callback_url", "")
    monkeypatch.setattr(settings, "central_billing_origin", "https://billing.example.test")
    monkeypatch.setattr(settings, "central_billing_assertion_key", "Z" * 43)
    monkeypatch.setattr(settings, "central_popup_test_enabled", True)
    datafile, audit, control = (tmp_path / name for name in ("central.sqlite", "audit.txt", "control.json"))
    control.write_text('{"state":"pending","loseInitialize":false}')
    calls = []
    repo = os.environ.get("ZRAL_CENTRAL_REPO")
    if repo:
        repo = str(Path(repo).resolve())
        assert (Path(repo) / "src/worker.mjs").is_file()

    def fake_status(account, claims):
        with sqlite3.connect(datafile) as db:
            row = db.execute("SELECT ref, idem, channel, url, state, verified_at, expiry, actor, email, code FROM intents WHERE account=?", (account,)).fetchone()
        expiry = row[6] if row and row[4] == "verified" else None
        pending = None
        receipt = None
        if row:
            if row[4] == "open":
                owner = row[7] == claims["sub"] and row[8] == claims["email"]
                code = row[9] if owner and row[3] else None
                pending = {"reference":row[0],"amountMinor":50000,"currency":"KES","channel":row[2],
                    "checkoutUrl":row[3] if owner else None,"accessCode":code,"ownerMayResume":owner,
                    "popupAvailable":bool(code),"status":"awaiting-verification" if row[3] else "initialization-uncertain"}
            else:
                receipt = {"reference":row[0],"amountMinor":50000,"currency":"KES","channel":row[2],
                    "verifiedAt":row[5]}
        return {"mode":"test","product":"zral-ai","priceStatus":"approved-private-test-only","amountMinor":50000,
            "currency":"KES","intervalDays":30,"autoRenew":False,"productionEntitlement":False,
            "testPass":{"active":bool(expiry),"expiresAt":expiry},"pending":pending,"receipt":receipt}

    if not repo:
        with sqlite3.connect(datafile) as db:
            db.execute("CREATE TABLE intents(account TEXT PRIMARY KEY,ref TEXT UNIQUE,idem TEXT,channel TEXT,url TEXT,state TEXT,verified_at TEXT,expiry TEXT,actor TEXT,email TEXT,code TEXT)")

    def transport(url, token, payload):
        claims = jwt.decode(token, "Z"*43, algorithms=["HS256"], audience=central.AUDIENCE)
        header = jwt.get_unverified_header(token)
        assert header == {"alg":"HS256","typ":"JWT"}
        assert claims["iss"] == "zral-ai" and claims["scope"] == "billing:admin"
        assert claims["tenant"].startswith("test-") and claims["sub"].startswith("test-")
        assert claims["jti"].startswith("test-") and claims["exp"] - claims["iat"] == 90
        assert central.FIXTURE_EMAIL.fullmatch(claims["email"])
        assert url.startswith("https://billing.example.test/v1/products/zral-ai/")
        action = url.rsplit("/",1)[-1]
        assert set(payload) == {"status":set(),"checkout":{"idempotencyKey","channel"},"verify":{"reference"}}[action]
        calls.append((action, claims, payload))
        if repo:
            process = subprocess.run(
                ["node", str(Path(__file__).with_name("central_worker_bridge.mjs")), repo, str(datafile), str(control), str(audit)],
                input=json.dumps({"url":url,"token":token,"body":payload}), text=True, capture_output=True, timeout=15, check=True,
            )
            result = json.loads(process.stdout)
            return result["status"], result["body"]
        account = claims["tenant"]
        if action == "status": return 200,fake_status(account,claims)
        if action == "checkout":
            c=json.loads(control.read_text())
            with sqlite3.connect(datafile) as db:
                row=db.execute("SELECT ref,idem,channel,url FROM intents WHERE account=?",(account,)).fetchone()
                if row and row[1]==payload["idempotencyKey"] and row[2]!=payload["channel"]:return 409,{}
                if not row:
                    ref="hzb-test-"+str(uuid4())
                    url=None if c.get("loseInitialize") else "https://checkout.paystack.com/fixture-"+ref
                    code = "fixturePopup"+ref.replace("-","") if url and not c.get("noCode") and not c.get("invalidCode") else None
                    db.execute("INSERT INTO intents(account,ref,idem,channel,url,state,actor,email,code) VALUES(?,?,?,?,?,'open',?,?,?)",(account,ref,payload["idempotencyKey"],payload["channel"],url,claims["sub"],claims["email"],code))
                    with audit.open("a") as stream:stream.write("initialize\n")
                    if not url:return 502,{}
            return 200,fake_status(account,claims)
        with sqlite3.connect(datafile) as db:
            row=db.execute("SELECT ref,state FROM intents WHERE account=? AND ref=?",(account,payload["reference"])).fetchone()
            if not row:return 404,{}
            if row[1]!="verified":
                with audit.open("a") as stream:stream.write("verify\n")
                if json.loads(control.read_text())["state"]=="success":
                    now=datetime.now(UTC)
                    db.execute("UPDATE intents SET state='verified',verified_at=?,expiry=? WHERE account=?",(now.isoformat(),(now+timedelta(days=30)).isoformat(),account))
            state=db.execute("SELECT state FROM intents WHERE account=?",(account,)).fetchone()[0]
        return 200,{**fake_status(account,claims),"verification":"confirmed" if state=="verified" else "pending"}

    monkeypatch.setattr(central, "_transport", transport)
    return {**f,"central_calls":calls,"control":control,"audit":audit,"central_repo":repo}


def status(f, base=None, headers=None):
    return f["client"].get(base or f["base"], headers=headers or f["owner"])


def checkout(f, request_id=None, channel="mobile_money", **extra):
    return f["client"].post(f["base"]+"/checkout", headers=f["owner"], json={"request_id":request_id or str(uuid4()),"channel":channel,**extra})


def verify(f, reference, base=None, headers=None):
    return f["client"].post((base or f["base"])+"/verify",headers=headers or f["owner"],json={"reference":reference})


def test_central_status_and_real_workspace_identity(central_stage):
    f=central_stage
    result=status(f)
    assert result.status_code==200
    assert result.json()=={"enabled":True,"mode":"test","backend":"central","currency":"KES","amount_minor":50000,
        "period_days":30,"access_until":None,"test_pass_active":False,"production_entitlement":False,
        "pending_channel":None,"pending_status":None,"pending_owner_may_resume":False,"pending_popup_available":False,"pending_redirect_available":False,"payments":[]}
    action,claims,payload=f["central_calls"][-1]
    assert action=="status" and payload=={}
    workspace_id=f["base"].split("/")[-2]
    owner_token=f["owner"]["Authorization"].split(" ")[1]
    user_id=jwt.decode(owner_token, settings.secret_key, algorithms=[settings.jwt_algorithm])["sub"]
    assert claims["tenant"]=="test-"+workspace_id and claims["sub"]=="test-"+user_id and claims["email"]=="owner@example.org"
    assert f["client"].get(f["base"]).status_code==401
    assert status(f,headers=f["viewer"]).status_code==403
    assert status(f,headers=f["outsider"]).status_code==404
    assert len(f["central_calls"])==1
    assert checkout(f, amount=1).status_code==422
    assert checkout(f, tenant="test-forged").status_code==422
    assert checkout(f, email="other@example.org").status_code==422
    assert checkout(f, product="erp").status_code==422
    assert checkout(f, actor="test-other").status_code==422
    assert checkout(f, channel=None).status_code==422
    assert len(f["central_calls"])==1


@pytest.mark.parametrize(("setting","value"),[
    ("app_env","production"),("paystack_billing_mode","live"),("paystack_secret_key","sk_test_direct_fixture"),
    ("paystack_secret_key","sk_live_fixture"),("paystack_monthly_amount_minor",50000),
    ("paystack_callback_url","https://staging.example.test/billing"),("central_billing_assertion_key","short"),
    ("central_billing_origin","http://billing.example.test"),("central_billing_origin","https://user:password@billing.example.test"),
    ("central_billing_origin","https://billing.example.test/checkout"),("database_url","sqlite://"),("secret_key","Z"*43),
])
def test_central_config_fails_before_transport(central_stage,monkeypatch,setting,value):
    f=central_stage
    monkeypatch.setattr(settings,setting,value)
    assert status(f).status_code==503
    assert not f["central_calls"]


def test_fixture_email_is_required_even_for_authenticated_owner(central_stage):
    f=central_stage
    with f["session"]() as db:
        user=db.scalar(select(User).where(User.email=="owner@example.org"))
        user.email="owner@unapproved.example.test";db.commit()
    assert status(f).status_code==403
    assert not f["central_calls"]


def test_central_pending_replay_and_active_pass_never_touch_direct_ledger(central_stage):
    f=central_stage
    key=str(uuid4())
    first=checkout(f,key).json()
    assert first["backend"]=="central" and first["production_entitlement"] is False
    ref=first["reference"]
    assert central.REFERENCE.fullmatch(ref)
    assert first["authorization_url"] is None and "access_code" not in first
    again=checkout(f,key)
    assert again.status_code==200 and again.json()==first
    assert f["audit"].read_text().splitlines().count("initialize")==1
    assert checkout(f,key,channel="card").status_code==409
    assert status(f,base=f["other_base"],headers=f["outsider"]).json()["payments"]==[]
    assert verify(f,ref,base=f["other_base"],headers=f["outsider"]).status_code==404
    current=status(f).json()
    assert current["pending_channel"]=="mobile_money" and current["pending_status"]=="awaiting-verification"
    assert current["pending_owner_may_resume"] and current["pending_popup_available"] and current["pending_redirect_available"]
    assert "access_code" not in current and "authorization_url" not in current
    assert current["payments"][0]["reference"]==ref and current["payments"][0]["state"]=="unconfirmed"
    assert "checkout_url" not in current["payments"][0] and "email" not in current["payments"][0]
    assert verify(f,ref).json()["status"]=="pending" and status(f).json()["access_until"] is None
    f["control"].write_text('{"state":"success"}')
    paid=verify(f,ref).json()
    assert paid["status"]=="success" and paid["test_pass_active"] is True and paid["production_entitlement"] is False
    after=status(f).json()
    assert after["test_pass_active"] and after["payments"][0]["state"]=="verified" and after["pending_status"] is None
    calls=f["audit"].read_text().splitlines()
    assert calls.count("verify")==2
    with ThreadPoolExecutor(max_workers=3) as pool:
        replay = list(pool.map(lambda _: verify(f, ref), range(3)))
    assert all(result.json()["status"] == "success" and result.json()["access_until"] == paid["access_until"] for result in replay)
    assert f["audit"].read_text().splitlines()==calls
    # A new key while active is not a renewal transaction.
    renewal=checkout(f,str(uuid4()))
    assert renewal.status_code==200 and renewal.json()["reference"] is None and renewal.json()["test_pass_active"] is True
    assert f["audit"].read_text().splitlines()==calls
    with f["session"]() as db:
        assert db.scalars(select(BillingPayment)).all()==[]


def test_central_ambiguous_initialization_held_in_durable_central_state(central_stage):
    f=central_stage
    f["control"].write_text('{"state":"pending","loseInitialize":true}')
    key=str(uuid4())
    assert checkout(f,key,channel="card").status_code==503
    held=status(f).json()
    ref=held["payments"][0]["reference"]
    assert held["pending_status"]=="initialization-uncertain" and held["payments"][0]["can_resume"] is False
    assert held["access_until"] is None
    f["control"].write_text('{"state":"pending","loseInitialize":false}')
    for request_id in (key,str(uuid4())):
        result=checkout(f,request_id,channel="card")
        assert result.status_code==200
        assert result.json()["reference"]==ref and result.json()["authorization_url"] is None
    assert f["audit"].read_text().splitlines()==["initialize"]


def test_central_mode_rejects_direct_reference_and_webhook(central_stage):
    f=central_stage
    assert verify(f,"zral-"+uuid4().hex).status_code==422
    assert f["client"].post("/api/v1/billing/paystack/webhook",json={"event":"charge.success","data":{}}).status_code==503
    assert not f["central_calls"] and f["calls"]==[]


@pytest.mark.parametrize(("field","value"),[("product","erp"),("amountMinor",1),("currency","USD"),("productionEntitlement",True),
    ("mode","live"),("intervalDays",31),("autoRenew",True),("testPass",{"active":True,"expiresAt":None}),
    ("pending",{"reference":"hzb-test-"+str(uuid4()),"amountMinor":50000,"currency":"KES","channel":"card","checkoutUrl":"https://evil.example/","status":"awaiting-verification"})])
def test_malformed_upstream_rejected(central_stage,monkeypatch,field,value):
    f=central_stage
    # Construct a correctly signed call to a response with a deliberate contract drift.
    real=central._transport
    def changed(*args):
        code,body=real(*args);return code,{**body,field:value}
    monkeypatch.setattr(central,"_transport",changed)
    assert status(f).status_code==503


def test_transport_is_bounded_no_redirect_and_never_relays_upstream_error(monkeypatch):
    from urllib.error import HTTPError
    from fastapi import HTTPException
    import io

    requests = []

    class Response:
        status = 200
        def __init__(self, body):
            self.body = body
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self, limit):
            assert limit == central.MAX_RESPONSE + 1
            return self.body

    class Opener:
        def __init__(self, result):
            self.result = result
        def open(self, request, timeout):
            requests.append(request)
            assert timeout == 10
            assert request.full_url == "https://billing.example.test/v1/products/zral-ai/status"
            assert request.get_method() == "POST"
            assert request.get_header("Authorization") == "Bearer synthetic-assertion"
            assert request.data == b"{}"
            if isinstance(self.result, Exception):
                raise self.result
            return self.result

    def use(result):
        def builder(handler):
            from app.services.paystack_billing import NoRedirect
            assert handler is NoRedirect
            assert handler().redirect_request(None, None, None, None, None, None) is None
            return Opener(result)
        monkeypatch.setattr(central, "build_opener", builder)

    url = "https://billing.example.test/v1/products/zral-ai/status"
    use(Response(b'{"mode":"test"}'))
    assert central._transport(url, "synthetic-assertion", {}) == (200, {"mode":"test"})
    use(Response(b"a"*(central.MAX_RESPONSE+1)))
    with pytest.raises(HTTPException) as exc:
        central._transport(url, "synthetic-assertion", {})
    assert exc.value.status_code == 503
    use(HTTPError(url, 302, "redirect", {"Location":"https://unexpected.example/steal"}, io.BytesIO(b"secret-shaped response")))
    assert central._transport(url, "synthetic-assertion", {}) == (302, {})
    assert len(requests) == 3


def resume(f, reference, flow="popup", headers=None, base=None, **extra):
    return f["client"].post((base or f["base"])+"/resume", headers=headers or f["owner"],
        json={"reference":reference,"flow":flow,**extra})


def test_popup_same_intent_capability_owner_only_and_single_flow(central_stage):
    f=central_stage
    prepared=checkout(f).json()
    ref=prepared["reference"]
    assert prepared["authorization_url"] is None and "access_code" not in prepared
    st=status(f)
    assert "no-store" in st.headers["Cache-Control"]
    assert "fixturePopup" not in st.text
    popup=resume(f,ref)
    assert popup.status_code==200 and "no-store" in popup.headers["Cache-Control"]
    assert popup.json()=={"mode":"test","backend":"central","production_entitlement":False,"reference":ref,"access_code":"fixturePopup"+ref.replace("-","")}
    redirect=resume(f,ref,"redirect")
    assert redirect.status_code==200 and redirect.json()["authorization_url"]=="https://checkout.paystack.com/fixture-"+ref
    assert "access_code" not in redirect.json()
    assert resume(f,ref,amount=1).status_code==422
    assert resume(f,ref,access_code="forged_code").status_code==422
    assert resume(f,ref,headers=f["viewer"]).status_code==403
    assert resume(f,ref,headers=f["outsider"]).status_code==404
    assert resume(f,ref,headers=f["outsider"],base=f["other_base"]).status_code==409
    assert resume(f,"hzb-test-"+str(uuid4())).status_code==409
    # A second durable owner in the SAME workspace may verify, but cannot
    # receive the original actor's Popup code or hosted URL.
    with f["session"]() as db:
        viewer = db.scalar(select(User).where(User.email=="viewer@example.org"))
        membership=db.scalar(select(WorkspaceMember).where(WorkspaceMember.user_id==viewer.id))
        membership.role=WorkspaceRole.OWNER;db.commit()
    other=status(f,headers=f["viewer"]).json()
    assert other["payments"][0]["reference"]==ref
    assert other["pending_owner_may_resume"] is False and other["pending_popup_available"] is False
    assert other["pending_redirect_available"] is False
    assert resume(f,ref,headers=f["viewer"]).status_code==403
    assert resume(f,ref,"redirect",headers=f["viewer"]).status_code==403
    assert f["audit"].read_text().splitlines()==["initialize"]
    assert verify(f,ref,headers=f["viewer"]).json()["status"]=="pending"
    f["control"].write_text('{"state":"success"}')
    assert verify(f,ref).json()["status"]=="success"
    assert resume(f,ref).status_code==409
    assert resume(f,ref,"redirect").status_code==409


@pytest.mark.parametrize("flag",["noCode","invalidCode"])
def test_redirect_only_when_provider_code_missing_or_unsafe(central_stage,flag):
    f=central_stage
    f["control"].write_text(json.dumps({"state":"pending",flag:True}))
    ref=checkout(f).json()["reference"]
    st=status(f).json()
    assert st["pending_popup_available"] is False and st["pending_redirect_available"] is True
    assert resume(f,ref).status_code==503
    assert resume(f,ref,"redirect").json()["reference"]==ref
    assert f["audit"].read_text().splitlines()==["initialize"]


def test_explicit_local_popup_flag_and_uncertain_hold(central_stage,monkeypatch):
    f=central_stage
    monkeypatch.setattr(settings,"central_popup_test_enabled",False)
    f["control"].write_text('{"state":"pending","loseInitialize":true}')
    assert checkout(f).status_code==503
    held=status(f).json()
    ref=held["payments"][0]["reference"]
    assert held["pending_popup_available"] is False and held["pending_redirect_available"] is False
    assert resume(f,ref).status_code==409
    assert resume(f,ref,"redirect").status_code==409
    assert f["audit"].read_text().splitlines()==["initialize"]


def test_popup_is_disabled_by_local_flag_even_for_valid_central_code(central_stage,monkeypatch):
    f=central_stage
    ref=checkout(f).json()["reference"]
    monkeypatch.setattr(settings,"central_popup_test_enabled",False)
    assert status(f).json()["pending_popup_available"] is False
    assert resume(f,ref).status_code==503
    assert resume(f,ref,"redirect").json()["reference"]==ref


@pytest.mark.parametrize("overrides",[
    {"ownerMayResume":False}, {"popupAvailable":False}, {"accessCode":"sk_test_bad_secret"},
    {"accessCode":"pk_test_bad_secret"}, {"accessCode":"whsec_bad_secret"},
    {"checkoutUrl":None},
])
def test_inconsistent_or_secret_shaped_upstream_popup_capability_rejected(central_stage,monkeypatch,overrides):
    f=central_stage
    checkout(f)
    real=central._transport
    def changed(*args):
        code,data=real(*args)
        data["pending"]={**data["pending"],**overrides}
        return code,data
    monkeypatch.setattr(central,"_transport",changed)
    assert status(f).status_code==503
