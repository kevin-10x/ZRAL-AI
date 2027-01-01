import { useEffect, useState } from 'react';
import { Bell, Briefcase, ChevronDown, CircleHelp, FileText, FolderKanban, LayoutDashboard, LogOut, Menu, Plus, Search, Settings, Sparkles, Users, X, type LucideIcon } from 'lucide-react';
import { Navigate, Route, Routes, useNavigate } from 'react-router-dom';
import Login from './pages/Login';
import Register from './pages/Register';
import Workspaces from './pages/Workspaces';
import Billing from './pages/Billing';
import ProtectedRoute from './components/ProtectedRoute';
import Projects from './pages/Projects';
import ProjectDetails from './pages/ProjectDetails';
import RequirementsStudio from './pages/RequirementsStudio';
import ArchitectureStudio from './pages/ArchitectureStudio';
import UMLStudio from './features/uml/UMLStudio';
import UIUXStudio from './features/uiux/UIUXStudio';
import Services from './pages/Services';
import {
  ApiDesignStudio,
  DatabaseArchitectStudio,
  FormalMethodsStudio,
  SecurityAnalysisStudio,
  TestingStudio,
} from './pages/EngineeringStudios';
import { api, type Project } from './services/api';
import { useAuth } from './contexts/AuthContext';
import { durableStage } from './stageConfig';

type StudioRoute =
  | 'requirements'
  | 'architecture'
  | 'uiux'
  | 'diagrams'
  | 'formal-methods'
  | 'database'
  | 'api-design'
  | 'testing'
  | 'security';
type Studio = { title: string; description: string; icon: string; color: string; badge?: string; route?: StudioRoute };
const allStudios: Studio[] = [
  { title: 'Requirements Engineering', description: 'Shape ideas into clear, testable requirements.', icon: '◎', color: 'violet', route: 'requirements' },
  { title: 'System Architecture', description: 'Design resilient systems from the ground up.', icon: '⌘', color: 'blue', route: 'architecture' },
  { title: 'UI/UX Design', description: 'Create thoughtful product experiences.', icon: '✦', color: 'pink', route: 'uiux' },
  { title: 'UML Studio', description: 'Visualize flows, models, and relationships.', icon: '⌁', color: 'cyan', route: 'diagrams' },
  { title: 'Formal Methods', description: 'Verify logic with mathematical precision.', icon: '∑', color: 'amber', route: 'formal-methods' },
  { title: 'Database Architect', description: 'Model data that scales with confidence.', icon: '▣', color: 'emerald', route: 'database' },
  { title: 'API Design', description: 'Build consistent, developer-friendly APIs.', icon: '↗', color: 'orange', route: 'api-design' },
  { title: 'Testing Studio', description: 'Plan coverage before code is written.', icon: '✓', color: 'green', route: 'testing' },
  { title: 'Security Analysis', description: 'Find and mitigate risks early.', icon: '◈', color: 'red', route: 'security' },
  { title: 'AI Agent Centre', description: 'Coordinate specialist Gemini agents in one place.', icon: '✺', color: 'indigo', route: 'requirements' },
];
const studios = durableStage ? allStudios.filter(studio => ['requirements', 'architecture', 'uiux', 'diagrams'].includes(studio.route ?? '')) : allStudios;
function Dashboard() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [projects, setProjects] = useState<Project[]>([]);
  const [workspaceName, setWorkspaceName] = useState('Your workspace');
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [aiModel, setAiModel] = useState<string>(durableStage ? 'Offline' : 'gemini-helium');
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  useEffect(() => {
    api.projects({ limit: 10, offset: 0 }).then(setProjects).catch(() => setProjects([]));
    api.workspaces().then((workspaces) => setWorkspaceName(workspaces[0]?.name || 'Your workspace')).catch(() => setWorkspaceName('Your workspace'));
    api.aiStatus().then((status) => setAiModel(status.model)).catch(() => undefined);
  }, []);
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setSearchOpen((open) => !open);
      } else if (event.key === 'Escape') {
        setSearchOpen(false);
      }
    }
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);
  const displayName = user?.full_name || 'there';
  const initials = displayName.split(/\s+/).map((part) => part[0]).join('').slice(0, 2).toUpperCase() || 'ZR';
  const primaryProject = projects[0];
  function openStudio(studio: Studio) {
    if (!studio.route) {
      navigate('/projects');
      return;
    }
    if (!primaryProject) {
      navigate('/projects');
      return;
    }
    if (studio.route === 'diagrams') navigate(`/projects/${primaryProject.id}/architecture`);
    else navigate(`/projects/${primaryProject.id}/${studio.route}`);
  }
  async function handleLogout() {
    await logout();
    navigate('/login', { replace: true });
  }
  const normalizedQuery = searchQuery.trim().toLowerCase();
  const matchingProjects = normalizedQuery ? projects.filter((p) => p.name.toLowerCase().includes(normalizedQuery) || (p.description || '').toLowerCase().includes(normalizedQuery)) : projects.slice(0, 5);
  const matchingStudios = normalizedQuery ? studios.filter((s) => s.title.toLowerCase().includes(normalizedQuery) || s.description.toLowerCase().includes(normalizedQuery)) : studios.filter((s) => s.route);
  return <div className="app-shell">
    <aside className={`sidebar ${sidebarOpen ? 'sidebar-open' : ''}`}>
      <div className="brand"><span className="brand-mark"><Sparkles size={16} /></span><span>Zral<span className="brand-dot">.</span>ai</span></div>
      <button className="new-project" onClick={() => navigate('/projects')}><Plus size={17} /> New project</button>
      <nav className="nav-list"><NavItem icon={LayoutDashboard} label="Overview" active onClick={() => { setSidebarOpen(false); navigate('/'); }} /><NavItem icon={FolderKanban} label="My projects" onClick={() => { setSidebarOpen(false); navigate('/projects'); }} />{!durableStage && <NavItem icon={Briefcase} label="Services" onClick={() => { setSidebarOpen(false); navigate('/services'); }} />}<NavItem icon={Sparkles} label="Agent centre" onClick={() => { setSidebarOpen(false); navigate(primaryProject ? `/projects/${primaryProject.id}/requirements` : '/projects'); }} /><NavItem icon={FileText} label="Documents" onClick={() => { setSidebarOpen(false); navigate(primaryProject ? `/projects/${primaryProject.id}` : '/projects'); }} /><NavItem icon={Users} label="Workspaces" onClick={() => { setSidebarOpen(false); navigate('/workspaces'); }} /></nav>
      <div className="sidebar-bottom"><div className="workspace-label">WORKSPACE</div><button className="workspace-card" style={{ width: '100%', textAlign: 'left' }} onClick={() => navigate('/workspaces')}><div className="workspace-avatar">{workspaceName.slice(0, 1).toUpperCase()}</div><div><strong>{workspaceName}</strong><span>Switch workspace</span></div><ChevronDown size={15} /></button><NavItem icon={Settings} label="Settings" onClick={() => navigate('/workspaces')} /><NavItem icon={CircleHelp} label="Help centre" onClick={() => setSearchOpen(true)} /><NavItem icon={LogOut} label="Sign out" onClick={() => void handleLogout()} /><div className="user-card"><div className="user-avatar">{initials}</div><div><strong>{displayName}</strong><span>{user?.email || 'Authenticated user'}</span></div></div></div>
    </aside>
    {sidebarOpen && <button className="mobile-overlay" aria-label="Close navigation" onClick={() => setSidebarOpen(false)} />}
    <main className="main-content">
      <header className="topbar"><button className="mobile-menu" aria-label="Open navigation" onClick={() => setSidebarOpen(true)}><Menu size={20} /></button><div className="breadcrumbs"><span>Workspace</span><span>/</span><strong>Overview</strong></div><div className="top-actions"><button className="search" onClick={() => setSearchOpen(true)} aria-label="Search projects and studios"><Search size={16} /><span>Search anything</span><kbd>⌘ K</kbd></button><button className="icon-button" aria-label="Projects" onClick={() => navigate('/projects')}><Bell size={18} /><i /></button><div className="mini-avatar" title={displayName}>{initials}</div></div></header>
      <div className="page-content">
        <section className="hero"><div><div className="eyebrow"><span className="pulse-dot" /> {durableStage ? 'Private durable staging · AI provider disabled' : 'Engineering intelligence, powered by Gemini'}</div><h1>Welcome back, {displayName.split(/\s+/)[0]}<span className="heading-dot">.</span></h1><p>Turn your next big idea into an engineering plan your team can build with confidence.</p></div><div className="hero-art"><div className="orbit orbit-one" /><div className="orbit orbit-two" /><Sparkles size={30} /></div></section>
        <section className="section-heading"><div><h2>Engineering studios</h2><p>Specialized spaces for every stage of your product journey.</p></div><button className="text-button" onClick={() => navigate('/projects')}>View all projects <span>→</span></button></section>
        <div className="studio-grid">{studios.map((studio) => <StudioCard key={studio.title} studio={studio} onClick={() => openStudio(studio)} />)}</div>
        <div className="dashboard-grid"><section className="panel projects-panel"><PanelHeading title="Project overview" action="View all projects" onAction={() => navigate('/projects')} />{projects.length === 0 ? <div className="dashboard-empty"><FolderKanban size={22} /><span>No projects yet. Create your first project to begin.</span><button className="text-button" onClick={() => navigate('/projects')}>Create project →</button></div> : <><button className="project-highlight" style={{ width: '100%', textAlign: 'left' }} onClick={() => navigate(`/projects/${projects[0].id}`)}><div className="project-icon violet-bg"><FolderKanban size={19} /></div><div className="project-info"><div className="project-title"><strong>{projects[0].name}</strong><span className={`status-pill project-status status-${projects[0].status}`}>{projects[0].status}</span></div><p>{projects[0].description || 'No description yet.'}</p><div className="progress-row"><span>Project status</span><strong>{projects[0].status}</strong></div><div className="progress-track"><span style={{ width: projects[0].status === 'completed' ? '100%' : projects[0].status === 'active' ? '68%' : '28%' }} /></div></div></button><div className="project-list">{projects.slice(1, 3).map((project, index) => <ProjectRow key={project.id} name={project.name} detail={`${project.project_type} · ${project.status}`} progress={project.status === 'completed' ? 100 : project.status === 'active' ? 68 : 28} color={index === 0 ? 'blue' : 'cyan'} onClick={() => navigate(`/projects/${project.id}`)} />)}</div></>}</section><section className="panel agents-panel"><PanelHeading title={durableStage ? "AI provider (offline)" : "Gemini agents"} action="Open studio" onAction={() => navigate(primaryProject ? `/projects/${primaryProject.id}/requirements` : '/projects')} /><div className="agent-summary"><div className="agent-orb"><Sparkles size={22} /></div><div><strong>Model: {aiModel}</strong><p>{durableStage ? "Live AI generation is disabled" : "4 specialist engineering agents ready"}</p></div>{!durableStage && <span className="online-dot" />}</div>{!durableStage && <div className="agent-bars"><AgentBar name="Requirements analyst" load="Ready" width="100%" color="violet" /><AgentBar name="Architecture advisor" load="Ready" width="100%" color="blue" /><AgentBar name="UML & UI/UX designers" load="Ready" width="100%" color="cyan" /></div>}</section></div>
        <section className="panel activity-panel"><PanelHeading title="Recent projects" action="View all projects" onAction={() => navigate('/projects')} /><div className="activity-list">{projects.length === 0 ? <div className="dashboard-empty"><FolderKanban size={22} /><span>No project activity yet.</span></div> : projects.slice(0, 4).map((project, index) => <button className="activity-row" style={{ width: '100%', textAlign: 'left', background: 'none' }} key={project.id} onClick={() => navigate(`/projects/${project.id}`)}><div className={`activity-icon ${index % 2 === 0 ? 'violet' : 'blue'}-bg`}><FolderKanban size={17} /></div><div className="activity-text"><strong>{project.name}</strong><span>{project.status} · {project.project_type}</span></div><time>{new Date(project.updated_at).toLocaleDateString()}</time></button>)}</div></section>
        {!durableStage && <section className="panel activity-panel"><PanelHeading title="Services & capabilities (01–06)" action="Start an inquiry" onAction={() => navigate('/services')} /><div className="dashboard-services-strip">{[{ c: '01', t: 'Web Development' }, { c: '02', t: 'System Development' }, { c: '03', t: 'AI Development' }, { c: '04', t: 'Data Science' }, { c: '05', t: 'Data Analysis' }, { c: '06', t: 'Cybersecurity' }].map((item) => <button key={item.c} type="button" className="service-mini-tile" onClick={() => navigate('/services')}><span className="service-code">{item.c}</span><strong>{item.t}</strong></button>)}</div></section>}
      </div>
    </main>
    {searchOpen && <div className="modal-backdrop" onClick={() => setSearchOpen(false)}><section className="create-modal" style={{ width: 'min(100%, 520px)' }} onClick={(event) => event.stopPropagation()}><button className="modal-close" aria-label="Close search" onClick={() => setSearchOpen(false)}><X size={18} /></button><h2>Quick jump</h2><p>Search your projects and engineering studios.</p><label className="project-search" style={{ marginBottom: 14 }}><Search size={16} /><input autoFocus value={searchQuery} onChange={(event) => setSearchQuery(event.target.value)} placeholder="Type a project or studio name..." /></label><div style={{ display: 'grid', gap: 6, maxHeight: 300, overflowY: 'auto' }}>{matchingProjects.map((p) => <button key={p.id} className="project-row project-row-button" onClick={() => { setSearchOpen(false); navigate(`/projects/${p.id}`); }}><div className="project-small-icon violet-bg"><FolderKanban size={15} /></div><div className="project-row-info"><strong>{p.name}</strong><span>Project · {p.status}</span></div></button>)}{matchingStudios.map((s) => <button key={s.title} className="project-row project-row-button" onClick={() => { setSearchOpen(false); openStudio(s); }}><div className={`project-small-icon ${s.color}-bg`}>{s.icon}</div><div className="project-row-info"><strong>{s.title}</strong><span>{s.badge || 'Engineering studio'}</span></div></button>)}</div></section></div>}
  </div>;
}
function NavItem({ icon: Icon, label, active = false, onClick }: { icon: LucideIcon; label: string; active?: boolean; onClick?: () => void }) { return <button className={`nav-item ${active ? 'active' : ''}`} onClick={onClick}><Icon size={18} /><span>{label}</span>{label === 'Agent centre' && <span className="nav-count">4</span>}</button>; }
function PanelHeading({ title, action, onAction }: { title: string; action: string; onAction?: () => void }) { return <div className="panel-heading"><h2>{title}</h2><button className="panel-action" onClick={onAction}>{action} <span>→</span></button></div>; }
function StudioCard({ studio, onClick }: { studio: Studio; onClick: () => void }) { return <button className="studio-card" onClick={onClick}><div className={`studio-icon ${studio.color}-bg`}>{studio.icon}</div><div className="studio-card-copy"><strong>{studio.title}</strong><p>{studio.description}</p></div><span className="card-arrow">↗</span></button>; }
function ProjectRow({ name, detail, progress, color, onClick }: { name: string; detail: string; progress: number; color: string; onClick?: () => void }) { return <button className="project-row project-row-button" onClick={onClick}><div className={`project-small-icon ${color}-bg`}><FolderKanban size={15} /></div><div className="project-row-info"><strong>{name}</strong><span>{detail}</span></div><div className="row-progress"><div className="progress-track"><span className={color} style={{ width: `${progress}%` }} /></div><b>{progress}%</b></div></button>; }
function AgentBar({ name, load, width, color }: { name: string; load: string; width: string; color: string }) { return <div className="agent-bar"><div><span>{name}</span><b className={load === 'Working' ? 'working' : ''}>{load}</b></div><div className="progress-track"><span className={color} style={{ width }} /></div></div>; }

export default function App() {
  return <>{durableStage && <div className="stage-notice">PRIVATE STAGING · Synthetic data only · No live AI or payments · Some demo-only studios unavailable</div>}<Routes>
    <Route path="/login" element={<Login />} />
    <Route path="/register" element={<Register />} />
    <Route path="/services" element={durableStage ? <Navigate to="/workspaces" replace /> : <Services />} />
    <Route path="/billing" element={<ProtectedRoute><Billing /></ProtectedRoute>} />
    <Route path="/workspaces" element={<ProtectedRoute><Workspaces /></ProtectedRoute>} />
    <Route path="/projects" element={<ProtectedRoute><Projects /></ProtectedRoute>} />
    <Route path="/projects/:projectId" element={<ProtectedRoute><ProjectDetails /></ProtectedRoute>} />
    <Route path="/projects/:projectId/requirements" element={<ProtectedRoute><RequirementsStudio /></ProtectedRoute>} />
    <Route path="/projects/:projectId/architecture" element={<ProtectedRoute><ArchitectureStudio /></ProtectedRoute>} />
    <Route path="/projects/:projectId/architecture/:architectureId" element={<ProtectedRoute><ArchitectureStudio /></ProtectedRoute>} />
    <Route path="/projects/:projectId/uiux" element={<ProtectedRoute><UIUXStudio /></ProtectedRoute>} />
    <Route path="/projects/:projectId/diagrams/:diagramId" element={<ProtectedRoute><UMLStudio /></ProtectedRoute>} />
    <Route path="/projects/:projectId/formal-methods" element={<ProtectedRoute>{durableStage ? <Navigate to="/projects" replace /> : <FormalMethodsStudio />}</ProtectedRoute>} />
    <Route path="/projects/:projectId/database" element={<ProtectedRoute>{durableStage ? <Navigate to="/projects" replace /> : <DatabaseArchitectStudio />}</ProtectedRoute>} />
    <Route path="/projects/:projectId/api-design" element={<ProtectedRoute>{durableStage ? <Navigate to="/projects" replace /> : <ApiDesignStudio />}</ProtectedRoute>} />
    <Route path="/projects/:projectId/testing" element={<ProtectedRoute>{durableStage ? <Navigate to="/projects" replace /> : <TestingStudio />}</ProtectedRoute>} />
    <Route path="/projects/:projectId/security" element={<ProtectedRoute>{durableStage ? <Navigate to="/projects" replace /> : <SecurityAnalysisStudio />}</ProtectedRoute>} />
    <Route path="/" element={<ProtectedRoute><Dashboard /></ProtectedRoute>} />
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes></>;
}
