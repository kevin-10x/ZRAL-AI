import { useEffect, useState } from 'react';
import { Bell, ChevronDown, CircleHelp, FileText, FolderKanban, LayoutDashboard, Menu, Plus, Search, Settings, Sparkles, Users, type LucideIcon } from 'lucide-react';
import { Navigate, Route, Routes, useNavigate } from 'react-router-dom';
import Login from './pages/Login';
import Register from './pages/Register';
import Workspaces from './pages/Workspaces';
import ProtectedRoute from './components/ProtectedRoute';
import Projects from './pages/Projects';
import ProjectDetails from './pages/ProjectDetails';
import RequirementsStudio from './pages/RequirementsStudio';
import ArchitectureStudio from './pages/ArchitectureStudio';
import UMLStudio from './features/uml/UMLStudio';
import UIUXStudio from './features/uiux/UIUXStudio';
import { api, type Project } from './services/api';
import { useAuth } from './contexts/AuthContext';

type Studio = { title: string; description: string; icon: string; color: string; badge?: string };
const studios: Studio[] = [
  { title: 'Requirements Engineering', description: 'Shape ideas into clear, testable requirements.', icon: '◎', color: 'violet' },
  { title: 'System Architecture', description: 'Design resilient systems from the ground up.', icon: '⌘', color: 'blue' },
  { title: 'UI/UX Design', description: 'Create thoughtful product experiences.', icon: '✦', color: 'pink' },
  { title: 'UML Studio', description: 'Visualize flows, models, and relationships.', icon: '⌁', color: 'cyan' },
  { title: 'Formal Methods', description: 'Verify logic with mathematical precision.', icon: '∑', color: 'amber', badge: 'Soon' },
  { title: 'Database Architect', description: 'Model data that scales with confidence.', icon: '▣', color: 'emerald' },
  { title: 'API Design', description: 'Build consistent, developer-friendly APIs.', icon: '↗', color: 'orange' },
  { title: 'Testing Studio', description: 'Plan coverage before code is written.', icon: '✓', color: 'green' },
  { title: 'Security Analysis', description: 'Find and mitigate risks early.', icon: '◈', color: 'red' },
  { title: 'AI Agent Centre', description: 'Coordinate specialist agents in one place.', icon: '✺', color: 'indigo' },
];
function Dashboard() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [projects, setProjects] = useState<Project[]>([]);
  const [workspaceName, setWorkspaceName] = useState('Your workspace');
  const { user } = useAuth();
  const navigate = useNavigate();
  useEffect(() => {
    api.projects({ limit: 3, offset: 0 }).then(setProjects).catch(() => setProjects([]));
    api.workspaces().then((workspaces) => setWorkspaceName(workspaces[0]?.name || 'Your workspace')).catch(() => setWorkspaceName('Your workspace'));
  }, []);
  const displayName = user?.full_name || 'there';
  const initials = displayName.split(/\s+/).map((part) => part[0]).join('').slice(0, 2).toUpperCase();
  return <div className="app-shell">
    <aside className={`sidebar ${sidebarOpen ? 'sidebar-open' : ''}`}>
      <div className="brand"><span className="brand-mark"><Sparkles size={16} /></span><span>Zral<span className="brand-dot">.</span>ai</span></div>
      <button className="new-project" onClick={() => navigate('/projects')}><Plus size={17} /> New project</button>
      <nav className="nav-list"><NavItem icon={LayoutDashboard} label="Overview" active /><NavItem icon={FolderKanban} label="My projects" onClick={() => navigate('/projects')} /><NavItem icon={Sparkles} label="Agent centre" /><NavItem icon={FileText} label="Documents" /><NavItem icon={Users} label="Team" /></nav>
      <div className="sidebar-bottom"><div className="workspace-label">WORKSPACE</div><div className="workspace-card"><div className="workspace-avatar">{workspaceName.slice(0, 1).toUpperCase()}</div><div><strong>{workspaceName}</strong><span>Workspace</span></div><ChevronDown size={15} /></div><NavItem icon={Settings} label="Settings" /><NavItem icon={CircleHelp} label="Help centre" /><div className="user-card"><div className="user-avatar">{initials}</div><div><strong>{displayName}</strong><span>Authenticated user</span></div><MoreDots /></div></div>
    </aside>
    {sidebarOpen && <button className="mobile-overlay" aria-label="Close navigation" onClick={() => setSidebarOpen(false)} />}
    <main className="main-content">
      <header className="topbar"><button className="mobile-menu" aria-label="Open navigation" onClick={() => setSidebarOpen(true)}><Menu size={20} /></button><div className="breadcrumbs"><span>Workspace</span><span>/</span><strong>Overview</strong></div><div className="top-actions"><div className="search"><Search size={16} /><span>Search anything</span><kbd>⌘ K</kbd></div><button className="icon-button" aria-label="Notifications"><Bell size={18} /><i /></button><div className="mini-avatar">AM</div></div></header>
      <div className="page-content">
        <section className="hero"><div><div className="eyebrow"><span className="pulse-dot" /> Engineering intelligence, at your fingertips</div><h1>Good morning, {displayName.split(/\s+/)[0]}<span className="heading-dot">.</span></h1><p>Turn your next big idea into an engineering plan your team can build with confidence.</p></div><div className="hero-art"><div className="orbit orbit-one" /><div className="orbit orbit-two" /><Sparkles size={30} /></div></section>
        <section className="section-heading"><div><h2>Engineering studios</h2><p>Specialized spaces for every stage of your product journey.</p></div><button className="text-button">View all studios <span>→</span></button></section>
        <div className="studio-grid">{studios.map((studio) => <StudioCard key={studio.title} studio={studio} />)}</div>
        <div className="dashboard-grid"><section className="panel projects-panel"><PanelHeading title="Project overview" action="View all projects" onAction={() => navigate('/projects')} />{projects.length === 0 ? <div className="dashboard-empty"><FolderKanban size={22} /><span>No projects yet. Create your first project to begin.</span><button className="text-button" onClick={() => navigate('/projects')}>Create project →</button></div> : <><div className="project-highlight"><div className="project-icon violet-bg"><FolderKanban size={19} /></div><div className="project-info"><div className="project-title"><strong>{projects[0].name}</strong><span className={`status-pill project-status status-${projects[0].status}`}>{projects[0].status}</span></div><p>{projects[0].description || 'No description yet.'}</p><div className="progress-row"><span>Project status</span><strong>{projects[0].status}</strong></div><div className="progress-track"><span style={{ width: projects[0].status === 'active' ? '68%' : '28%' }} /></div></div><MoreDots /></div><div className="project-list">{projects.slice(1).map((project, index) => <ProjectRow key={project.id} name={project.name} detail={`${project.project_type} · ${project.status}`} progress={index === 0 ? 42 : 24} color={index === 0 ? 'blue' : 'cyan'} onClick={() => navigate(`/projects/${project.id}`)} />)}</div></>}</section><section className="panel agents-panel"><PanelHeading title="AI agent status" action="Agent centre" /><div className="agent-summary"><div className="agent-orb"><Sparkles size={22} /></div><div><strong>All systems operational</strong><p>10 specialized agents ready</p></div><span className="online-dot" /></div><div className="agent-bars"><AgentBar name="Requirements analyst" load="Working" width="72%" color="violet" /><AgentBar name="Architecture advisor" load="Ready" width="100%" color="blue" /><AgentBar name="Security reviewer" load="Ready" width="100%" color="cyan" /></div></section></div>
        <section className="panel activity-panel"><PanelHeading title="Recent projects" action="View all projects" onAction={() => navigate('/projects')} /><div className="activity-list">{projects.length === 0 ? <div className="dashboard-empty"><FolderKanban size={22} /><span>No project activity yet.</span></div> : projects.slice(0, 3).map((project, index) => <div className="activity-row" key={project.id}><div className={`activity-icon ${index % 2 === 0 ? 'violet' : 'blue'}-bg`}><FolderKanban size={17} /></div><div className="activity-text"><strong>{project.name}</strong><span>{project.status} · {project.project_type}</span></div><time>{new Date(project.updated_at).toLocaleDateString()}</time><MoreDots /></div>)}</div></section>
      </div>
    </main>
  </div>;
}
function NavItem({ icon: Icon, label, active = false, onClick }: { icon: LucideIcon; label: string; active?: boolean; onClick?: () => void }) { return <button className={`nav-item ${active ? 'active' : ''}`} onClick={onClick}><Icon size={18} /><span>{label}</span>{label === 'Agent centre' && <span className="nav-count">10</span>}</button>; }
function MoreDots() { return <button className="more-button" aria-label="More options"><span /><span /><span /></button>; }
function PanelHeading({ title, action, onAction }: { title: string; action: string; onAction?: () => void }) { return <div className="panel-heading"><h2>{title}</h2><button className="panel-action" onClick={onAction}>{action} <span>→</span></button></div>; }
function StudioCard({ studio }: { studio: Studio }) { return <button className="studio-card"><div className={`studio-icon ${studio.color}-bg`}>{studio.icon}</div><div className="studio-card-copy"><strong>{studio.title}</strong><p>{studio.description}</p></div>{studio.badge ? <span className="soon-badge">{studio.badge}</span> : <span className="card-arrow">↗</span>}</button>; }
function ProjectRow({ name, detail, progress, color, onClick }: { name: string; detail: string; progress: number; color: string; onClick?: () => void }) { return <button className="project-row project-row-button" onClick={onClick}><div className={`project-small-icon ${color}-bg`}><FolderKanban size={15} /></div><div className="project-row-info"><strong>{name}</strong><span>{detail}</span></div><div className="row-progress"><div className="progress-track"><span className={color} style={{ width: `${progress}%` }} /></div><b>{progress}%</b></div></button>; }
function AgentBar({ name, load, width, color }: { name: string; load: string; width: string; color: string }) { return <div className="agent-bar"><div><span>{name}</span><b className={load === 'Working' ? 'working' : ''}>{load}</b></div><div className="progress-track"><span className={color} style={{ width }} /></div></div>; }

export default function App() {
  return <Routes>
    <Route path="/login" element={<Login />} />
    <Route path="/register" element={<Register />} />
    <Route path="/workspaces" element={<ProtectedRoute><Workspaces /></ProtectedRoute>} />
    <Route path="/projects" element={<ProtectedRoute><Projects /></ProtectedRoute>} />
    <Route path="/projects/:projectId" element={<ProtectedRoute><ProjectDetails /></ProtectedRoute>} />
    <Route path="/projects/:projectId/requirements" element={<ProtectedRoute><RequirementsStudio /></ProtectedRoute>} />
    <Route path="/projects/:projectId/architecture" element={<ProtectedRoute><ArchitectureStudio /></ProtectedRoute>} />
    <Route path="/projects/:projectId/architecture/:architectureId" element={<ProtectedRoute><ArchitectureStudio /></ProtectedRoute>} />
    <Route path="/projects/:projectId/uiux" element={<ProtectedRoute><UIUXStudio /></ProtectedRoute>} />
    <Route path="/projects/:projectId/diagrams/:diagramId" element={<ProtectedRoute><UMLStudio /></ProtectedRoute>} />
    <Route path="/" element={<ProtectedRoute><Dashboard /></ProtectedRoute>} />
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes>;
}
