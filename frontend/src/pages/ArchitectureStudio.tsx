import { durableStage } from '../stageConfig';
import { useEffect, useState } from 'react';
import { AlertTriangle, ArrowLeft, Boxes, CheckCircle2, ChevronRight, Clock3, Code2, Database, GitBranch, Layers3, Link2, LoaderCircle, Network, RefreshCw, ShieldCheck, Sparkles, TriangleAlert } from 'lucide-react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api, ApiError, type ArchitectureComponent, type ArchitectureGenerationResponse, type ArchitectureRecord, type ArchitectureSpecification, type ArchitectureStatement, type Diagram, type Project, type Requirement } from '../services/api';
import ConsistencyDashboard from '../features/consistency/ConsistencyDashboard';

type Tab = 'overview' | 'components' | 'interfaces' | 'dependencies' | 'flows' | 'decisions' | 'risks' | 'assumptions' | 'requirements';
const tabs: { id: Tab; label: string }[] = [
  { id: 'overview', label: 'Overview' }, { id: 'components', label: 'Components' }, { id: 'interfaces', label: 'Interfaces' },
  { id: 'dependencies', label: 'Dependencies' }, { id: 'flows', label: 'Data flows' }, { id: 'decisions', label: 'Decisions' },
  { id: 'risks', label: 'Risks' }, { id: 'assumptions', label: 'Assumptions' }, { id: 'requirements', label: 'Linked requirements' },
];

export default function ArchitectureStudio() {
  const { projectId, architectureId } = useParams();
  const navigate = useNavigate();
  const [project, setProject] = useState<Project | null>(null);
  const [architectures, setArchitectures] = useState<ArchitectureRecord[]>([]);
  const [architecture, setArchitecture] = useState<ArchitectureRecord | null>(null);
  const [diagrams, setDiagrams] = useState<Diagram[]>([]);
  const [requirements, setRequirements] = useState<Requirement[]>([]);
  const [selectedDiagram, setSelectedDiagram] = useState<Diagram | null>(null);
  const [tab, setTab] = useState<Tab>('overview');
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState('');
  const [generationMessage, setGenerationMessage] = useState('');

  async function load() {
    if (!projectId) return;
    setLoading(true); setError('');
    try {
      const [loadedProject, loadedArchitectures, loadedDiagrams, loadedRequirements] = await Promise.all([
        api.project(projectId), api.architectures(projectId), api.diagrams(projectId), api.requirements(projectId),
      ]);
      setProject(loadedProject); setArchitectures(loadedArchitectures); setDiagrams(loadedDiagrams); setRequirements(loadedRequirements);
      const latestArchitecture = loadedArchitectures.reduce<ArchitectureRecord | undefined>(
        (best, item) => (!best || item.version > best.version ? item : best),
        undefined,
      );
      if (!architectureId && latestArchitecture) navigate(`/projects/${projectId}/architecture/${latestArchitecture.id}`, { replace: true });
    } catch (caught) { setError(toArchitectureError(caught)); }
    finally { setLoading(false); }
  }

  useEffect(() => { void load(); }, [projectId]);
  useEffect(() => {
    if (!architectureId) { setArchitecture(null); return; }
    setDetailLoading(true); setError('');
    api.architecture(architectureId).then(setArchitecture).catch((caught) => setError(toArchitectureError(caught))).finally(() => setDetailLoading(false));
  }, [architectureId]);

  const canGenerate = project?.workspace_role === 'owner' || project?.workspace_role === 'admin' || project?.workspace_role === 'editor';
  const approvedRequirements = requirements.filter((item) => item.status === 'approved');

  async function generate() {
    if (!projectId || generating) return;
    if (!canGenerate) { setError('Viewers can inspect architectures but cannot generate them.'); return; }
    if (approvedRequirements.length === 0) { setGenerationMessage('Architecture generation requires at least one approved requirement. Review and approve requirements first.'); return; }
    setGenerating(true); setError(''); setGenerationMessage('Architecture generation is running against the approved requirement set.');
    try {
      const result: ArchitectureGenerationResponse = await api.generateArchitecture({ project_id: projectId, architecture_name: 'System Architecture' });
      const refreshed = await api.architectures(projectId);
      setArchitectures(refreshed); setGenerationMessage('Architecture generated as a draft. Human review is still required.');
      navigate(`/projects/${projectId}/architecture/${result.architecture_id}`);
    } catch (caught) { setGenerationMessage(''); setError(toArchitectureError(caught)); }
    finally { setGenerating(false); }
  }

  async function openDiagram(diagram: Diagram | null) {
    if (!diagram) { setSelectedDiagram(null); return; }
    try { setSelectedDiagram(await api.diagram(diagram.id)); }
    catch (caught) { setError(toArchitectureError(caught)); }
  }

  async function reviewCurrent(nextStatus: ArchitectureRecord['status']) {
    if (!architecture) return;
    setError('');
    try {
      const updated = await api.reviewArchitecture(architecture.id, { status: nextStatus });
      setArchitecture(updated);
      setArchitectures((current) => current.map((a) => (a.id === updated.id ? updated : a)));
      setGenerationMessage(`Architecture marked as ${nextStatus.replace('_', ' ')}.`);
    } catch (caught) {
      setError(toArchitectureError(caught));
    }
  }

  async function generateDiagram(diagramType: 'use_case' | 'class' | 'sequence' | 'activity' | 'component' | 'deployment', title: string) {
    if (!projectId || !architecture) return;
    setError('');
    try {
      const created = await api.generateDiagram({
        project_id: projectId,
        architecture_id: architecture.id,
        diagram_type: diagramType,
        title: title.trim() || `${diagramType.replace('_', ' ')} diagram`,
      });
      const refreshed = await api.diagrams(projectId);
      setDiagrams(refreshed);
      const match = refreshed.find((d) => d.id === created.diagram_id) ?? null;
      setSelectedDiagram(match);
      setGenerationMessage(`Generated ${diagramType.replace('_', ' ')} diagram via Gemini.`);
    } catch (caught) {
      setError(toArchitectureError(caught));
    }
  }

  if (loading) return <Shell><LoadingState label="Loading Architecture Studio..." /></Shell>;
  if (!project) return <Shell><UnavailableState message={error || 'This project could not be found.'} /></Shell>;
  return <Shell>
    <main className="workspace-main architecture-main">
      <Link className="back-link" to={`/projects/${project.id}`}><ArrowLeft size={15} /> Back to project</Link>
      <section className="architecture-header">
        <div><div className="eyebrow"><span className="pulse-dot" /> Architecture Studio</div><h1>{project.name}</h1><p>{project.description || 'No project description yet.'}</p><div className="detail-meta"><span className={`project-status status-${project.status}`}>{project.status}</span><span>Human approval required</span></div></div>
        <div className="architecture-header-actions"><button className="secondary-button" onClick={() => void load()} disabled={loading}><RefreshCw size={14} /> Refresh</button><button className="primary-button compact" onClick={() => void generate()} disabled={durableStage || generating || !canGenerate}><Sparkles size={15} />{generating ? 'Generating...' : 'Generate architecture'}</button></div>
      </section>
      {generationMessage && <p className="architecture-notice"><CheckCircle2 size={15} /> {generationMessage}</p>}
      {error && <p className="form-error architecture-error"><AlertTriangle size={15} /> {error}</p>}
      {!canGenerate && <p className="architecture-notice"><ShieldCheck size={15} /> Viewer access is read-only. Architecture generation is restricted by the backend to owners, admins, and editors.</p>}
      {approvedRequirements.length === 0 && <section className="architecture-empty-requirements"><TriangleAlert size={18} /><div><strong>Approved requirements are required</strong><p>Generate an architecture only after stakeholder-approved requirements exist for this project.</p><Link to={`/projects/${project.id}/requirements`}>Open Requirements Studio <ChevronRight size={14} /></Link></div></section>}
      <ConsistencyDashboard projectId={project.id} architectureId={architecture?.id} canValidate={Boolean(canGenerate)} diagrams={diagrams} requirements={requirements} />
      <div className="architecture-layout">
        <section>
          {architecture ? <>
            <ArchitectureSummary architecture={architecture} canReview={Boolean(canGenerate)} onReview={(next) => void reviewCurrent(next)} />
            <div className="architecture-tabs" role="tablist" aria-label="Architecture sections">{tabs.map((item) => <button key={item.id} role="tab" aria-selected={tab === item.id} className={tab === item.id ? 'active' : ''} onClick={() => setTab(item.id)}>{item.label}</button>)}</div>
            {detailLoading ? <LoadingState label="Loading architecture details..." /> : <ArchitectureTab architecture={architecture} tab={tab} requirements={requirements} />}
          </> : <EmptyArchitecture />}
        </section>
        <aside className="architecture-sidebar"><VersionList architectures={architectures} selectedId={architecture?.id} onSelect={(id) => navigate(`/projects/${project.id}/architecture/${id}`)} /><DiagramPanel diagrams={diagrams} selected={selectedDiagram} canGenerate={Boolean(!durableStage && canGenerate && architecture)} onSelect={(diagram) => void openDiagram(diagram)} onGenerate={generateDiagram} /></aside>
      </div>
    </main>
  </Shell>;
}

function ArchitectureSummary({ architecture, canReview, onReview }: { architecture: ArchitectureRecord; canReview: boolean; onReview: (status: ArchitectureRecord['status']) => void }) {
  const spec = specificationOf(architecture);
  const dependencies = spec.components?.reduce((total, component) => total + (component.dependencies?.length || 0), 0) || 0;
  const linked = spec.requirement_traceability?.length || 0;
  const stats = [{ label: 'Status', value: architecture.status }, { label: 'Version', value: `v${architecture.version}` }, { label: 'Components', value: String(spec.components?.length || architecture.components?.length || 0) }, { label: 'Dependencies', value: String(dependencies) }, { label: 'Linked requirements', value: String(linked) }, { label: 'Created', value: formatDate(architecture.created_at) }];
  return <section className="architecture-summary"><div className="architecture-summary-title"><div><div className="eyebrow"><Layers3 size={14} /> Saved architecture</div><h2>{architecture.name}</h2><p>{architecture.description || 'No architecture summary available.'}</p></div><div style={{ display: 'flex', gap: 6, alignItems: 'center', flexWrap: 'wrap', justifyContent: 'flex-end' }}><span className={`architecture-status status-${architecture.status}`}>{architecture.status.replace('_', ' ')}</span>{canReview && architecture.status !== 'approved' && <button className="approve-button" style={{ padding: '5px 9px' }} onClick={() => onReview('approved')}>Approve</button>}{canReview && architecture.status !== 'rejected' && <button className="reject-button" style={{ padding: '5px 9px' }} onClick={() => onReview('rejected')}>Reject</button>}</div></div><div className="architecture-stats">{stats.map((stat) => <div key={stat.label}><span>{stat.label}</span><strong>{stat.value}</strong></div>)}</div></section>;
}

function ArchitectureTab({ architecture, tab, requirements }: { architecture: ArchitectureRecord; tab: Tab; requirements: Requirement[] }) {
  const spec = specificationOf(architecture);
  if (tab === 'overview') return <Overview spec={spec} architecture={architecture} />;
  if (tab === 'components') return <ItemGrid title="System components" items={spec.components || architecture.components || []} render={(item) => <ComponentCard component={item as ArchitectureComponent} />} />;
  if (tab === 'interfaces') return <ItemGrid title="Interfaces" items={spec.interfaces || []} render={(item) => <StructuredCard item={item} />} />;
  if (tab === 'dependencies') return <DependencyList components={spec.components || architecture.components || []} />;
  if (tab === 'flows') return <ItemGrid title="Data flows" items={spec.data_flows || []} render={(item) => <StructuredCard item={item} />} />;
  if (tab === 'decisions') return <DecisionSection spec={spec} />;
  if (tab === 'risks') return <StatementList title="Technical risks" items={spec.technical_risks || []} empty="No technical risks were recorded." />;
  if (tab === 'assumptions') return <StatementList title="Assumptions" items={spec.assumptions || []} empty="No assumptions were recorded." />;
  return <RequirementList spec={spec} requirements={requirements} />;
}

function Overview({ spec, architecture }: { spec: ArchitectureSpecification; architecture: ArchitectureRecord }) {
  return <div className="architecture-overview-grid"><InfoCard icon={<Network size={17} />} title="Pattern" value={spec.architecture_pattern || architecture.architecture_type} detail={spec.pattern_rationale} /><InfoCard icon={<Code2 size={17} />} title="Frontend" value={stringValue(spec.frontend?.approach) || 'Not specified'} detail={technologyNames(spec.frontend?.technologies)} /><InfoCard icon={<Database size={17} />} title="Backend & data" value={stringValue(spec.backend?.approach) || 'Not specified'} detail={`${stringValue(spec.database?.approach) || 'Database not specified'} · ${technologyNames(spec.database?.technologies)}`} /><section className="panel architecture-summary-panel"><div className="panel-heading"><div><h2>Architecture summary</h2><p>Structured output from the architecture agent</p></div><Boxes size={17} /></div><p className="architecture-copy">{spec.summary || architecture.description || 'No summary available.'}</p></section></div>;
}

function InfoCard({ icon, title, value, detail }: { icon: React.ReactNode; title: string; value: string; detail?: string }) { return <section className="panel architecture-info-card"><div className="architecture-info-icon">{icon}</div><span>{title}</span><strong>{value}</strong><p>{detail || 'No additional detail recorded.'}</p></section>; }
function ComponentCard({ component }: { component: ArchitectureComponent }) { return <article className="architecture-item-card"><div className="architecture-item-top"><span className="architecture-code">{component.identifier || 'component'}</span><span className="architecture-kind">{component.type || component.component_type || 'subsystem'}</span></div><h3>{component.name}</h3><p>{component.description || 'No description recorded.'}</p><div className="architecture-responsibility"><strong>Responsibility</strong><span>{component.responsibility}</span></div>{component.dependencies?.length ? <div className="architecture-tags"><span>Depends on</span>{component.dependencies.map((dependency) => <b key={dependency}>{dependency}</b>)}</div> : null}</article>; }
function StructuredCard({ item }: { item: Record<string, unknown> }) { return <article className="architecture-item-card"><h3>{stringValue(item.name || item.identifier || 'Architecture item')}</h3><p>{stringValue(item.description || item.data_description || item.rationale || 'No description recorded.')}</p><div className="structured-fields">{Object.entries(item).filter(([key]) => !['name', 'identifier', 'description', 'data_description', 'rationale'].includes(key)).map(([key, value]) => <div key={key}><strong>{key.replace(/_/g, ' ')}</strong><span>{Array.isArray(value) ? value.join(', ') : stringValue(value)}</span></div>)}</div></article>; }
function ItemGrid({ title, items, render }: { title: string; items: unknown[]; render: (item: Record<string, unknown>) => React.ReactNode }) { return <section className="architecture-tab-section"><div className="detail-section-heading"><div><h2>{title}</h2><p>{items.length} recorded</p></div></div>{items.length ? <div className="architecture-item-grid">{items.map((item, index) => <div key={String((item as Record<string, unknown>).identifier || index)}>{render(item as Record<string, unknown>)}</div>)}</div> : <EmptySection label={`No ${title.toLowerCase()} were recorded.`} />}</section>; }
function DependencyList({ components }: { components: ArchitectureComponent[] }) { const entries = components.flatMap((component) => (component.dependencies || []).map((dependency) => ({ source: component.identifier || component.name, target: dependency }))); return <section className="architecture-tab-section"><div className="detail-section-heading"><div><h2>Component dependencies</h2><p>{entries.length} recorded</p></div></div>{entries.length ? <div className="dependency-list">{entries.map((entry) => <div className="dependency-row" key={`${entry.source}-${entry.target}`}><span>{entry.source}</span><GitBranch size={15} /><span>{entry.target}</span></div>)}</div> : <EmptySection label="No component dependencies were recorded." />}</section>; }
function DecisionSection({ spec }: { spec: ArchitectureSpecification }) { const decisions = [...(spec.unresolved_decisions || []), ...(spec.integrations || []).filter((item) => item.classification === 'decision_required')]; return <section className="architecture-tab-section"><div className="detail-section-heading"><div><h2>Architecture decisions</h2><p>Recommendations and decisions requiring stakeholder confirmation</p></div></div><div className="decision-callout"><TriangleAlert size={16} /><span>AI recommendations are advisory. Stakeholders must confirm unresolved decisions before implementation.</span></div><StatementList title="Unresolved decisions" items={decisions} empty="No unresolved decisions were recorded." /></section>; }
function StatementList({ title, items, empty }: { title: string; items: ArchitectureStatement[]; empty: string }) { return <section className="architecture-tab-section"><div className="detail-section-heading"><div><h2>{title}</h2><p>{items.length} recorded</p></div></div>{items.length ? <div className="statement-list">{items.map((item, index) => <article key={`${item.statement}-${index}`}><span className={`statement-classification classification-${item.classification}`}>{item.classification.replace(/_/g, ' ')}</span><p>{item.statement}</p></article>)}</div> : <EmptySection label={empty} />}</section>; }
function RequirementList({ spec, requirements }: { spec: ArchitectureSpecification; requirements: Requirement[] }) { const linked = new Map((spec.requirement_traceability || []).map((item) => [item.requirement_id, item])); const items = requirements.filter((item) => linked.has(item.id)); return <section className="architecture-tab-section"><div className="detail-section-heading"><div><h2>Linked requirements</h2><p>{items.length} of {requirements.length} project requirements are traceable in this architecture.</p></div></div>{items.length ? <div className="linked-requirements">{items.map((item) => <article key={item.id}><div><span className="architecture-code">{item.requirement_code}</span><strong>{item.title}</strong><p>{item.description}</p></div><span className="review-status review-approved">approved</span><small>{linked.get(item.id)?.rationale}</small></article>)}</div> : <EmptySection label="No linked requirements were recorded." />}</section>; }
function VersionList({ architectures, selectedId, onSelect }: { architectures: ArchitectureRecord[]; selectedId?: string; onSelect: (id: string) => void }) { return <section className="panel architecture-side-panel"><div className="panel-heading"><div><h2>Architecture versions</h2><p>Saved design drafts and reviews</p></div><Clock3 size={17} /></div>{architectures.length ? <div className="architecture-version-list">{architectures.map((item) => <button key={item.id} className={item.id === selectedId ? 'selected' : ''} onClick={() => onSelect(item.id)}><span className="version-number">v{item.version}</span><span><strong>{item.name}</strong><small>{item.status.replace('_', ' ')} · {formatDate(item.created_at)}</small></span><ChevronRight size={15} /></button>)}</div> : <div className="sidebar-empty">No architecture versions yet.</div>}</section>; }
function DiagramPanel({ diagrams, selected, canGenerate, onSelect, onGenerate }: { diagrams: Diagram[]; selected: Diagram | null; canGenerate: boolean; onSelect: (diagram: Diagram | null) => void; onGenerate: (type: 'use_case' | 'class' | 'sequence' | 'activity' | 'component' | 'deployment', title: string) => Promise<void> }) {
  const [type, setType] = useState<'use_case' | 'class' | 'sequence' | 'activity' | 'component' | 'deployment'>('component');
  const [title, setTitle] = useState('');
  const [busy, setBusy] = useState(false);
  async function handleGenerate() {
    setBusy(true);
    try { await onGenerate(type, title); setTitle(''); } finally { setBusy(false); }
  }
  return <section className="panel architecture-side-panel"><div className="panel-heading"><div><h2>UML diagrams</h2><p>Structured diagram records</p></div><Link2 size={17} /></div>{canGenerate && !selected && <div style={{ display: 'grid', gap: 6, marginBottom: 12 }}><select value={type} onChange={(e) => setType(e.target.value as typeof type)} style={{ width: '100%', border: '1px solid #243654', borderRadius: 6, background: '#091525', color: '#ecf2ff', padding: '7px 8px', fontSize: 10 }}><option value="component">Component diagram</option><option value="use_case">Use case diagram</option><option value="class">Class diagram</option><option value="sequence">Sequence diagram</option><option value="activity">Activity diagram</option><option value="deployment">Deployment diagram</option></select><input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Diagram title (optional)" style={{ width: '100%', border: '1px solid #243654', borderRadius: 6, background: '#091525', color: '#ecf2ff', padding: '7px 8px', fontSize: 10 }} /><button className="primary-button compact" style={{ height: 32, fontSize: 10, justifyContent: 'center' }} disabled={busy} onClick={() => void handleGenerate()}><Sparkles size={13} /> {busy ? 'Generating...' : 'Generate UML'}</button></div>}{selected ? <DiagramDetail diagram={selected} onBack={() => onSelect(null)} /> : diagrams.length ? <div className="diagram-list">{diagrams.map((diagram) => <button key={diagram.id} onClick={() => onSelect(diagram)}><span className="diagram-icon"><GitBranch size={15} /></span><span><strong>{diagram.name}</strong><small>{diagram.diagram_type.replace('_', ' ')} · {diagram.status}</small></span><ChevronRight size={14} /></button>)}</div> : <div className="sidebar-empty">No UML diagrams are available for this project.</div>}</section>;
}
function DiagramDetail({ diagram, onBack }: { diagram: Diagram; onBack: () => void }) { return <div className="diagram-detail"><button className="back-link" onClick={onBack}>← Back to diagrams</button><span className="architecture-code">{diagram.diagram_type.replace('_', ' ')}</span><h3>{diagram.name}</h3><p>{diagram.description || 'No description recorded.'}</p><div className="diagram-meta"><span>Status</span><strong>{diagram.status}</strong><span>Version</span><strong>v{diagram.version}</strong></div><pre>{diagram.mermaid_source || JSON.stringify(diagram.specification || {}, null, 2)}</pre><Link className="primary-button compact uml-open-link" to={`/projects/${diagram.project_id}/diagrams/${diagram.id}`}>Open interactive editor <span>→</span></Link></div>; }
function EmptyArchitecture() { return <section className="empty-state architecture-empty"><Layers3 size={25} /><h2>No architecture selected</h2><p>Generate an architecture after requirements have been approved, or select a saved version.</p></section>; }
function EmptySection({ label }: { label: string }) { return <div className="empty-state compact-empty"><Boxes size={21} /><p>{label}</p></div>; }
function LoadingState({ label }: { label: string }) { return <div className="empty-state project-loading"><div className="loading-orb"><LoaderCircle className="spin" size={19} /></div><p>{label}</p></div>; }
function UnavailableState({ message }: { message: string }) { return <div className="empty-state project-loading"><Layers3 size={28} /><h2>Architecture Studio unavailable</h2><p>{message}</p><Link className="primary-button compact empty-action" to="/projects">Back to projects</Link></div>; }
function Shell({ children }: { children: React.ReactNode }) { return <div className="workspace-page"><header className="workspace-topbar"><Link className="brand brand-link" to="/"><span className="brand-mark"><Sparkles size={16} /></span><span>Zral<span className="brand-dot">.</span>ai</span></Link><Link className="workspace-user workspace-link" to="/projects">All projects</Link></header>{children}</div>; }
function specificationOf(architecture: ArchitectureRecord): ArchitectureSpecification { const raw = architecture.specification as Partial<ArchitectureSpecification>; return { architecture_name: stringValue(raw.architecture_name || architecture.name), summary: stringValue(raw.summary || architecture.description), architecture_pattern: stringValue(raw.architecture_pattern || architecture.architecture_type), pattern_rationale: stringValue(raw.pattern_rationale), frontend: raw.frontend || {}, backend: raw.backend || {}, database: raw.database || {}, system_actors: raw.system_actors || [], functional_requirements_analysis: raw.functional_requirements_analysis || [], non_functional_requirements_analysis: raw.non_functional_requirements_analysis || [], integrations: raw.integrations || [], components: raw.components || architecture.components || [], interfaces: raw.interfaces || [], data_flows: raw.data_flows || [], security_design: raw.security_design || [], scalability_design: raw.scalability_design || [], deployment_design: raw.deployment_design || {}, assumptions: raw.assumptions || [], technical_risks: raw.technical_risks || [], unresolved_decisions: raw.unresolved_decisions || [], requirement_traceability: raw.requirement_traceability || [] }; }
function technologyNames(value: unknown) { return Array.isArray(value) && value.length ? value.map((item) => typeof item === 'object' && item && 'name' in item ? String(item.name) : String(item)).join(', ') : 'No technologies recorded.'; }
function stringValue(value: unknown) { return typeof value === 'string' ? value : value == null ? '' : JSON.stringify(value); }
function formatDate(value: string) { return value ? new Date(value).toLocaleDateString() : '—'; }
function toArchitectureError(caught: unknown) { if (!(caught instanceof ApiError)) return 'Unable to load the Architecture Studio.'; if (caught.status === 401) return 'Your session has expired. Sign in again to continue.'; if (caught.status === 403) return 'You are not authorized to access this project architecture.'; if (caught.status === 404) return 'The project architecture could not be found.'; if (caught.status === 422) return typeof caught.detail === 'string' ? caught.detail : 'Architecture generation requires approved requirements and valid structured output.'; if (caught.status === 429) return 'The AI provider quota or rate limit has been reached. Try again later.'; if (caught.status === 504) return 'The AI provider timed out. Try again later.'; if (caught.status === 503) return 'Architecture generation is unavailable because the AI provider is not configured or reachable.'; if (caught.status >= 500) return 'The architecture service could not complete the request.'; return caught.message || 'The architecture request failed.'; }
