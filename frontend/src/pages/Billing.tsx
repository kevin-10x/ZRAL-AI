import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { api, ApiError, type BillingStatus, type Workspace } from '../services/api';

export default function Billing() {
  const navigate = useNavigate();
  const [query] = useSearchParams();
  const [workspaceId, setWorkspaceId] = useState(query.get('workspace_id') ?? '');
  const [reference, setReference] = useState(query.get('reference') ?? '');
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [status, setStatus] = useState<BillingStatus | null>(null);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [requestId, setRequestId] = useState('');
  const [loading, setLoading] = useState(false);
  const [loadedWorkspace, setLoadedWorkspace] = useState('');
  useEffect(() => {
    api.workspaces().then(setWorkspaces).catch(() => setMessage('Unable to load your workspaces.'));
  }, []);
  useEffect(() => {
    setStatus(null); setLoadedWorkspace(''); setRequestId(''); setMessage('');
    if (!workspaceId) return;
    let active = true;
    setLoading(true);
    api.billing(workspaceId).then((result) => {
      if (active && result.enabled === true && result.mode === 'test' && result.currency === 'KES' &&
          Number.isSafeInteger(result.amount_minor) && result.amount_minor > 0 && result.period_days === 30) {
        setStatus(result); setLoadedWorkspace(workspaceId);
      } else if (active) setMessage('Sandbox billing is unavailable.');
    }).catch((error) => { if (active) setMessage(error instanceof ApiError ? error.message : 'Sandbox billing unavailable.'); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [workspaceId]);
  const enabled = status !== null && loadedWorkspace === workspaceId && !busy && !loading;
  async function checkout() {
    if (!enabled) return;
    setBusy(true); setMessage('');
    try {
      const id = requestId || crypto.randomUUID(); setRequestId(id);
      const result = await api.billingCheckout(workspaceId, id);
      const url = new URL(result.authorization_url);
      if (result.mode !== 'test' || !/^zral-[a-f0-9]{32}$/.test(result.reference) ||
          url.protocol !== 'https:' || url.host !== 'checkout.paystack.com' ||
          url.username || url.password || !url.pathname.slice(1) || url.hash) throw new Error('Invalid sandbox checkout link');
      setReference(result.reference);
      window.location.assign(url.href);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : 'Unable to open the test checkout.');
    } finally { setBusy(false); }
  }
  async function verify() {
    if (!enabled || !/^zral-[a-f0-9]{32}$/.test(reference)) return;
    setBusy(true); setMessage('');
    try {
      const result = await api.billingVerify(workspaceId, reference);
      if (result.mode !== 'test' || !['success', 'pending'].includes(result.status)) throw new Error('Invalid sandbox verification');
      if (result.status === 'success') {
        const fresh = await api.billing(workspaceId);
        if (fresh.mode !== 'test' || fresh.enabled !== true) throw new Error('Billing unavailable');
        setStatus(fresh);
        setMessage('Sandbox payment verified. No real funds or production features were activated.');
      } else {
        setMessage('Payment is not confirmed. No access has been granted.');
      }
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : 'Unable to verify the sandbox reference.');
    } finally { setBusy(false); }
  }
  return <div className="workspace-page"><main className="workspace-main">
    <button type="button" onClick={() => navigate('/workspaces')}>← Workspaces</button>
    <h1>Workspace billing — test mode</h1>
    <p>Sandbox only. No real charges, automatic renewals, or production access changes.</p>
    <form className="auth-form" onSubmit={(e) => e.preventDefault()}>
      <label className="auth-field"><span>Workspace (owners only)</span><select value={workspaceId} disabled={busy} onChange={(e) => { setReference(''); setLoading(false); setWorkspaceId(e.target.value); }}>
        <option value="">Select a workspace</option>
        {workspaces.map((workspace) => <option key={workspace.id} value={workspace.id}>{workspace.name}</option>)}
      </select></label>
      {loading && <p>Checking sandbox availability…</p>}
      {status && loadedWorkspace === workspaceId && <>
        <p>Test price: {new Intl.NumberFormat('en-KE', { style: 'currency', currency: 'KES' }).format(status.amount_minor / 100)} for 30 days, one-time prepaid renewal.</p>
        <p>Recorded test access until: {status.access_until ? new Date(status.access_until).toLocaleString() : 'No verified sandbox payment'}</p>
        <button type="button" className="primary-button" disabled={!enabled} onClick={() => void checkout()}>Open Paystack test checkout</button>
      </>}
      <label className="auth-field"><span>Checkout reference</span><input value={reference} disabled={!enabled} onChange={(e) => setReference(e.target.value)} placeholder="zral-…" maxLength={37} /></label>
      <button type="button" disabled={!enabled || !/^zral-[a-f0-9]{32}$/.test(reference)} onClick={() => void verify()}>Verify test payment</button>
      <p role="status">{message}</p>
    </form>
  </main></div>;
}
