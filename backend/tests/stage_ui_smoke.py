"""Real Chromium UI + migrated local PostgreSQL + private FastAPI integration smoke.

All data and credentials are synthetic. Paystack checkout navigation is intercepted;
the backend's explicit fixture never contacts Paystack or a live AI provider.
"""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.parse import urlsplit, urlencode
from uuid import uuid4

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
DB_URL = os.environ["ZRAL_STAGE_DB_URL"]
parsed = urlsplit(DB_URL)
assert parsed.hostname in ("127.0.0.1", "localhost") and parsed.path in ("/zral_billing_stage", "/zral_billing_ci")
venv = os.environ.get("ZRAL_STAGE_PYTHON", sys.executable)
CENTRAL = os.environ.get("ZRAL_CENTRAL_STAGE_FIXTURE") == "1"
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
base = f"http://127.0.0.1:{port}"


def api(path, method="GET", body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = Request(base + "/api/v1" + path, method=method, headers=headers, data=json.dumps(body).encode() if body is not None else None)
    try:
        with urlopen(req, timeout=10) as response:
            return response.status, json.loads(response.read() or b"null")
    except HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"null")


def start(env, log, *, fixture=True):
    entrypoint = ("tests.central_stage_fixture:create_app" if CENTRAL else "tests.stage_fixture:create_app") if fixture else "app.staging:create_app"
    process = subprocess.Popen([venv, "-m", "uvicorn", entrypoint, "--factory", "--host", "127.0.0.1", "--port", str(port), "--no-proxy-headers"], cwd=BACKEND, env=env, stdout=log, stderr=subprocess.STDOUT)
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError("Private stage failed to start")
        try:
            if api("/health")[0] == 200:
                return process
        except OSError:
            pass
        time.sleep(.1)
    process.terminate()
    process.wait(timeout=10)
    raise RuntimeError("Private stage health did not become ready")


def stop(process):
    if process.poll() is None:
        process.terminate()
        process.wait(timeout=12)


def login(page, email, password):
    page.goto(base + "/login")
    page.get_by_label("Email address").fill(email)
    page.get_by_label("Password").fill(password)
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_text("Welcome back,")).to_be_visible(timeout=10000)


def main():
    with tempfile.TemporaryDirectory(prefix="zral-private-stage-") as directory:
        control = Path(directory) / "control.json"
        audit = Path(directory) / "provider-audit.txt"
        control.write_text('{"state":"pending"}')
        log_path = Path(directory) / "server.log"
        env = {
            **os.environ,
            "APP_ENV": "billing-test", "API_V1_PREFIX": "/api/v1",
            "DATABASE_URL": DB_URL, "SECRET_KEY": "synthetic-private-stage-signing-secret-stable-only-test",
            "PAYSTACK_BILLING_MODE": "test", "PAYSTACK_SECRET_KEY": "sk_test_synthetic_ui_fixture_never_real",
            "PAYSTACK_MONTHLY_AMOUNT_MINOR": "10000", "PAYSTACK_CALLBACK_URL": "https://staging.example.test/billing",
            "OPENAI_API_KEY": "", "GEMINI_API_KEY": "", "CENTRAL_POPUP_TEST_ENABLED": "false",
            "ZRAL_STAGE_UI_FIXTURE": "1", "ZRAL_STAGE_FIXTURE_CONTROL": str(control), "ZRAL_STAGE_FIXTURE_AUDIT": str(audit),
        }
        if CENTRAL:
            env.update({
                "PAYSTACK_BILLING_MODE": "central-test", "PAYSTACK_SECRET_KEY": "",
                "PAYSTACK_MONTHLY_AMOUNT_MINOR": "0", "PAYSTACK_CALLBACK_URL": "",
                "CENTRAL_BILLING_ORIGIN": "https://billing.example.test",
                "CENTRAL_BILLING_ASSERTION_KEY": "Z"*43, "CENTRAL_POPUP_TEST_ENABLED": "true",
                "ZRAL_STAGE_CENTRAL_DATABASE": str(Path(directory)/"central.sqlite"),
            })
        email = "fixture-" + uuid4().hex[:10] + "@example.org"
        password = "Synthetic testing only password 2027"
        log = log_path.open("w+")
        process = start(env, log)
        try:
            with sync_playwright() as p:
                launch = {"headless": True, "args": ["--no-sandbox", "--disable-dev-shm-usage"]}
                if os.environ.get("ZRAL_STAGE_CHROMIUM"):
                    launch["executable_path"] = os.environ["ZRAL_STAGE_CHROMIUM"]
                browser = p.chromium.launch(**launch)
                context = browser.new_context(viewport={"width": 360, "height": 800}, device_scale_factor=1)
                page = context.new_page()
                provider_nav = []
                sdk_requests = []
                block_sdk = [False]
                blocked = []

                def route_all(route):
                    target = urlsplit(route.request.url)
                    if target.hostname == "127.0.0.1" and target.port == port:
                        route.continue_()
                    elif CENTRAL and target.scheme == "https" and target.hostname == "js.paystack.co" and target.path == "/v2/inline.js":
                        sdk_requests.append(target.path)
                        if block_sdk[0]:
                            route.abort("connectionreset")
                        else:
                            # Fixture SDK never contacts Paystack and never stores the capability.
                            # Deliberately claim browser success; app must still verify server-side.
                            route.fulfill(status=200, content_type="application/javascript", body="""
                              window.PaystackPop=class {resumeTransaction(code) {
                                if(arguments.length!==1 || typeof code!=='string' || !code.startsWith('fixturePopup')) throw Error('Invalid fixture call');
                                window.__fixturePopupCount=(window.__fixturePopupCount||0)+1;
                                return Promise.resolve({status:'success',reference:'forged-ui-result'});
                              }};
                            """)
                    elif target.hostname == "checkout.paystack.com" and target.path.startswith(("/fixture-zral-","/fixture-hzb-test-")):
                        provider_nav.append(target.path)
                        route.fulfill(status=200, content_type="text/html", body="<h1>Intercepted synthetic checkout; no provider call</h1>")
                    else:
                        blocked.append(target.hostname)
                        route.abort()

                page.route("**/*", route_all)
                register_doc = page.goto(base + "/register")
                assert "js.paystack.co" not in register_doc.headers["content-security-policy"]
                expect(page.get_by_text("PRIVATE STAGING", exact=False)).to_be_visible()
                page.get_by_label("Full name").fill("Synthetic Owner")
                page.get_by_label("Work email").fill(email)
                page.get_by_label("Password").fill(password)
                page.get_by_role("button", name="Create account").click()
                expect(page.get_by_role("heading", name="Welcome back")).to_be_visible()
                login(page, email, password)
                token = page.evaluate("sessionStorage.getItem('zral_access_token')")
                assert token
                page.goto(base + "/workspaces")
                page.get_by_role("button", name="New workspace").click()
                page.get_by_label("Workspace name").fill("Fixture Nairobi Workspace")
                page.get_by_label("Description").fill("Synthetic workspace, no customer records")
                page.get_by_role("button", name="Create workspace").click()
                expect(page.get_by_text("Fixture Nairobi Workspace", exact=True)).to_be_visible()
                status, spaces = api("/workspaces", token=token)
                workspace_id = next(w["id"] for w in spaces if w["name"] == "Fixture Nairobi Workspace")
                assert status == 200
                page.get_by_role("button", name="Fixture Nairobi Workspace", exact=False).click()
                page.get_by_role("button", name="New project").click()
                page.get_by_label("Project name").fill("Fixture Retail Engineering")
                page.get_by_label("Description").fill("Fictional inventory and point-of-sale requirements")
                page.locator(".create-modal").get_by_role("button", name="Create project").click()
                page.get_by_role("link", name="Fixture Retail Engineering", exact=False).click()
                expect(page.get_by_role("heading", name="Fixture Retail Engineering")).to_be_visible()
                project_id = page.url.rsplit("/", 1)[-1]
                page.get_by_placeholder("Version summary (optional)").fill("Synthetic snapshot")
                page.get_by_role("button", name="Snapshot").click()
                expect(page.get_by_text("Synthetic snapshot", exact=True)).to_be_visible()
                print("PASS private React UI registration/login, workspace, actual project and version creation")

                # Connection outage during page initialization must retain session but not grant access without checking.
                page.route("**/api/v1/auth/me", lambda r: r.abort("connectionreset"))
                page.goto(base + "/workspaces")
                expect(page.get_by_text("Connection interrupted.", exact=False)).to_be_visible(timeout=15000)
                assert page.evaluate("sessionStorage.getItem('zral_access_token')") == token
                page.unroute("**/api/v1/auth/me")
                page.get_by_role("button", name="Retry connection").click()
                expect(page.get_by_text("Fixture Nairobi Workspace", exact=True)).to_be_visible()
                print("PASS low-connectivity sign-in recovery")

                billing_doc = page.goto(base + "/billing?" + urlencode({"workspace_id": workspace_id}))
                if CENTRAL:
                    csp=billing_doc.headers["content-security-policy"]
                    assert "https://js.paystack.co/v2/inline.js" in csp and "api.paystack.co" not in csp
                    assert not sdk_requests
                expect(page.get_by_text("Test price:", exact=False)).to_be_visible()
                expect(page.get_by_text("No verified sandbox payment", exact=False)).to_be_visible()
                assert ("500.00" if CENTRAL else "100.00") in page.get_by_text("Test price:", exact=False).text_content()
                if CENTRAL:
                    expect(page.get_by_label("Test payment channel")).to_have_value("mobile_money")
                # Commit real intent, then simulate response lost before client receives checkout.
                def lose_response(route):
                    response = route.fetch()
                    assert response.status == 200
                    route.abort("connectionreset")
                checkout_glob = "**/api/v1/workspaces/*/billing/checkout"
                page.route(checkout_glob, lose_response)
                preparation = "Prepare test checkout" if CENTRAL else "Open Paystack test checkout"
                page.get_by_role("button", name=preparation).click()
                expect(page.get_by_text("Checkout not confirmed", exact=False)).to_be_visible()
                page.unroute(checkout_glob)
                page.reload()
                expect(page.get_by_text("Unconfirmed", exact=False).first).to_be_visible()
                retry_label = "Open secure Paystack Popup (test)" if CENTRAL else "Retry same test checkout"
                expect(page.get_by_role("button", name=retry_label)).to_be_visible()
                response_status, billing = api(f"/workspaces/{workspace_id}/billing", token=token)
                assert response_status == 200 and len(billing["payments"]) == 1
                ref = billing["payments"][0]["reference"]
                if CENTRAL:
                    assert not sdk_requests, "SDK must not load on preparation or status"
                    page.get_by_role("button", name=retry_label).click()
                    expect(page.get_by_text("No payment is confirmed yet.", exact=False)).to_be_visible()
                    page.wait_for_function("window.__fixturePopupCount===1")
                    assert page.evaluate("window.__fixturePopupCount")==1 and len(sdk_requests)==1 and not provider_nav
                    assert api(f"/workspaces/{workspace_id}/billing", token=token)[1]["access_until"] is None
                    assert audit.read_text().splitlines().count("initialize")==1
                    assert "fixturePopup" not in page.evaluate("JSON.stringify({...sessionStorage})")
                    assert "fixturePopup" not in page.evaluate("JSON.stringify({...localStorage})")
                    assert "fixturePopup" not in page.locator("body").inner_text() and "fixturePopup" not in page.url
                    # Explicit same-reference hosted fallback following fictional Popup closure.
                    page.once("dialog", lambda dialog:dialog.accept())
                    page.get_by_role("button", name="Open hosted checkout fallback (same reference)").click()
                else:
                    page.get_by_role("button", name=retry_label).click()
                expect(page.get_by_text("Intercepted synthetic checkout", exact=False)).to_be_visible()
                assert len(provider_nav) == 1 and audit.read_text().splitlines().count("initialize") == 1
                if CENTRAL:
                    assert provider_nav[0]=="/fixture-"+ref
                    print("PASS explicit provider Popup one-argument resume, browser result untrusted, no capability storage, same-reference hosted fallback")
                # Callback is locally simulated; no navigation to Paystack actually reached the network.
                page.goto(base + "/billing?" + urlencode({"workspace_id": workspace_id, "reference": ref}))
                expect(page.get_by_role("button", name="Verify test payment")).to_be_enabled()
                page.get_by_role("button", name="Verify test payment").click()
                expect(page.get_by_text("Payment is not confirmed", exact=False)).to_be_visible()
                assert api(f"/workspaces/{workspace_id}/billing", token=token)[1]["access_until"] is None
                control.write_text('{"state":"success"}')
                page.get_by_role("button", name="Verify test payment").click()
                expect(page.get_by_text("Sandbox payment verified", exact=False)).to_be_visible()
                expect(page.get_by_text("Verified test payment", exact=False)).to_be_visible()
                now = api(f"/workspaces/{workspace_id}/billing", token=token)[1]["access_until"]
                assert now
                with ThreadPoolExecutor(max_workers=4) as pool:
                    result = list(pool.map(lambda _: api(f"/workspaces/{workspace_id}/billing/verify", "POST", {"reference": ref}, token), range(4)))
                assert all(code == 200 and payload["access_until"] == now for code, payload in result)
                assert audit.read_text().splitlines().count("verify") == 2
                print("PASS KES mobile billing, response-loss idempotency, callback pending and verified states, concurrent replay")
                if CENTRAL:
                    expect(page.get_by_text("Verified test pass active.", exact=False)).to_be_visible()
                    expect(page.get_by_role("button", name="Prepare test checkout")).to_be_disabled()
                    # A second workspace has an unavailable SDK after preparation,
                    # and can explicitly use the same hosted reference.
                    _, sdk_workspace=api("/workspaces","POST",{"name":"Unavailable Popup fixture","workspace_type":"team"},token)
                    sdk_id=sdk_workspace["id"]
                    control.write_text('{"state":"pending"}')
                    block_sdk[0]=True
                    page.goto(base+"/billing?"+urlencode({"workspace_id":sdk_id}))
                    expect(page.get_by_role("button",name="Prepare test checkout")).to_be_enabled()
                    page.get_by_role("button",name="Prepare test checkout").click()
                    expect(page.get_by_role("button",name=retry_label)).to_be_enabled()
                    sdk_ref=api(f"/workspaces/{sdk_id}/billing",token=token)[1]["payments"][0]["reference"]
                    page.get_by_role("button",name=retry_label).click()
                    expect(page.get_by_text("Secure checkout unavailable",exact=False)).to_be_visible()
                    assert len(provider_nav)==1
                    page.once("dialog",lambda dialog:dialog.accept())
                    page.get_by_role("button",name="Open hosted checkout fallback (same reference)").click()
                    expect(page.get_by_text("Intercepted synthetic checkout",exact=False)).to_be_visible()
                    assert provider_nav[-1]=="/fixture-"+sdk_ref
                    assert audit.read_text().splitlines().count("initialize")==2
                    block_sdk[0]=False
                    print("PASS unavailable SDK fails safely and explicit same-reference redirect recovers without another initialize")
                    # A distinct fictional workspace experiences an uncertain provider response.
                    _, uncertain_workspace = api("/workspaces", "POST", {"name":"Uncertain central fixture","workspace_type":"team"}, token)
                    uncertain_id = uncertain_workspace["id"]
                    control.write_text('{"state":"pending","loseInitialize":true}')
                    page.goto(base + "/billing?" + urlencode({"workspace_id":uncertain_id}))
                    expect(page.get_by_label("Test payment channel")).to_be_enabled()
                    page.get_by_label("Test payment channel").select_option("card")
                    page.get_by_role("button", name="Prepare test checkout").click()
                    expect(page.get_by_text("Checkout not confirmed", exact=False)).to_be_visible()
                    page.get_by_role("button", name="Refresh status").click()
                    expect(page.get_by_text("Checkout response uncertain.", exact=False)).to_be_visible()
                    expect(page.get_by_role("button", name="Retry same test preparation")).to_be_disabled()
                    assert page.get_by_role("button", name=retry_label).count()==0
                    expect(page.get_by_label("Checkout reference")).to_have_value(__import__("re").compile(r"^hzb-test-"))
                    assert api(f"/workspaces/{uncertain_id}/billing", token=token)[1]["access_until"] is None
                    assert audit.read_text().splitlines().count("initialize")==3
                    control.write_text('{"state":"success","loseInitialize":false}')
                    print("PASS central manual renewal active guard, card selection and irreconcilable checkout recovery")

                # Authenticated second tenant cannot retrieve project/payment reference.
                other_email = "other-" + uuid4().hex[:10] + "@example.org"
                assert api("/auth/register", "POST", {"full_name":"Other Synthetic Owner","email":other_email,"password":password})[0] == 201
                other = api("/auth/login", "POST", {"email":other_email,"password":password})[1]["access_token"]
                assert api(f"/workspaces/{workspace_id}/billing", token=other)[0] == 404
                assert api(f"/projects/{project_id}", token=other)[0] == 404
                other_ws = api("/workspaces", token=other)[1][0]["id"]
                assert api(f"/workspaces/{other_ws}/billing/verify", "POST", {"reference":ref}, other)[0] == 404
                print("PASS cross-workspace and project isolation")

                stop(process)
                process = start(env, log)
                page.goto(base + "/projects/" + project_id)
                expect(page.get_by_role("heading", name="Fixture Retail Engineering")).to_be_visible()
                expect(page.get_by_text("Synthetic snapshot", exact=True)).to_be_visible()
                assert api("/auth/me", token=token)[0] == 200
                assert api(f"/workspaces/{workspace_id}/billing", token=token)[1]["access_until"] == now
                assert not blocked, f"Unexpected external resource attempts: {blocked!r}"
                print("PASS restart persistence (session, workspace, project, snapshot, billing ledger), zero external requests")
                stop(process)
                disabled_env = {**env, "PAYSTACK_BILLING_MODE": "disabled", "PAYSTACK_SECRET_KEY": "", "ZRAL_STAGE_UI_FIXTURE": "", "CENTRAL_BILLING_ORIGIN": "", "CENTRAL_BILLING_ASSERTION_KEY": "", "CENTRAL_POPUP_TEST_ENABLED":"false"}
                process = start(disabled_env, log, fixture=False)
                page.goto(base + "/billing?" + urlencode({"workspace_id":workspace_id}))
                expect(page.get_by_text("Sandbox billing is disabled", exact=False)).to_be_visible()
                assert page.get_by_role("button", name="Open Paystack test checkout").count() == 0
                assert api(f"/workspaces/{workspace_id}/billing", token=token)[0] == 503
                print("PASS normal staging entrypoint without key, no checkout control or provider access")
                context.close()
                browser.close()
        except Exception:
            log.flush()
            print(log_path.read_text()[-4000:], file=sys.stderr)
            raise
        finally:
            stop(process)
            log.close()


if __name__ == "__main__":
    main()
