import { FormEvent, useEffect, useMemo, useState } from 'react';
import { FolderKanban, Plus, Search, Sparkles, X } from 'lucide-react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, ApiError, type Project, type ProjectStatus, type Workspace } from '../services/api';

const statusLabels: Record<ProjectStatus, string> = { draft: 'Draft', active: 'Active', completed: 'Completed', archived: 'Archived' };

export default function Projects() {
  const [searchParams] = useSearchParams();
  const [projects, setProjects] = useState<Project[]>([]);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState(searchParams.get('workspace_id') ?? '');
  const [status, setStatus] = useState<ProjectStatus | ''>('');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [showCreate, setShowCreate] = useState(false);

  async function loadProjects() {
    setLoading(true);
    setError('');
    try {
      setProjects(await api.projects({ workspace_id: workspaceId || undefined, status: status || undefined, search: search || undefined }));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to load projects.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { api.workspaces().then(setWorkspaces).catch(() => setWorkspaces([])); }, []);
  useEffect(() => { void loadProjects(); }, [workspaceId, status]);

  const workspaceNames = useMemo(() => new Map(workspaces.map((workspace) => [workspace.id, workspace.name])), [workspaces]);

  return <div className="workspace-page">
    <header className="workspace-topbar"><Link className="brand brand-link" to="/"><span className="brand-mark"><Sparkles size={16} /></span><span>Zral<span className="brand-dot">.</span>ai</span></Link><Link className="workspace-user workspace-link" to="/workspaces">Switch workspace</Link></header>
    <main className="workspace-main projects-main">
      <div className="workspace-heading"><div><div className="eyebrow"><span className="pulse-dot" /> Project management</div><h1>Build with intention<span>.</span></h1><p>Organize software projects and preserve every engineering decision.</p></div><button className="primary-button compact" onClick={() => setShowCreate(true)}><Plus size={16} /> New project</button></div>
      <section className="project-toolbar"><label className="project-search"><Search size={16} /><input value={search} onChange={(event) => setSearch(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter') void loadProjects(); }} placeholder="Search projects" /></label><select value={workspaceId} onChange={(event) => setWorkspaceId(event.target.value)}><option value="">All workspaces</option>{workspaces.map((workspace) => <option key={workspace.id} value={workspace.id}>{workspace.name}</option>)}</select><select value={status} onChange={(event) => setStatus(event.target.value as ProjectStatus | '')}><option value="">All statuses</option>{Object.entries(statusLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select><button className="filter-button" onClick={() => void loadProjects()}>Apply</button></section>
      {error && <p className="form-error">{error}</p>}
      {loading ? <div className="empty-state"><div className="loading-orb">✦</div><p>Loading projects...</p></div> : projects.length === 0 ? <div className="empty-state"><FolderKanban size={28} /><h2>No projects found</h2><p>Create a project to start shaping its engineering plan.</p><button className="primary-button compact empty-action" onClick={() => setShowCreate(true)}><Plus size={15} /> Create project</button></div> : <div className="project-cards">{projects.map((project) => <Link className="project-card" key={project.id} to={`/projects/${project.id}`}><div className="project-card-top"><div className="workspace-tile-icon"><FolderKanban size={20} /></div><span className={`project-status status-${project.status}`}>{statusLabels[project.status]}</span></div><h2>{project.name}</h2><p>{project.description || 'No description yet.'}</p><div className="project-card-meta"><span>{project.project_type}</span><span>{workspaceNames.get(project.workspace_id) || 'Workspace'}</span></div></Link>)}</div>}
    </main>
    {showCreate && <CreateProject workspaces={workspaces} initialWorkspaceId={workspaceId} onClose={() => setShowCreate(false)} onCreated={(project) => { setProjects((current) => [project, ...current]); setShowCreate(false); }} />}
  </div>;
}

function CreateProject({ workspaces, initialWorkspaceId, onClose, onCreated }: { workspaces: Workspace[]; initialWorkspaceId: string; onClose: () => void; onCreated: (project: Project) => void }) {
  const [workspaceId, setWorkspaceId] = useState(initialWorkspaceId || workspaces[0]?.id || '');
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [projectType, setProjectType] = useState('web_application');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  async function submit(event: FormEvent) {
    event.preventDefault(); setSubmitting(true); setError('');
    try { onCreated(await api.createProject({ workspace_id: workspaceId, name, description, project_type: projectType })); } catch (caught) { setError(caught instanceof ApiError ? caught.message : 'Unable to create project.'); } finally { setSubmitting(false); }
  }
  return <div className="modal-backdrop"><section className="create-modal"><button className="modal-close" aria-label="Close" onClick={onClose}><X size={18} /></button><div className="modal-icon"><FolderKanban size={20} /></div><h2>Create a project</h2><p>Start with the project context your engineering team needs.</p><form className="auth-form" onSubmit={submit}><label className="auth-field"><span>Workspace</span><select value={workspaceId} onChange={(event) => setWorkspaceId(event.target.value)} required>{workspaces.map((workspace) => <option key={workspace.id} value={workspace.id}>{workspace.name}</option>)}</select></label><label className="auth-field"><span>Project name</span><input value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. Atlas Mobile" maxLength={150} required /></label><label className="auth-field"><span>Project type</span><input value={projectType} onChange={(event) => setProjectType(event.target.value)} placeholder="e.g. web_application" maxLength={100} required /></label><label className="auth-field"><span>Description <small>Optional</small></span><textarea value={description} onChange={(event) => setDescription(event.target.value)} placeholder="What are you building?" rows={3} /></label>{error && <p className="form-error">{error}</p>}<button className="primary-button" disabled={submitting || !workspaceId}>{submitting ? 'Creating...' : 'Create project'} <span>→</span></button></form></section></div>;
}
