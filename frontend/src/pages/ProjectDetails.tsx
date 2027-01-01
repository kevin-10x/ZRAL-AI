import { FormEvent, useEffect, useState } from 'react';
import { ArrowLeft, CheckCircle2, Clock3, Download, FolderKanban, Plus, Sparkles, Trash2 } from 'lucide-react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { durableStage } from '../stageConfig';
import { api, ApiError, type Project, type ProjectStatus, type ProjectVersion } from '../services/api';

const liveStudios = [
  { name: 'Database Design', detail: 'Schema modeling, SQL DDL & ERD', to: 'database', color: 'emerald-bg' },
  { name: 'Formal Methods', detail: 'BFS state-machine model checking', to: 'formal-methods', color: 'amber-bg' },
  { name: 'API Design', detail: 'REST endpoints & OpenAPI 3.1 export', to: 'api-design', color: 'orange-bg' },
  { name: 'Software Testing', detail: 'Test plans & requirement coverage', to: 'testing', color: 'green-bg' },
  { name: 'Security Analysis', detail: 'Automated scans & risk tracking', to: 'security', color: 'red-bg' },
];
const statuses: ProjectStatus[] = ['draft', 'active', 'completed', 'archived'];

export default function ProjectDetails() {
  const { projectId } = useParams();
  const navigate = useNavigate();
  const [project, setProject] = useState<Project | null>(null);
  const [versions, setVersions] = useState<ProjectVersion[]>([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState('');

  async function load() {
    if (!projectId) return;
    setLoading(true); setError('');
    try { const [loadedProject, loadedVersions] = await Promise.all([api.project(projectId), api.projectVersions(projectId)]); setProject(loadedProject); setVersions(loadedVersions); } catch (caught) { setError(caught instanceof ApiError ? caught.message : 'Unable to load project.'); } finally { setLoading(false); }
  }
  useEffect(() => { void load(); }, [projectId]);

  async function remove() {
    if (!projectId) return;
    try { await api.deleteProject(projectId); navigate('/projects'); }
    catch (caught) { setConfirmDelete(false); setError(caught instanceof ApiError ? caught.message : 'Unable to delete project.'); }
  }

  async function exportSpec() {
    if (!projectId || !project) return;
    setExporting(true); setError('');
    try {
      const payload = await api.exportProject(projectId);
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = `${project.name.toLowerCase().replace(/[^a-z0-9]+/g, '-') || 'project'}-spec.json`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to export specification.');
    } finally {
      setExporting(false);
    }
  }

  if (loading) return <div className="workspace-page"><div className="empty-state project-loading"><div className="loading-orb">✦</div><p>Loading project...</p></div></div>;
  if (!project) return <div className="workspace-page"><div className="empty-state project-loading"><FolderKanban size={28} /><h2>Project unavailable</h2><p>{error || 'This project could not be found.'}</p><Link className="primary-button compact empty-action" to="/projects">Back to projects</Link></div></div>;
  const canEdit = project.workspace_role === 'owner' || project.workspace_role === 'admin' || project.workspace_role === 'editor';
  const canDelete = project.workspace_role === 'owner' || project.workspace_role === 'admin';
  return <div className="workspace-page"><header className="workspace-topbar"><Link className="brand brand-link" to="/"><span className="brand-mark"><Sparkles size={16} /></span><span>Zral<span className="brand-dot">.</span>ai</span></Link><Link className="workspace-user workspace-link" to="/projects">All projects</Link></header><main className="workspace-main project-detail-main"><Link className="back-link" to="/projects"><ArrowLeft size={15} /> Back to projects</Link>{error && <p className="form-error">{error}</p>}<section className="project-detail-hero"><div><div className="eyebrow"><span className="pulse-dot" /> {project.project_type}</div><h1>{project.name}</h1><p>{project.description || 'No project description yet.'}</p><div className="detail-meta"><span className={`project-status status-${project.status}`}>{project.status}</span><span>Updated {new Date(project.updated_at).toLocaleDateString()}</span></div></div><div className="detail-actions">{!durableStage && <button className="secondary-button" onClick={() => void exportSpec()} disabled={exporting}><Download size={14} /> {exporting ? 'Exporting...' : 'Export JSON'}</button>}<Link className="secondary-button" to={`/projects/${project.id}/requirements`}><Sparkles size={14} /> Requirements Studio</Link>{canEdit && <button className="secondary-button" onClick={() => setEditing(true)}>Edit project</button>}{canDelete && <button className="danger-button" onClick={() => setConfirmDelete(true)}><Trash2 size={15} /> Delete</button>}</div></section>
    {confirmDelete && <section className="edit-panel"><p style={{ margin: '0 0 12px', fontSize: 12, color: '#e8eef9' }}>Delete <strong>{project.name}</strong>? Projects with engineering artifacts cannot be deleted and should be archived instead.</p><div className="edit-actions"><button type="button" className="secondary-button" onClick={() => setConfirmDelete(false)}>Cancel</button><button type="button" className="danger-button" onClick={() => void remove()}><Trash2 size={14} /> Confirm delete</button></div></section>}
    {editing && <EditProject project={project} onClose={() => setEditing(false)} onSaved={(saved) => { setProject(saved); setEditing(false); }} />}
    <section className="detail-section"><div className="detail-section-heading"><div><h2>Engineering studios</h2><p>Project-ready spaces for design and engineering work.</p></div></div><div className="future-studio-grid"><Link className="future-studio future-studio-link" to={`/projects/${project.id}/architecture`}><div className="studio-icon blue-bg"><Sparkles size={16} /></div><div><strong>Architecture & UML Studio</strong><span>Generate architectures, diagrams & checks</span></div></Link><Link className="future-studio future-studio-link" to={`/projects/${project.id}/uiux`}><div className="studio-icon pink-bg"><Sparkles size={16} /></div><div><strong>UI/UX Studio</strong><span>Inspect and generate screen designs</span></div></Link>{!durableStage && liveStudios.map((studio) => <Link className="future-studio future-studio-link" key={studio.name} to={`/projects/${project.id}/${studio.to}`}><div className={`studio-icon ${studio.color}`}><Sparkles size={16} /></div><div><strong>{studio.name}</strong><span>{studio.detail}</span></div></Link>)}</div></section>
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
