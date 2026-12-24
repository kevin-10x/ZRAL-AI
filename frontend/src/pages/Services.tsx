import { FormEvent, useEffect, useState } from 'react';
import { ArrowLeft, ArrowUpRight, CheckCircle2, FolderPlus, Sparkles, Trash2, X } from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import { api, ApiError, type ServiceInquiry, type ServiceItem } from '../services/api';
import { useAuth } from '../contexts/AuthContext';

const fallbackServices: ServiceItem[] = [
  {
    code: '01',
    slug: 'web-development',
    title: 'Web Development',
    description: 'Building fast, modern, responsive, and search-optimized web applications tailored to your business goals.',
    cta: 'Start an inquiry',
    deliverables: ['Responsive UI & Design Systems', 'Core Web Vitals & SEO', 'Full-Stack Web Apps'],
  },
  {
    code: '02',
    slug: 'system-development',
    title: 'System Development',
    description: 'Designing scalable, efficient, and robust backend systems and custom software architectures.',
    cta: 'Start an inquiry',
    deliverables: ['API & Microservice Design', 'Database Architecture', 'Cloud-Native Infrastructure'],
  },
  {
    code: '03',
    slug: 'ai-development',
    title: 'AI Development',
    description: 'Integrating intelligent solutions, machine learning datasets, and LLM architectures into digital products.',
    cta: 'Start an inquiry',
    deliverables: ['LLM Workflows & Agents', 'RAG & Evaluation Pipelines', 'AI Product Integration'],
  },
  {
    code: '04',
    slug: 'data-science',
    title: 'Data Science',
    description: 'Preparing datasets, building machine learning models, and turning complex data into predictive power.',
    cta: 'Start an inquiry',
    deliverables: ['Feature Engineering', 'Predictive Modeling', 'Experiment Tracking'],
  },
  {
    code: '05',
    slug: 'data-analysis',
    title: 'Data Analysis',
    description: 'Synthesizing raw operational data into clear, interactive dashboards and strategic insights.',
    cta: 'Start an inquiry',
    deliverables: ['Executive KPI Dashboards', 'Data Pipelines & Cleansing', 'Decision Analytics'],
  },
  {
    code: '06',
    slug: 'cybersecurity',
    title: 'Cybersecurity',
    description: 'Securing codebases, protecting user authentication portals, and preventing web system vulnerabilities.',
    cta: 'Start an inquiry',
    deliverables: ['Code & Auth Audits', 'Threat Modeling', 'Hardening & Monitoring'],
  },
];

export default function Services() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [services, setServices] = useState<ServiceItem[]>(fallbackServices);
  const [inquiries, setInquiries] = useState<ServiceInquiry[]>([]);
  const [activeService, setActiveService] = useState<ServiceItem | null>(null);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    api.services().then(setServices).catch(() => setServices(fallbackServices));
  }, []);

  useEffect(() => {
    if (!user) {
      setInquiries([]);
      return;
    }
    api.inquiries().then(setInquiries).catch(() => setInquiries([]));
  }, [user]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') setActiveService(null);
    }
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  async function handleStatus(inquiryId: string, status: ServiceInquiry['status']) {
    setError('');
    try {
      const updated = await api.updateInquiry(inquiryId, status);
      setInquiries((current) => current.map((item) => (item.id === updated.id ? updated : item)));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to update inquiry status.');
    }
  }

  async function handleDelete(inquiryId: string) {
    setError('');
    try {
      await api.deleteInquiry(inquiryId);
      setInquiries((current) => current.filter((item) => item.id !== inquiryId));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to remove inquiry.');
    }
  }

  async function handleConvert(inquiryId: string) {
    setError('');
    try {
      const result = await api.convertInquiry(inquiryId);
      setInquiries((current) => current.map((item) => (item.id === result.inquiry.id ? result.inquiry : item)));
      navigate(`/projects/${result.project.id}`);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to convert inquiry into a project.');
    }
  }

  return (
    <div className="workspace-page">
      <header className="workspace-topbar">
        <Link className="brand brand-link" to={user ? '/' : '/login'}>
          <span className="brand-mark"><Sparkles size={16} /></span>
          <span>Zral<span className="brand-dot">.</span>ai</span>
        </Link>
        <div className="workspace-user">
          {user ? (
            <>
              <Link className="workspace-link" to="/">Dashboard</Link>
              <Link className="workspace-link" to="/projects">Projects</Link>
            </>
          ) : (
            <>
              <Link className="workspace-link" to="/login">Sign in</Link>
              <Link className="primary-button compact" to="/register">Create account</Link>
            </>
          )}
        </div>
      </header>

      <main className="workspace-main project-detail-main">
        <Link className="back-link" to={user ? '/' : '/login'}>
          <ArrowLeft size={15} /> {user ? 'Back to dashboard' : 'Back to sign in'}
        </Link>

        <div className="workspace-heading">
          <div>
            <div className="eyebrow"><span className="pulse-dot" /> Engineering &amp; AI Services</div>
            <h1>Capabilities built for real delivery<span>.</span></h1>
            <p>Choose a practice area below to start an inquiry, scope deliverables, or launch a Zral AI project.</p>
          </div>
        </div>

        {notice && (
          <div className="zral-notice" role="status">
            <CheckCircle2 size={16} />
            <span>{notice}</span>
            <button type="button" className="modal-close-inline" onClick={() => setNotice('')} aria-label="Dismiss notice">
              <X size={14} />
            </button>
          </div>
        )}
        {error && <p className="form-error">{error}</p>}

        <section className="services-grid">
          {services.map((service) => (
            <article className="service-card" key={service.code}>
              <div className="service-card-top">
                <span className="service-code">{service.code}</span>
                <ArrowUpRight size={16} className="service-arrow" />
              </div>
              <h2>{service.title}</h2>
              <p>{service.description}</p>
              <ul className="service-deliverables">
                {service.deliverables.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
              <button type="button" className="service-cta" onClick={() => setActiveService(service)}>
                {service.cta} <span>→</span>
              </button>
            </article>
          ))}
        </section>

        {user && (
          <section className="detail-section">
            <div className="detail-section-heading">
              <div>
                <h2>Your inquiries</h2>
                <p>Track active inquiries and convert scoped requests directly into engineering projects.</p>
              </div>
            </div>

            {inquiries.length === 0 ? (
              <div className="empty-state compact-empty">
                <Sparkles size={22} />
                <h2>No inquiries yet</h2>
                <p>Select any capability above and click “Start an inquiry” to submit your first request.</p>
              </div>
            ) : (
              <div className="studio-table-wrap">
                <table className="studio-table">
                  <thead>
                    <tr>
                      <th>Service</th>
                      <th>Summary</th>
                      <th>Timeline</th>
                      <th>Status</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {inquiries.map((inquiry) => (
                      <tr key={inquiry.id}>
                        <td>
                          <span className="service-code-inline">{inquiry.service_code}</span>
                          <strong>{inquiry.service_title}</strong>
                        </td>
                        <td>
                          <div className="table-primary">{inquiry.company || inquiry.full_name}</div>
                          <div className="table-secondary">{inquiry.message.slice(0, 90)}{inquiry.message.length > 90 ? '…' : ''}</div>
                        </td>
                        <td>{inquiry.timeline || 'Flexible'}</td>
                        <td>
                          <select
                            className="inline-select"
                            value={inquiry.status}
                            onChange={(event) => void handleStatus(inquiry.id, event.target.value as ServiceInquiry['status'])}
                            aria-label={`Status for ${inquiry.service_title}`}
                          >
                            <option value="new">New</option>
                            <option value="in_review">In review</option>
                            <option value="scheduled">Scheduled</option>
                            <option value="closed">Closed</option>
                          </select>
                        </td>
                        <td>
                          <div className="row-actions">
                            {inquiry.project_id ? (
                              <Link className="secondary-button btn-xs" to={`/projects/${inquiry.project_id}`}>Open project</Link>
                            ) : (
                              <button type="button" className="secondary-button btn-xs" onClick={() => void handleConvert(inquiry.id)}>
                                <FolderPlus size={13} /> Create project
                              </button>
                            )}
                            <button type="button" className="icon-danger-btn" onClick={() => void handleDelete(inquiry.id)} aria-label="Delete inquiry">
                              <Trash2 size={14} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}
      </main>

      {activeService && (
        <InquiryModal
          service={activeService}
          defaultName={user?.full_name || ''}
          defaultEmail={user?.email || ''}
          onClose={() => setActiveService(null)}
          onSubmitted={(created) => {
            setActiveService(null);
            setNotice(`Inquiry received for ${created.service_code} ${created.service_title}.`);
            if (user) setInquiries((current) => [created, ...current]);
          }}
        />
      )}
    </div>
  );
}

function InquiryModal({
  service,
  defaultName,
  defaultEmail,
  onClose,
  onSubmitted,
}: {
  service: ServiceItem;
  defaultName: string;
  defaultEmail: string;
  onClose: () => void;
  onSubmitted: (inquiry: ServiceInquiry) => void;
}) {
  const [fullName, setFullName] = useState(defaultName);
  const [email, setEmail] = useState(defaultEmail);
  const [company, setCompany] = useState('');
  const [budget, setBudget] = useState('');
  const [timeline, setTimeline] = useState('4–8 weeks');
  const [message, setMessage] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const created = await api.createInquiry({
        service_code: service.code,
        full_name: fullName.trim(),
        email: email.trim(),
        company: company.trim() || undefined,
        budget: budget.trim() || undefined,
        timeline: timeline.trim() || undefined,
        message: message.trim(),
      });
      onSubmitted(created);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to submit inquiry right now.');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <section className="create-modal" style={{ width: 'min(100%, 500px)' }} onClick={(event) => event.stopPropagation()}>
        <button type="button" className="modal-close" aria-label="Close inquiry form" onClick={onClose}>
          <X size={18} />
        </button>
        <div className="service-code">{service.code}</div>
        <h2>Start an inquiry — {service.title}</h2>
        <p>{service.description}</p>

        <form className="auth-form" onSubmit={submit}>
          <div className="edit-grid">
            <label className="auth-field">
              <span>Full name</span>
              <input value={fullName} onChange={(event) => setFullName(event.target.value)} placeholder="Alex Morgan" required />
            </label>
            <label className="auth-field">
              <span>Work email</span>
              <input type="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@company.com" required />
            </label>
          </div>
          <div className="edit-grid">
            <label className="auth-field">
              <span>Company <small>Optional</small></span>
              <input value={company} onChange={(event) => setCompany(event.target.value)} placeholder="Acme Labs" />
            </label>
            <label className="auth-field">
              <span>Target timeline</span>
              <select value={timeline} onChange={(event) => setTimeline(event.target.value)}>
                <option value="2–4 weeks">2–4 weeks</option>
                <option value="4–8 weeks">4–8 weeks</option>
                <option value="2–3 months">2–3 months</option>
                <option value="Ongoing partnership">Ongoing partnership</option>
              </select>
            </label>
          </div>
          <label className="auth-field">
            <span>Estimated budget <small>Optional</small></span>
            <input value={budget} onChange={(event) => setBudget(event.target.value)} placeholder="e.g. $5k – $15k" />
          </label>
          <label className="auth-field">
            <span>Project goals &amp; scope</span>
            <textarea
              rows={4}
              value={message}
              onChange={(event) => setMessage(event.target.value)}
              placeholder="Tell us what you're building, key constraints, and desired outcomes."
              minLength={10}
              required
            />
          </label>
          {error && <p className="form-error">{error}</p>}
          <div className="edit-actions">
            <button type="button" className="secondary-button" onClick={onClose}>Cancel</button>
            <button className="primary-button compact" disabled={submitting}>
              {submitting ? 'Submitting...' : 'Submit inquiry'}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
