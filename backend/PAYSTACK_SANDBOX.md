# Zral AI — isolated Paystack sandbox billing candidate

The published Azure preview is sample-only. The current root Node/Express container has in-memory identity and workspace storage, and its billing routes deliberately return 503 regardless of configuration. No real payments, subscriptions, customer transactions, or production unlocks are enabled. The separate FastAPI PostgreSQL backend is the durable staging candidate. Do not point the current public deployment at this backend or share a production database.

## Test staging prerequisites (not completed by this patch)

1. Use an isolated PostgreSQL database and the FastAPI backend, with fake workspaces/accounts only. Run the existing migration chain through 0009 on the staging database; do not migrate production. Configure a staging frontend with `VITE_API_BASE_URL` targeting that same FastAPI API, not the ephemeral Node API. Serve frontend and API via HTTPS; route /billing to the SPA.
2. In Paystack dashboard test mode, use only a test secret key. Set values in the backend's secret environment, never in Git, frontend, screenshots or public chat. Configure:

   - `APP_ENV=billing-test`
   - `PAYSTACK_BILLING_MODE=test`
   - `PAYSTACK_SECRET_KEY`: test key beginning sk_test_
   - `PAYSTACK_MONTHLY_AMOUNT_MINOR`: owner-approved test price in Kenyan cents (e.g. an explicitly chosen simulated KSh 100 becomes 10000); no price is imposed by source.
   - `PAYSTACK_CALLBACK_URL`: exact staging HTTPS frontend URL ending /billing, without query/fragment.
   - `DATABASE_URL`: dedicated PostgreSQL staging database.
   - `SECRET_KEY`: strong, unique staging auth secret (32+ characters).

3. In test mode only, configure a reachable HTTPS webhook endpoint `<staging API base>/billing/paystack/webhook`. This supports the documented legacy `x-paystack-signature` HMAC-SHA512 raw-body method. If the account uses a separately configured signing secret / newer scheme, integrate and test that separately first; unknown signatures fail closed. Since an account's dashboard webhook may serve other Hauzral apps, use **one** shared router in staging with validated product-prefixed references or independent test webhook endpoints where supported; do not replace any existing callback/webhook without coordinating it.
4. Sign in as the owner of a fictional workspace and choose Billing. Select the workspace; the server controls the quoted amount. The flow sends only the staged owner's test email to Paystack for a hosted sandbox checkout. Test with Paystack-provided sandbox payment details, never a real card or phone. On callback, the user can verify; callbacks alone never grant access. Webhook and manual verify both re-fetch provider verification and match test domain, reference, currency, amount, and payer email to the persisted intent.
5. Confirm the same verified reference is credited once and another workspace cannot inspect it. Renewal is one-time prepaid 30-day access, not card recurring billing or automatic M-Pesa collection. The recorded timestamp is a test ledger only; no existing engineering features are paywalled by this patch. Real subscription entitlement enforcement, refunds/disputes, authenticated dashboard/hosted release mapping, business verification, operational reconciliation, and customer billing policy are prerequisites to any separately authorized production rollout.

A provider timeout leaves a persisted intent; **do not blindly resend**. Reconcile the existing reference through verification in staging. Payment ledger deliberately prevents workspace deletion while payment records exist. Existing workspace deletion handler treats restrictive FK conflicts as 409. Test mode supports no live key and no production app environment.

Official references:
- https://paystack.com/docs/payments/accept-payments/
- https://paystack.com/docs/payments/verify-payments/
- https://paystack.com/docs/payments/webhooks/
- https://paystack.com/docs/v2/ke/payments/online/quickstart
- https://support.paystack.com/en/articles/2128322 (M-PESA cannot be auto-renewed)

No real provider calls or customer data are used by the tests.


## Durable private local staging (no hosted resources)

Use a dedicated **local** PostgreSQL database named `zral_billing_stage` with a local password protected role. Never use a customer or production database. The existing Node preview is unchanged. The staging entrypoint rejects non-loopback requests, non-local database configuration, unknown/missing migration, live payment keys, configured AI providers, and ordinary (non-staging) frontend builds. It is not a public deploy target.

From repository root:

```sh
npm install --no-audit --no-fund
VITE_DURABLE_STAGE=true VITE_API_BASE_URL=/api/v1 npm run build
cd backend
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
# Set your isolated local DATABASE_URL and strong unique SECRET_KEY securely.
export APP_ENV=billing-test
export API_V1_PREFIX=/api/v1
export PAYSTACK_BILLING_MODE=disabled
export PAYSTACK_SECRET_KEY=
export OPENAI_API_KEY=
export GEMINI_API_KEY=
alembic upgrade head
uvicorn app.staging:create_app --factory --host 127.0.0.1 --port 8765 --no-proxy-headers
```

Open `http://127.0.0.1:8765` on that same computer. Register fictional accounts only, create a workspace and project, save version snapshots, inspect the existing engineering studio pages, and open Workspaces → Billing. With no test key, the billing page must remain disabled. No test secret or real amount is configured by this patch. Hosted checkout, shared webhook routing, actual merchant test channel capabilities and the deployment/authentication of a private HTTPS sandbox remain separate prerequisites.

For reproducible synthetic checkout verification on a *disposable* local PostgreSQL database, migrate `zral_billing_stage` or the CI-only `zral_billing_ci`, build the stage frontend as above, install Playwright, and use `ZRAL_STAGE_DB_URL` (only that local synthetic database) when invoking `python -u tests/stage_ui_smoke.py`. Install an official Playwright headless shell or set `ZRAL_STAGE_CHROMIUM` to an installed Chromium executable. The runner spawns and stops a private UI server and uses an explicitly isolated fixture provider; it never makes a Paystack or AI provider request. The fixture is not an application deployment target.

The actual React UI and FastAPI app cover account/workspace/project/version persistence. Stage-only capability flags hide the Node demo-only services, export and five engineering studios not yet backed by this durable API. Live AI generation and production billing/entitlement enforcement are disabled. Requirements, architecture, UML and UI/UX pages retain their existing durable records and viewing routes; complete feature-parity validation is still required before a public release.

Mobile billing uses KES and East Africa Time. Owner-only recent payment history contains test references but no card data, payer email or checkout URLs. If the network response disappears, the original request ID is retained in the owner's session, and the same checkout can be retried or selected from the owner ledger. A pending result never grants access; only server verification can confirm an exact test-domain payment. The UI makes no automatic renewals and requires explicit acknowledgement before creating a different checkout while an earlier test intent remains unresolved.


## Alternative central billing mode — approved private KES 500 workspace catalog

The shared Hauzral central billing candidate owns **all** central intents, verification, receipt and test-pass state. Zral's direct sandbox ledger remains an independent local exercise; never mix either ledger, keys, callbacks or webhooks. The public Node/Azure demo remains fail-closed. In the same private FastAPI/PostgreSQL stage described above, configure central mode only after a verified central test endpoint exists:

- `PAYSTACK_BILLING_MODE=central-test`
- Clear `PAYSTACK_SECRET_KEY`, `PAYSTACK_CALLBACK_URL` and set `PAYSTACK_MONTHLY_AMOUNT_MINOR=0` (central's fixed product catalog is authoritative).
- `CENTRAL_BILLING_ORIGIN`: exact approved central HTTPS origin, no path, query, user info or nonstandard port. The candidate default has no deployed endpoint.
- `CENTRAL_BILLING_ASSERTION_KEY`: unique Zral-only random server secret, encoded base64url 43–128 characters (minimum 32 random bytes). Assign the identical value to the central deployment's Zral assertion slot through approved secret controls, not in the browser, repo, URL, command history or chat.

The FastAPI adapter resolves the existing bearer-authenticated **owner** and durable workspace membership, requires a reserved fictional example.com/org/net payer email, and derives stable `test-<workspace UUID>` tenant and `test-<user UUID>` actor claims. Each short-lived 90-second HS256 assertion targets only product `zral-ai`, audience `hauzral-central-billing-test` and scope `billing:admin`. The browser may choose only an opaque idempotency UUID and one card/mobile_money test channel; price, identity, product and currency cannot be submitted. The response must match KES 50,000 minor units (KSh 500), 30 days, manual renewal, approved-private-test-only and explicit `productionEntitlement:false`. No local or production credits are written by the central adapter, and the direct webhook endpoint rejects central-mode calls.

The central mobile UI keeps the request ID and channel in a **separate** central-mode retry namespace. If a response is lost, refresh the workspace status and resume the same central reference. When central reports initialization-uncertain with no hosted link, the checkout button is disabled; verify or ask staging support to reconcile. Once a test pass is active it blocks another checkout until expiry. KES and EAT are displayed; no automatic M-Pesa debit, no real charge, no live AI allowance or unlimited generation. Existing workspace/product operations are not paywalled by synthetic status.

CI runs the Zral real auth/owner/DB routes against a deterministic central wire-contract fixture. To independently exercise the exact shared central Worker source (rather than this Python fixture), use an authorized local checkout of Hauzral Central Billing and set `ZRAL_CENTRAL_REPO` to that checkout for `pytest -q tests/test_central_billing.py`. With the same isolated PostgreSQL and Chromium prerequisites described above, set `ZRAL_CENTRAL_REPO` and `ZRAL_CENTRAL_STAGE_FIXTURE=1` for `python -u tests/stage_ui_smoke.py`. The optional bridge imports the actual Worker handler, uses its own migration against disposable SQLite, injects synthetic provider responses and blocks actual external calls. It does not stand in for Cloudflare D1 runtime validation or actual Paystack account checkout. Direct and central stage browser tests can be run separately, with no mode/ledger sharing.

External sandbox rollout remains blocked on reviewed and explicitly approved private central HTTPS/D1 deployment, dedicated server assertion keys, securely configured Paystack test secret and single central signed test webhook (never per-app), actual Paystack synthetic channel/checkout/verify test, and independent private hosted stage verification. Production rollout still needs separate live-mode central release and reviewed server-side product entitlements, security, account activation and operational support; no live key, paid resource or public app change is part of this draft.
