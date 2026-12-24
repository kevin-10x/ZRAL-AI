import { FormEvent, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AuthLayout } from './Login';
import { ApiError } from '../services/api';
import { useAuth } from '../contexts/AuthContext';

export default function Register() {
  const { register } = useAuth(); const navigate = useNavigate(); const [name, setName] = useState(''); const [email, setEmail] = useState(''); const [password, setPassword] = useState(''); const [error, setError] = useState(''); const [submitting, setSubmitting] = useState(false);
  async function submit(event: FormEvent) { event.preventDefault(); setError(''); if (password.length < 8) { setError('Password must be at least 8 characters.'); return; } setSubmitting(true); try { await register(name, email, password); navigate('/login', { replace: true, state: { registered: true } }); } catch (caught) { setError(caught instanceof ApiError ? caught.message : 'Unable to create your account right now.'); } finally { setSubmitting(false); } }
  return <AuthLayout title="Create your workspace" subtitle="Start turning your next idea into an engineering plan."><form className="auth-form" onSubmit={submit}><Field label="Full name" value={name} onChange={setName} placeholder="Alex Morgan" /><Field label="Work email" type="email" value={email} onChange={setEmail} placeholder="you@company.com" /><Field label="Password" type="password" value={password} onChange={setPassword} placeholder="8 characters minimum" /><button className="primary-button" disabled={submitting}>{submitting ? 'Creating workspace...' : 'Create account'} <span>→</span></button>{error && <p className="form-error">{error}</p>}<p className="auth-switch">Already have an account? <Link to="/login">Sign in</Link></p></form></AuthLayout>;
}
function Field({ label, type = 'text', value, onChange, placeholder }: { label: string; type?: string; value: string; onChange: (value: string) => void; placeholder: string }) { return <label className="auth-field"><span>{label}</span><input type={type} value={value} onChange={(event) => onChange(event.target.value)} placeholder={placeholder} required /></label>; }
