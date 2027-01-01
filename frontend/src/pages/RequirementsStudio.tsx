import { durableStage } from '../stageConfig';
import { FormEvent, useEffect, useState } from 'react';
import { AlertTriangle, ArrowLeft, Check, CircleHelp, Clock3, Edit3, FileText, Lightbulb, LoaderCircle, Sparkles, X } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import { api, ApiError, type AgentRun, type Project, type Requirement, type RequirementsGenerationResponse } from '../services/api';

const statusLabels: Record<Requirement['status'], string> = {
  draft: 'Draft', ai_generated: 'AI generated', validated: 'Validated', human_review: 'Human review', needs_clarification: 'Needs clarification', needs_revision: 'Needs revision', approved: 'Approved', rejected: 'Rejected',
};

export default function RequirementsStudio() {
  const { projectId } = useParams();
  const [project, setProject] = useState<Project | null>(null);
  const [requirements, setRequirements] = useState<Requirement[]>([]);
  const [runs, setRuns] = useState<AgentRun[]>([]);
  const [idea, setIdea] = useState('');
  const [context, setContext] = useState<RequirementsGenerationResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState('');

  async function load() {
    if (!projectId) return;
    setLoading(true); setError('');
    try {
      const [loadedProject, loadedRequirements, loadedRuns] = await Promise.all([api.project(projectId), api.requirements(projectId), api.agentRuns(projectId)]);
      setProject(loadedProject); setRequirements(loadedRequirements); setRuns(loadedRuns);
    } catch (caught) { setError(caught instanceof ApiError ? caught.message : 'Unable to load the Requirements Studio.'); }
    finally { setLoading(false); }
  }
  useEffect(() => { void load(); }, [projectId]);

  async function generate(event: FormEvent) {
    event.preventDefault();
    if (!projectId || idea.trim().length < 10) { setError('Describe the project idea in at least 10 characters.'); return; }
    setGenerating(true); setError('');
    try {
      const result = await api.generateRequirements({ project_id: projectId, idea: idea.trim() });
      setContext(result);
      setRequirements((current) => {
        const seen = new Set(result.requirements.map((r) => r.id));
        return [...result.requirements, ...current.filter((r) => !seen.has(r.id))];
      });
      setRuns((current) => [result.agent_run, ...current]);
    } catch (caught) { setError(caught instanceof ApiError ? caught.message : 'Requirements generation failed.'); }
    finally { setGenerating(false); }
  }

  async function updateRequirement(updated: Requirement) {
    setRequirements((current) => current.map((item) => item.id === updated.id ? updated : item));
  }

  if (loading) return <Shell><div className="empty-state project-loading"><div className="loading-orb">✦</div><p>Loading Requirements Studio...</p></div></Shell>;
  if (!project) return <Shell><div className="empty-state project-loading"><FileText size={28} /><h2>Project unavailable</h2><p>{error || 'This project could not be found.'}</p><Link className="primary-button compact empty-action" to="/projects">Back to projects</Link></div></Shell>;
  const canReview = project.workspace_role === 'owner' || project.workspace_role === 'admin' || project.workspace_role === 'editor';
  return <Shell>
    <main className="workspace-main requirements-main">
      <Link className="back-link" to={`/projects/${project.id}`}><ArrowLeft size={15} /> Back to project</Link>
      <section className="requirements-header"><div><div className="eyebrow"><span className="pulse-dot" /> Gemini Requirements Agent</div><h1>{project.name}</h1><p>{project.description || 'No project description yet.'}</p><div className="detail-meta"><span className={`project-status status-${project.status}`}>{project.status}</span><span>AI output requires human review</span></div></div><div className="requirements-header-icon"><Sparkles size={31} /></div></section>
      {error && <p className="form-error">{error}</p>}
      <section className="requirements-grid">
        <div>
          <section className="panel idea-panel"><div className="panel-heading"><div><h2>Describe the software idea</h2><p>{durableStage ? 'Live AI generation is disabled in private staging.' : 'Gemini treats your description as untrusted project data and identifies unknowns instead of inventing decisions.'}</p></div><Lightbulb size={18} /></div><form onSubmit={generate}><textarea className="idea-input" value={idea} onChange={(event) => setIdea(event.target.value)} maxLength={20000} placeholder="Example: Build a school management system for Kenyan secondary schools..." rows={7} /><div className="idea-actions"><span>{idea.length}/20,000 characters</span><button className="primary-button compact" disabled={durableStage || generating || idea.trim().length < 10}>{generating ? <><LoaderCircle className="spin" size={15} /> Generating...</> : <><Sparkles size={15} /> Generate requirements</>}</button></div></form></section>
          {context && <ContextPanel context={context} />}
          <section className="detail-section requirements-list-section"><div className="detail-section-heading"><div><h2>Generated requirements</h2><p>{requirements.length ? `${requirements.length} requirements · validation is deterministic, not formal verification` : 'Generated requirements will appear here.'}</p></div></div>{requirements.length === 0 ? <div className="empty-state compact-empty"><FileText size={23} /><h2>No requirements yet</h2><p>Describe the product idea to start an engineering review.</p></div> : <div className="requirements-list">{requirements.map((requirement) => <RequirementCard key={requirement.id} requirement={requirement} canReview={canReview} onUpdated={(updated) => void updateRequirement(updated)} />)}</div>}</section>
        </div>
        <aside className="requirements-sidebar"><section className="panel"><div className="panel-heading"><div><h2>Agent execution history</h2><p>Gemini calls and outcomes</p></div><Clock3 size={17} /></div>{runs.length === 0 ? <div className="sidebar-empty">No agent runs yet.</div> : <div className="run-list">{runs.map((run) => <div className="run-item" key={run.id}><div className={`run-status run-${run.status}`} /> <div><strong>{run.agent_type}</strong><span>{run.model || 'gemini-helium'} · {run.status}</span><small>{run.created_at ? new Date(run.created_at).toLocaleString() : 'Pending'}</small></div></div>)}</div>}</section></aside>
      </section>
    </main>
  </Shell>;
}

function RequirementCard({ requirement, canReview, onUpdated }: { requirement: Requirement; canReview: boolean; onUpdated: (requirement: Requirement) => void }) {
  const [editing, setEditing] = useState(false);
  const [rejecting, setRejecting] = useState(false);
  const [rejectionReason, setRejectionReason] = useState('');
  const [title, setTitle] = useState(requirement.title);
  const [description, setDescription] = useState(requirement.description);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [working, setWorking] = useState(false);
  async function save(event: FormEvent) {
    event.preventDefault(); setSaving(true); setError('');
    try { onUpdated(await api.updateRequirement(requirement.id, { title, description })); setEditing(false); }
    catch (caught) { setError(caught instanceof ApiError ? caught.message : 'Unable to edit requirement.'); }
    finally { setSaving(false); }
  }
  async function approve() { setWorking(true); setError(''); try { onUpdated(await api.approveRequirement(requirement.id)); } catch (caught) { setError(caught instanceof ApiError ? caught.message : 'Unable to approve requirement.'); } finally { setWorking(false); } }
  async function submitReject(event: FormEvent) {
    event.preventDefault();
    if (!rejectionReason.trim()) { setError('Please enter a reason for rejection.'); return; }
    setWorking(true); setError('');
    try { onUpdated(await api.rejectRequirement(requirement.id, rejectionReason.trim())); setRejecting(false); setRejectionReason(''); }
    catch (caught) { setError(caught instanceof ApiError ? caught.message : 'Unable to reject requirement.'); }
    finally { setWorking(false); }
  }
  return <article className="requirement-card"><div className="requirement-card-top"><div><span className="requirement-code">{requirement.requirement_code}</span><span className={`requirement-type type-${requirement.requirement_type}`}>{requirement.requirement_type.replace('_', ' ')}</span></div><div className="requirement-card-badges"><span className={`priority priority-${requirement.priority}`}>{requirement.priority}</span><span className={`review-status review-${requirement.status}`}>{statusLabels[requirement.status]}</span></div></div>{editing ? <form className="requirement-edit-form" onSubmit={save}><input value={title} onChange={(event) => setTitle(event.target.value)} maxLength={255} required /><textarea value={description} onChange={(event) => setDescription(event.target.value)} maxLength={10000} rows={4} required />{error && <p className="inline-error">{error}</p>}<div className="edit-actions"><button type="button" className="secondary-button" onClick={() => setEditing(false)}>Cancel</button><button className="primary-button compact" disabled={saving}>{saving ? 'Saving...' : 'Save edit'}</button></div></form> : <><h3>{requirement.title}</h3><p className="requirement-description">{requirement.description}</p><div className="criteria-block"><strong>Acceptance criteria</strong>{requirement.acceptance_criteria?.length ? <ul>{requirement.acceptance_criteria.map((criterion, idx) => <li key={`${idx}-${criterion}`}>{criterion}</li>)}</ul> : <span className="warning-text">Missing acceptance criteria</span>}</div>{requirement.validation_messages?.map((message, index) => <div className="validation-message" key={`${message.code}-${index}`}><AlertTriangle size={14} /><span><strong>{message.message}</strong>{message.suggestion && <small>{message.suggestion}</small>}</span></div>)}{rejecting && <form className="requirement-edit-form" onSubmit={submitReject}><textarea value={rejectionReason} onChange={(event) => setRejectionReason(event.target.value)} placeholder="Why does this requirement need revision?" rows={2} required /><div className="edit-actions"><button type="button" className="secondary-button" onClick={() => setRejecting(false)}>Cancel</button><button type="submit" className="reject-button" disabled={working}>Confirm reject</button></div></form>}{error && <p className="inline-error">{error}</p>}<div className="requirement-actions">{canReview && <button className="secondary-button" onClick={() => setEditing(true)}><Edit3 size={14} /> Edit</button>}{canReview && requirement.status !== 'approved' && requirement.validation_status !== 'invalid' && requirement.validation_status !== 'needs_clarification' && <button className="approve-button" disabled={working} onClick={() => void approve()}><Check size={14} /> Approve</button>}{canReview && requirement.status !== 'approved' && !rejecting && <button className="reject-button" disabled={working} onClick={() => setRejecting(true)}><X size={14} /> Reject</button>}</div></>}</article>;
}

function ContextPanel({ context }: { context: RequirementsGenerationResponse }) {
  return <section className="context-panel"><div className="context-block"><strong>Project understanding</strong><p>{context.project_summary}</p></div>{context.clarification_questions.length > 0 && <div className="context-block context-warning"><CircleHelp size={16} /><div><strong>Questions requiring clarification</strong><ul>{context.clarification_questions.map((item, i) => <li key={`${i}-${item}`}>{item}</li>)}</ul></div></div>}{context.ambiguities.length > 0 && <div className="context-block"><strong>Ambiguities</strong><ul>{context.ambiguities.map((item, i) => <li key={`${i}-${item}`}>{item}</li>)}</ul></div>}<div className="context-columns"><div><strong>Assumptions</strong><ul>{context.assumptions.map((item, i) => <li key={`${i}-${item}`}>{item}</li>)}</ul></div><div><strong>Technical risks</strong><ul>{context.technical_risks.map((item, i) => <li key={`${i}-${item}`}>{item}</li>)}</ul></div></div></section>;
}

function Shell({ children }: { children: React.ReactNode }) { return <div className="workspace-page"><header className="workspace-topbar"><Link className="brand brand-link" to="/"><span className="brand-mark"><Sparkles size={16} /></span><span>Zral<span className="brand-dot">.</span>ai</span></Link><Link className="workspace-user workspace-link" to="/projects">All projects</Link></header>{children}</div>; }
