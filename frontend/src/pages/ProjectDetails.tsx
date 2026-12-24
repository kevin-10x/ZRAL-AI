import { FormEvent, useEffect, useState } from 'react';
import { ArrowLeft, CheckCircle2, Clock3, FolderKanban, Plus, Sparkles, Trash2 } from 'lucide-react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api, ApiError, type Project, type ProjectStatus, type ProjectVersion } from '../services/api';

const studios = ['UML Modelling', 'Database Design', 'Formal Methods', 'API Design', 'Software Testing', 'Security Analysis'];
const statuses: ProjectStatus[] = ['draft', 'active', 'completed', 'archived'];

export default function ProjectDetails() {
  const { projectId } = useParams();
  const navigate = useNavigate();
  const [project, setProject] = useState<Project | null>(null);
  const [versions, setVersions] = useState<ProjectVersion[]>([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState('');

  async function load() {
    if (!projectId) return;
    setLoading(true); setError('');
    try { const [loadedProject, loadedVersions] = await Promise.all([api.project(projectId), api.projectVersions(projectId)]); setProject(loadedProject); setVersions(loadedVersions); } catch (caught) { setError(caught instanceof ApiError ? caught.message : 'Unable to load project.'); } finally { setLoading(false); }
  }
  useEffect(() => { void load(); }, [projectId]);

  async function remove() {
    if (!projectId || !window.confirm('Delete this project? Projects with engineering artifacts cannot be deleted and should be archived instead.')) return;
    try { await api.deleteProject(projectId); navigate('/projects'); } catch (caught) { setError(caught instanceof ApiError ? caught.message : 'Unable to delete project.'); }
  }

  if (loading) return <div className="workspace-page"><div className="empty-state project-loading"><div className="loading-orb">✦</div><p>Loading project...</p></div></div>;
  if (!project) return <div className="workspace-page"><div className="empty-state project-loading"><FolderKanban size={28} /><h2>Project unavailable</h2><p>{error || 'This project could not be found.'}</p><Link className="primary-button compact empty-action" to="/projects">Back to projects</Link></div></div>;
  const canEdit = project.workspace_role === 'owner' || project.workspace_role === 'admin' || project.workspace_role === 'editor';
  const canDelete = project.workspace_role === 'owner' || project.workspace_role === 'admin';
  return <div className="workspace-page"><header className="workspace-topbar"><Link className="brand brand-link" to="/"><span className="brand-mark"><Sparkles size={16} /></span><span>Zral<span className="brand-dot">.</span>ai</span></Link><Link className="workspace-user workspace-link" to="/projects">All projects</Link></header><main className="workspace-main project-detail-main"><Link className="back-link" to="/projects"><ArrowLeft size={15} /> Back to projects</Link>{error && <p className="form-error">{error}</p>}<section className="project-detail-hero"><div><div className="eyebrow"><span className="pulse-dot" /> {project.project_type}</div><h1>{project.name}</h1><p>{project.description || 'No project description yet.'}</p><div className="detail-meta"><span className={`project-status status-${project.status}`}>{project.status}</span><span>Updated {new Date(project.updated_at).toLocaleDateString()}</span></div></div><div className="detail-actions"><Link className="secondary-button" to={`/projects/${project.id}/requirements`}><Sparkles size={14} /> Requirements Studio</Link>{canEdit && <button className="secondary-button" onClick={() => setEditing(true)}>Edit project</button>}{canDelete && <button className="danger-button" onClick={() => void remove()}><Trash2 size={15} /> Delete</button>}</div></section>{editing && <EditProject project={project} onClose={() => setEditing(false)} onSaved={(saved) => { setProject(saved); setEditing(false); }} />}
    <section className="detail-section"><div className="detail-section-heading"><div><h2>Engineering studios</h2><p>Project-ready spaces for design and engineering work.</p></div></div><div className="future-studio-grid"><Link className="future-studio future-studio-link" to={`/projects/${project.id}/architecture`}><div className="studio-icon blue-bg"><Sparkles size={16} /></div><div><strong>Software Architecture</strong><span>Open Architecture Studio</span></div></Link><Link className="future-studio future-studio-link" to={`/projects/${project.id}/uiux`}><div className="studio-icon pink-bg"><Sparkles size={16} /></div><div><strong>UI/UX Studio</strong><span>Inspect and generate screen designs</span></div></Link>{studios.map((studio) => <div className="future-studio" key={studio}><div className="studio-icon violet-bg"><Sparkles size={16} /></div><div><strong>{studio}</strong><span>Coming soon</span></div></div>)}</div></section>
    <section className="detail-section version-section"><div className="detail-section-heading"><div><h2>Version history</h2><p>Immutable snapshots preserve project decisions over time.</p></div><CreateVersion projectId={project.id} onCreated={(version) => setVersions((current) => [version, ...current])} /></div>{versions.length === 0 ? <div className="empty-state compact-empty"><Clock3 size={23} /><h2>No versions yet</h2><p>Create the first snapshot when the project context is ready.</p></div> : <div className="version-list">{versions.map((version) => <div className="version-row" key={version.id}><div className="version-number">v{version.version_number}</div><div><strong>{version.version_summary || 'Project snapshot'}</strong><span>{new Date(version.created_at).toLocaleString()}</span></div><CheckCircle2 size={17} /></div>)}</div>}</section>
  </main></div>;
}

function EditProject({ project, onClose, onSaved }: { project: Project; onClose: () => void; onSaved: (project: Project) => void }) {
  const [name, setName] = useState(project.name); const [description, setDescription] = useState(project.description || ''); const [projectType, setProjectType] = useState(project.project_type); const [status, setStatus] = useState(project.status); const [error, setError] = useState(''); const [saving, setSaving] = useState(false);
  async function submit(event: FormEvent) { event.preventDefault(); setSaving(true); setError(''); try { onSaved(await api.updateProject(project.id, { name, description, project_type: projectType, status })); } catch (caught) { setError(caught instanceof ApiError ? caught.message : 'Unable to update project.'); } finally { setSaving(false); } }
  return <section className="edit-panel"><form className="auth-form" onSubmit={submit}><div className="edit-grid"><label className="auth-field"><span>Project name</span><input value={name} onChange={(event) => setName(event.target.value)} maxLength={150} required /></label><label className="auth-field"><span>Project type</span><input value={projectType} onChange={(event) => setProjectType(event.target.value)} maxLength={100} required /></label></div><label className="auth-field"><span>Description</span><textarea value={description} onChange={(event) => setDescription(event.target.value)} rows={3} /></label><label className="auth-field"><span>Status</span><select value={status} onChange={(event) => setStatus(event.target.value as ProjectStatus)}>{statuses.map((value) => <option key={value} value={value}>{value}</option>)}</select></label>{error && <p className="form-error">{error}</p>}<div className="edit-actions"><button type="button" className="secondary-button" onClick={onClose}>Cancel</button><button className="primary-button compact" disabled={saving}>{saving ? 'Saving...' : 'Save changes'}</button></div></form></section>;
}

function CreateVersion({ projectId, onCreated }: { projectId: string; onCreated: (version: ProjectVersion) => void }) {
  const [summary, setSummary] = useState(''); const [error, setError] = useState(''); const [saving, setSaving] = useState(false);
  async function create() { setSaving(true); setError(''); try { onCreated(await api.createProjectVersion(projectId, { version_summary: summary })); setSummary(''); } catch (caught) { setError(caught instanceof ApiError ? caught.message : 'Unable to create version.'); } finally { setSaving(false); } }
  return <div className="version-create"><input value={summary} onChange={(event) => setSummary(event.target.value)} placeholder="Version summary (optional)" maxLength={5000} />{error && <span className="inline-error">{error}</span>}<button className="primary-button compact" onClick={() => void create()} disabled={saving}>{saving ? 'Saving...' : <><Plus size={15} /> Snapshot</>}</button></div>;
}
