import { FormEvent, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Sparkles } from 'lucide-react';
import { durableStage } from '../stageConfig';
import { ApiError } from '../services/api';
import { useAuth } from '../contexts/AuthContext';

export default function Login() {
  const { login } = useAuth(); const navigate = useNavigate(); const location = useLocation();
  const [email, setEmail] = useState(''); const [password, setPassword] = useState(''); const [error, setError] = useState(''); const [submitting, setSubmitting] = useState(false);
  async function submit(event: FormEvent) { event.preventDefault(); setError(''); setSubmitting(true); try { await login(email, password); const from = (location.state as { from?: string } | null)?.from ?? '/'; if (durableStage && (from === '/billing' || from.startsWith('/billing?'))) { window.location.assign(from); } else { navigate(from, { replace: true }); } } catch (caught) { setError(caught instanceof ApiError ? caught.message : 'Unable to sign in right now.'); } finally { setSubmitting(false); } }
  return <AuthLayout title="Welcome back" subtitle="Sign in to continue building with confidence."><form className="auth-form" onSubmit={submit}><Field label="Email address" type="email" value={email} onChange={setEmail} placeholder="you@company.com" required /><Field label="Password" type="password" value={password} onChange={setPassword} placeholder="Enter your password" required /><button className="primary-button" disabled={submitting}>{submitting ? 'Signing in...' : 'Sign in'} <span>→</span></button>{error && <p className="form-error">{error}</p>}<p className="auth-switch">New to Zral AI? <Link to="/register">Create an account</Link></p>{!durableStage && <p className="auth-switch"><Link to="/services">Explore services (01–06) &amp; start an inquiry →</Link></p>}</form></AuthLayout>;
}

export function AuthLayout({ title, subtitle, children }: { title: string; subtitle: string; children: React.ReactNode }) { return <main className="auth-page"><div className="auth-visual"><div className="auth-brand"><span><Sparkles size={16} /></span>Zral<span>.</span>ai</div><div className="auth-visual-copy"><div className="eyebrow"><i /> Engineering intelligence</div><h1>From bold ideas<br />to <em>buildable</em> systems.</h1><p>One collaborative workspace for every decision that makes your software real.</p></div><div className="auth-visual-footer">Hauzral Technologies <span>·</span> Zral AI</div></div><section className="auth-panel"><div className="auth-panel-inner"><div className="auth-mobile-brand"><span><Sparkles size={15} /></span>Zral<span>.</span>ai</div><h2>{title}</h2><p className="auth-subtitle">{subtitle}</p>{children}</div></section></main>; }
function Field({ label, type, value, onChange, placeholder, required }: { label: string; type: string; value: string; onChange: (value: string) => void; placeholder: string; required?: boolean }) { return <label className="auth-field"><span>{label}</span><input type={type} value={value} onChange={(event) => onChange(event.target.value)} placeholder={placeholder} required={required} /></label>; }
