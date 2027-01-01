import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { api, ApiError, type BillingStatus, type Workspace } from '../services/api';
import { useAuth } from '../contexts/AuthContext';
import { durableStage } from '../stageConfig';
import { openProviderPopup, trustedCheckoutUrl, validAccessCode } from '../services/paystackPopup';

const money = (minor: number) => new Intl.NumberFormat('en-KE', { style: 'currency', currency: 'KES' }).format(minor / 100);
const date = (value: string) => new Date(value).toLocaleString('en-KE', { timeZone: 'Africa/Nairobi' });
const directReference = /^zral-[a-f0-9]{32}$/;
const centralReference = /^hzb-test-[a-f0-9-]{36}$/;
const idPattern = /^[a-f0-9-]{36}$/i;

function validStatus(response: BillingStatus): boolean {
  return response.enabled === true && response.mode === 'test' && response.currency === 'KES' &&
    Number.isSafeInteger(response.amount_minor) && response.amount_minor > 0 && response.period_days === 30 &&
    Array.isArray(response.payments) && (response.backend === undefined || (response.backend === 'central' && response.amount_minor === 50000 && response.production_entitlement === false && typeof response.test_pass_active === 'boolean' &&
      typeof response.pending_owner_may_resume === 'boolean' && typeof response.pending_popup_available === 'boolean' && typeof response.pending_redirect_available === 'boolean'));
}

export default function Billing() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [query] = useSearchParams();
  const [workspaceId, setWorkspaceId] = useState(query.get('workspace_id') ?? '');
  const [reference, setReference] = useState(query.get('reference') ?? query.get('trxref') ?? '');
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [status, setStatus] = useState<BillingStatus | null>(null);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [requestId, setRequestId] = useState('');
  const [channel, setChannel] = useState<'card' | 'mobile_money'>('mobile_money');
  const [loading, setLoading] = useState(false);
  const [loadedWorkspace, setLoadedWorkspace] = useState('');
  const [refresh, setRefresh] = useState(0);
  const key = `zral-billing-intent:${user?.id ?? ''}:${workspaceId}`;
  const centralMode = status?.backend === 'central';
  const storageKey = key + (centralMode ? ':central' : ':direct');
  const refPattern = centralMode ? centralReference : directReference;

  const loadWorkspaces = useCallback(() => {
    api.workspaces().then(setWorkspaces).catch(() => setMessage('Unable to load your workspaces. Reconnect and use Refresh status.'));
  }, []);
  useEffect(loadWorkspaces, [loadWorkspaces, refresh]);

  useEffect(() => {
    setStatus(null); setLoadedWorkspace(''); setMessage('');
    setRequestId(''); setChannel('mobile_money');
    if (!workspaceId) return;
    let active = true;
    setLoading(true);
    api.billing(workspaceId).then((result) => {
      if (active && validStatus(result)) {
        setStatus(result); setLoadedWorkspace(workspaceId);
        // Staging modes use separate intent namespaces; switching test backend
        // never reuses the other backend's saved request or channel.
        const selectedKey = key + (result.backend === 'central' ? ':central' : ':direct');
        const saved = sessionStorage.getItem(selectedKey) ?? '';
        setRequestId(idPattern.test(saved) ? saved : '');
        const savedChannel = sessionStorage.getItem(selectedKey + ':channel');
        setChannel(savedChannel === 'card' ? 'card' : 'mobile_money');
        // Recovery also works after a closed tab: the owner ledger holds intents.
        const recent = result.payments.find(p => p.state === 'unconfirmed' && (result.backend === 'central' || p.request_id));
        if (result.backend === 'central') {
          if (result.pending_channel) setChannel(result.pending_channel);
          if (result.test_pass_active) {
            // An existing confirmed pass blocks renewal; use a fresh key only
            // after expiry. The central ledger remains authoritative.
            sessionStorage.removeItem(selectedKey); sessionStorage.removeItem(selectedKey + ':channel'); setRequestId('');
          }
        }
        if (recent?.request_id && !saved) {
          setRequestId(recent.request_id);
          sessionStorage.setItem(selectedKey, recent.request_id);
        } else if (saved && !result.payments.some(p => p.request_id === saved)) {
          // Keep a saved request ID after an ambiguous network failure; retry
          // with it, never silently create a duplicate checkout.
        }
        if (recent) setReference(current => current || recent.reference);
      } else if (active) setMessage('Sandbox billing is unavailable.');
    }).catch((error) => { if (active) setMessage(error instanceof ApiError ? error.message : 'Connection interrupted. Refresh to recover your existing checkout.'); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [workspaceId, key, refresh]);

  const enabled = status !== null && loadedWorkspace === workspaceId && !busy && !loading;
  const canCheckout = enabled && (!centralMode || (!status?.test_pass_active && !status?.pending_status));
  const pendingReference = centralMode ? status?.payments.find(p => p.state === 'unconfirmed')?.reference : undefined;
  const canResume = enabled && centralMode && !status?.test_pass_active && status?.pending_status === 'awaiting-verification' &&
    status.pending_owner_may_resume === true && !!pendingReference && centralReference.test(pendingReference);
  const canPopup = !!canResume && status?.pending_popup_available === true;
  const canRedirect = !!canResume && status?.pending_redirect_available === true;
  async function checkout() {
    if (!canCheckout) return;
    setBusy(true); setMessage('');
    try {
      const id = requestId || crypto.randomUUID();
      // Save before fetching; a lost response must reuse this exact request.
      sessionStorage.setItem(storageKey, id); setRequestId(id);
      if (centralMode) sessionStorage.setItem(storageKey + ':channel', channel);
      const result = await api.billingCheckout(workspaceId, id, centralMode ? channel : undefined);
      if (centralMode) {
        if (result.mode !== 'test' || result.backend !== 'central' || result.production_entitlement !== false) throw new Error('Invalid central sandbox response');
        // Preparation is never a payment result or a navigation. Retrieve only
        // the explicit same-intent capability on a subsequent user click.
        if (result.authorization_url !== null) throw new Error('Unexpected checkout capability');
        if (result.reference && centralReference.test(result.reference)) setReference(result.reference);
        setRefresh(n => n + 1);
        return;
      }
      if (!result.authorization_url || !result.reference) throw new Error('No hosted checkout URL');
      const url = new URL(result.authorization_url);
      if (result.mode !== 'test' || !refPattern.test(result.reference) ||
          url.protocol !== 'https:' || url.host !== 'checkout.paystack.com' ||
          url.username || url.password || !url.pathname.slice(1) || url.hash) throw new Error('Invalid sandbox checkout link');
      setReference(result.reference);
      window.location.assign(url.href);
    } catch {
      setMessage('Checkout not confirmed. Reconnect and use Refresh status or Retry same checkout. No payment has been recorded by this screen.');
    } finally { setBusy(false); }
  }
  async function resume(flow: 'popup' | 'redirect') {
    const target = pendingReference;
    if (!target || !(flow === 'popup' ? canPopup : canRedirect)) return;
    if (flow === 'redirect' && !window.confirm('Close any existing Paystack Popup first. Open the same test reference in Paystack hosted checkout? Do not pay twice.')) return;
    setBusy(true); setMessage('');
    try {
      const capability = await api.billingResume(workspaceId, target, flow);
      if (capability.mode !== 'test' || capability.backend !== 'central' || capability.production_entitlement !== false || capability.reference !== target) throw new Error('Mismatched test checkout capability');
      setReference(target);
      if (flow === 'popup') {
        if (!validAccessCode(capability.access_code) || capability.authorization_url !== undefined) throw new Error('Invalid test Popup capability');
        // No access code is put into React state, DOM, URL, browser storage or logs.
        setMessage('Paystack Popup requested. Complete or close it, then Verify test payment. No payment is confirmed yet.');
        await openProviderPopup(capability.access_code, undefined, () => setMessage('Popup unavailable. Verify the existing reference or explicitly open hosted fallback.'));
      } else {
        const url = trustedCheckoutUrl(capability.authorization_url);
        if (!url || capability.access_code !== undefined) throw new Error('Invalid hosted test checkout capability');
        window.location.assign(url);
      }
    } catch {
      setMessage('Secure checkout unavailable or no longer pending. Refresh status and verify the existing reference. Do not make another payment.');
    } finally { setBusy(false); }
  }
  async function verify(target = reference) {
    if (!enabled || !refPattern.test(target)) return;
    setBusy(true); setMessage('');
    try {
      const result = await api.billingVerify(workspaceId, target);
      if (result.mode !== 'test' || !['success', 'pending'].includes(result.status) || (centralMode && (result.backend !== 'central' || result.production_entitlement !== false))) throw new Error('Invalid sandbox verification');
      if (result.status === 'success') {
        const fresh = await api.billing(workspaceId);
        if (!validStatus(fresh)) throw new Error('Billing unavailable');
        setStatus(fresh);
        const stillOpen = fresh.payments.find(p => p.request_id === requestId);
        if (!stillOpen) { sessionStorage.removeItem(storageKey); sessionStorage.removeItem(storageKey + ':channel'); setRequestId(''); }
        setMessage('Sandbox payment verified. No real funds or production features were activated.');
      } else {
        setMessage('Payment is not confirmed. No access has been granted for this reference. Recheck after reconnecting.');
      }
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : 'Verification interrupted. Refresh or verify again; do not make another payment.');
    } finally { setBusy(false); }
  }
  function selectPayment(payment: BillingStatus['payments'][number]) {
    setReference(payment.reference);
    if (centralMode && payment.channel) setChannel(payment.channel);
    if (payment.request_id && idPattern.test(payment.request_id)) {
      setRequestId(payment.request_id); sessionStorage.setItem(storageKey, payment.request_id);
    }
    setMessage('');
  }
  function resetIntent() {
    // The operator must explicitly choose a new test intent after reconciling the previous one.
    if (!window.confirm('Start a different TEST checkout only if you have reconciled the previous reference. Do not pay twice. Continue?')) return;
    setReference(''); setRequestId(''); sessionStorage.removeItem(storageKey); sessionStorage.removeItem(storageKey + ':channel'); setMessage('Ready for a new test checkout.');
  }
  return <div className="workspace-page"><main className="workspace-main billing-main">
    <button className="secondary-button" type="button" onClick={() => durableStage ? window.location.assign('/workspaces') : navigate('/workspaces')}>← Workspaces</button>
    <h1>Workspace billing — test mode</h1>
    <p>Sandbox only. No real charges, automatic renewals, or production access changes.</p>
    <form className="auth-form" onSubmit={(e) => e.preventDefault()}>
      <label className="auth-field"><span>Workspace (owners only)</span><select value={workspaceId} disabled={busy} onChange={(e) => { setReference(''); setLoading(false); setWorkspaceId(e.target.value); }}>
        <option value="">Select a workspace</option>
        {workspaces.map((workspace) => <option key={workspace.id} value={workspace.id}>{workspace.name}</option>)}
      </select></label>
      <button className="secondary-button" type="button" disabled={busy || loading} onClick={() => setRefresh(n => n + 1)}>Refresh status</button>
      {loading && <p>Checking sandbox availability…</p>}
      {status && loadedWorkspace === workspaceId && <>
        <p>Test price: {money(status.amount_minor)} for 30 days, one-time prepaid renewal.</p>
        <p>Pay only inside the official Paystack Popup or hosted fallback. M-Pesa and card access depend on the merchant's test account. No automatic debit. Enter any OTP, PIN, card or bank 3DS details only in the provider/bank interface; Hauzral will never collect them.</p>
        <p>Recorded test access until (EAT): {status.access_until ? date(status.access_until) : 'No verified sandbox payment'}</p>
        {centralMode && <><p>Central sandbox: KES 500 per workspace per 30 days. No live AI quota or unlimited generation included.</p>
          <label className="auth-field"><span>Test payment channel</span><select value={channel} disabled={!canCheckout || !!requestId || !!status.pending_channel} onChange={e => setChannel(e.target.value === 'card' ? 'card' : 'mobile_money')}><option value="mobile_money">M-Pesa / mobile money (test)</option><option value="card">Card (test)</option></select></label>
          {status.test_pass_active && <p>Verified test pass active. Manual renewal opens after expiry; no automatic debit.</p>}
          {status.pending_status === 'initialization-uncertain' && <p role="alert">Checkout response uncertain. Verify the existing reference or ask the staging operator to reconcile. Do not start another payment.</p>}
          {status.pending_status === 'awaiting-verification' && !status.pending_owner_may_resume && <p>Only the owner who created this checkout can resume it. Other workspace owners may verify the existing reference.</p>}
          {status.pending_status === 'awaiting-verification' && status.pending_owner_may_resume && <div>
            <p>Reference prepared. Open Paystack, then manually verify this reference after it closes. Opening or closing the Popup does not confirm payment.</p>
            <button type="button" className="primary-button" disabled={!canPopup} onClick={() => void resume('popup')}>Open secure Paystack Popup (test)</button>
            <button type="button" className="secondary-button" disabled={!canRedirect} onClick={() => void resume('redirect')}>Open hosted checkout fallback (same reference)</button>
          </div>}
        </>}
        <button type="button" className="primary-button" disabled={!canCheckout} onClick={() => void checkout()}>{centralMode ? requestId ? 'Retry same test preparation' : 'Prepare test checkout' : requestId ? 'Retry same test checkout' : 'Open Paystack test checkout'}</button>
        {requestId && !centralMode && <button type="button" className="secondary-button" disabled={!enabled} onClick={resetIntent}>Start a different test checkout</button>}
      </>}
      <label className="auth-field"><span>Checkout reference</span><input value={reference} disabled={!enabled} onChange={(e) => setReference(e.target.value)} placeholder={centralMode ? "hzb-test-…" : "zral-…"} maxLength={centralMode ? 45 : 37} /></label>
      <button type="button" className="secondary-button" disabled={!enabled || !refPattern.test(reference)} onClick={() => void verify()}>Verify test payment</button>
      <p role="status" aria-live="polite">{message}</p>
    </form>
    {status?.payments.length ? <section className="billing-history"><h2>Recent test payment records</h2>
      {status.payments.map(payment => <article className="billing-record" key={payment.reference}>
        <strong>{money(payment.amount_minor)} · {payment.state === 'verified' ? 'Verified test payment' : 'Unconfirmed'}</strong>
        <p>{payment.created_at ? date(payment.created_at) : 'Pending confirmation · time not supplied by central ledger'}</p><code>{payment.reference}</code>
        {payment.state === 'unconfirmed' && <button type="button" className="secondary-button" disabled={!enabled} onClick={() => selectPayment(payment)}>{payment.can_resume ? 'Resume or verify this reference' : 'Select reference to verify'}</button>}
      </article>)}
    </section> : null}
  </main></div>;
}
