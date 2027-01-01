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
