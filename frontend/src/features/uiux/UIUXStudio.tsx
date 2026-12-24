import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { ArrowLeft, ArrowRight, CheckCircle2, Clock3, FileText, GitBranch, Layers3, LayoutDashboard, LayoutTemplate, LoaderCircle, Palette, PencilRuler, RefreshCw, ShieldCheck, Sparkles, Users, Code2, Search } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import DesignSystemPanel from './DesignSystemPanel';
import FlowDesigner from './FlowDesigner';
import ScreenGallery from './ScreenGallery';
import ScreenInspector from './ScreenInspector';
import VersionHistory from './VersionHistory';
import VisualScreenDesigner from './VisualScreenDesigner';
import RoadmapFeaturePanel from './RoadmapFeaturePanel';
import { canGenerateUIUX, formatUIUXError, platformLabel, screenCounts, uiuxStudioSections, type UIUXStudioSection } from './viewModel';
import { api, ApiError, type AgentRun, type ArchitectureRecord, type DesignSystem, type Project, type Requirement, type ScreenDesign, type UIUXGenerationResponse, type UIUXValidationResult } from '../../services/api';
import './uiux.css';

type StudioData = {
  project: Project;
  requirements: Requirement[];
  screens: ScreenDesign[];
  architectures: ArchitectureRecord[];
  designSystem: DesignSystem | null;
  runs: AgentRun[];
};

type StudioSection = UIUXStudioSection;
const sectionIcons = {
  overview: LayoutDashboard,
  discovery: Search,
  screens: LayoutTemplate,
  designer: PencilRuler,
  generation: Sparkles,
  'design-system': Palette,
  flows: GitBranch,
  validation: ShieldCheck,
  collaboration: Users,
  handoff: Code2,
  versions: Clock3,
};

export default function UIUXStudio() {
  const { projectId } = useParams();
  const [data, setData] = useState<StudioData | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [retry, setRetry] = useState(0);
  const [section, setSection] = useState<StudioSection>('overview');
  const [selectedScreenId, setSelectedScreenId] = useState('');
  const [targetPlatform, setTargetPlatform] = useState<'web' | 'mobile' | 'both'>('web');
  const [architectureId, setArchitectureId] = useState('');
  const [useDesignSystem, setUseDesignSystem] = useState(true);
  const [preferences, setPreferences] = useState('');
  const [instructions, setInstructions] = useState('');
  const [generating, setGenerating] = useState(false);
  const [generationError, setGenerationError] = useState('');
  const [refreshError, setRefreshError] = useState('');
  const [generationResult, setGenerationResult] = useState<UIUXGenerationResponse | null>(null);
  const generationController = useRef<AbortController | null>(null);
  const selectedScreen = data?.screens.find((screen) => screen.id === selectedScreenId) ?? data?.screens[0] ?? null;
  const approvedRequirements = useMemo(
    () => data?.requirements.filter((requirement) => requirement.status === 'approved') ?? [],
    [data?.requirements],
  );
  const latestGeneration = useMemo(
    () => data?.runs.filter((run) => run.agent_type === 'uiux_generation')
      .sort((left, right) => right.created_at.localeCompare(left.created_at))[0] ?? null,
    [data?.runs],
  );

  const loadStudio = useCallback(async (signal: AbortSignal): Promise<StudioData> => {
    if (!projectId) throw new Error('Project ID is missing from the route.');
    const [project, requirements, screens, architectures, runs, designSystem] = await Promise.all([
      api.project(projectId, signal),
      api.requirements(projectId, signal),
      api.screenDesigns(projectId, signal),
      api.architectures(projectId, signal),
      api.agentRuns(projectId, signal),
      api.designSystem(projectId, signal).catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 404) return null;
        throw error;
      }),
    ]);
    return { project, requirements, screens, architectures, runs, designSystem };
  }, [projectId]);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setLoadError('');
    setData(null);
    setGenerating(false);
    setGenerationError('');
    setRefreshError('');
    setGenerationResult(null);
    setSelectedScreenId('');
    void loadStudio(controller.signal).then((loaded) => {
      if (controller.signal.aborted) return;
      setData(loaded);
      setSelectedScreenId(loaded.screens[0]?.id ?? '');
      setArchitectureId((current) => loaded.architectures.some((architecture) => architecture.id === current)
        ? current
        : loaded.architectures.find((architecture) => architecture.status === 'approved')?.id ?? loaded.architectures[0]?.id ?? '');
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setLoadError(formatUIUXError(error, 'Unable to load the UI/UX Studio.'));
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false);
    });
    return () => {
      controller.abort();
      generationController.current?.abort();
    };
  }, [loadStudio, retry]);

  const canEdit = data?.project.workspace_role === 'owner'
    || data?.project.workspace_role === 'admin'
    || data?.project.workspace_role === 'editor';
  const canStartGeneration = canGenerateUIUX(data?.project.workspace_role, approvedRequirements.length, generating);

  async function generate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!projectId || !canEdit || generating) return;
    if (approvedRequirements.length === 0) {
      setGenerationError('There are no approved requirements available. Approve at least one requirement before generating screen designs.');
      return;
    }
    const controller = new AbortController();
    generationController.current = controller;
    setGenerating(true);
    setGenerationError('');
    setRefreshError('');
    setGenerationResult(null);
    try {
      const result = await api.generateUIUX({
        project_id: projectId,
        target_platform: targetPlatform,
        architecture_id: architectureId || null,
        design_system_id: useDesignSystem ? data?.designSystem?.id ?? null : null,
        design_preferences: preferences.split(',').map((item) => item.trim()).filter(Boolean),
        generation_instructions: instructions.trim() || null,
      }, controller.signal);
      if (!isGenerationResponse(result)) throw new Error('The server returned an unexpected generation response.');
      setGenerationResult(result);
      try {
        const refreshed = await loadStudio(controller.signal);
        if (!controller.signal.aborted) {
          setData(refreshed);
          setSelectedScreenId((current) => refreshed.screens.some((screen) => screen.id === current)
            ? current
            : result.screens[0]?.id ?? refreshed.screens[0]?.id ?? '');
        }
      } catch (error: unknown) {
        if (!controller.signal.aborted) setRefreshError(`Generation completed, but the latest project data could not be refreshed. ${formatUIUXError(error, '')}`);
      }
    } catch (error: unknown) {
      if (!controller.signal.aborted) setGenerationError(formatUIUXError(error, 'UI/UX generation failed.'));
    } finally {
      if (!controller.signal.aborted) setGenerating(false);
      if (generationController.current === controller) generationController.current = null;
    }
  }

  if (loading) return <StudioShell><LoadingSkeleton /></StudioShell>;
  if (!data) return <StudioShell><main className="uiux-main">
    <Link className="uiux-back-link" to="/projects"><ArrowLeft size={15} /> All projects</Link>
    <section className="uiux-error-page" role="alert"><FileText size={28} /><h1>Studio unavailable</h1><p>{loadError || 'The project could not be loaded.'}</p><button className="uiux-button uiux-button-primary" onClick={() => setRetry((value) => value + 1)}><RefreshCw size={14} /> Try again</button></section>
  </main></StudioShell>;

  const selectedValidation = selectedScreen ? validationForScreen(selectedScreen, data.runs) : undefined;
  return <StudioShell>
    <main className="uiux-main">
      <Link className="uiux-back-link" to={`/projects/${data.project.id}`}><ArrowLeft size={15} /> Back to project</Link>
      <header className="uiux-project-header">
        <div className="uiux-project-mark"><Sparkles size={20} /></div>
        <div className="uiux-project-heading">
          <div className="uiux-eyebrow">UI/UX DESIGN STUDIO</div>
          <h1>{data.project.name}</h1>
          <p>{data.project.description || 'Screen specifications, design context and generation.'}</p>
        </div>
        <div className="uiux-project-context">
          <span className={`uiux-status uiux-status-${data.project.status}`}>{data.project.status}</span>
          <strong>{data.designSystem?.name ?? 'No design system'}</strong>
          <small>{data.screens.length} screens · {data.screens.filter((screen) => screen.status === 'draft').length} draft · {data.screens.filter((screen) => screen.status === 'approved').length} approved</small>
          <button type="button" className="uiux-refresh-button" aria-label="Refresh project data" disabled={generating} onClick={() => setRetry((value) => value + 1)}><RefreshCw size={13} /> Refresh</button>
        </div>
      </header>

      <nav className="uiux-studio-nav" aria-label="UI/UX Studio sections">
        {uiuxStudioSections.map(({ id, label }) => {
          const Icon = sectionIcons[id];
          return <button key={id} type="button" className={section === id ? 'is-active' : ''} aria-current={section === id ? 'page' : undefined} onClick={() => setSection(id)}>
          <Icon size={16} /><span>{label}</span>{id === 'screens' && <small>{data.screens.length}</small>}
          </button>;
        })}
      </nav>

      {section === 'overview' && <OverviewSection data={data} latestGeneration={latestGeneration} onNavigate={setSection} />}
      {section === 'screens' && <section className="uiux-page-panel">
        <div className="uiux-panel-heading"><div><span className="uiux-eyebrow">PROJECT SCREEN SPECS</span><h2>Screens</h2><p>Select a screen to inspect its structured design specification.</p></div><span className="uiux-count-chip">{data.screens.length} total</span></div>
        {loadError && <p className="uiux-error-inline" role="alert">{loadError}<button onClick={() => setRetry((value) => value + 1)}>Retry</button></p>}
        <div className="uiux-screen-workspace">
          <ScreenGallery screens={data.screens} selectedId={selectedScreen?.id ?? ''} onSelect={(screen) => setSelectedScreenId(screen.id)} />
          <ScreenInspector
            screen={selectedScreen}
            screens={data.screens}
            requirements={data.requirements}
            architectures={data.architectures}
            validation={selectedValidation}
            onOpenDesigner={selectedScreen ? () => setSection('designer') : undefined}
          />
        </div>
      </section>}
      {section === 'designer' && <VisualScreenDesigner
        projectId={data.project.id}
        screens={data.screens}
        selectedScreenId={selectedScreen?.id ?? ''}
        designSystem={data.designSystem}
        canEdit={Boolean(canEdit)}
        onSelectScreen={setSelectedScreenId}
        onScreenCreated={(created) => {
          setData((current) => current ? { ...current, screens: [...current.screens, created] } : current);
          setSelectedScreenId(created.id);
        }}
        onScreenSaved={(saved) => {
          setData((current) => current
            ? { ...current, screens: current.screens.map((item) => item.id === saved.id ? saved : item) }
            : current);
          setSelectedScreenId(saved.id);
        }}
      />}
      {section === 'generation' && <GenerationSection
        data={data}
        approvedCount={approvedRequirements.length}
        architectureId={architectureId}
        onArchitectureChange={setArchitectureId}
        platform={targetPlatform}
        onPlatformChange={setTargetPlatform}
        useDesignSystem={useDesignSystem}
        onDesignSystemChange={setUseDesignSystem}
        preferences={preferences}
        onPreferencesChange={setPreferences}
        instructions={instructions}
        onInstructionsChange={setInstructions}
        canEdit={Boolean(canEdit)}
        canGenerate={canStartGeneration}
        generating={generating}
        onGenerate={(event) => void generate(event)}
        error={generationError}
        refreshError={refreshError}
        result={generationResult}
        onOpenScreens={() => setSection('screens')}
      />}
      {section === 'design-system' && <DesignSystemPanel designSystem={data.designSystem} />}
      {section === 'flows' && <FlowDesigner projectId={data.project.id} screens={data.screens} requirements={data.requirements} canEdit={Boolean(canEdit)} />}
      {section === 'discovery' && <RoadmapFeaturePanel mode="discovery" projectId={data.project.id} projectName={data.project.name} screens={data.screens} requirements={data.requirements} designSystem={data.designSystem} canEdit={Boolean(canEdit)} />}
      {section === 'validation' && <RoadmapFeaturePanel mode="validation" projectId={data.project.id} projectName={data.project.name} screens={data.screens} requirements={data.requirements} designSystem={data.designSystem} canEdit={Boolean(canEdit)} />}
      {section === 'collaboration' && <RoadmapFeaturePanel mode="collaboration" projectId={data.project.id} projectName={data.project.name} screens={data.screens} requirements={data.requirements} designSystem={data.designSystem} canEdit={Boolean(canEdit)} />}
      {section === 'handoff' && <RoadmapFeaturePanel mode="handoff" projectId={data.project.id} projectName={data.project.name} screens={data.screens} requirements={data.requirements} designSystem={data.designSystem} canEdit={Boolean(canEdit)} />}
      {section === 'versions' && <VersionHistory screens={data.screens} designSystem={data.designSystem} />}
    </main>
  </StudioShell>;
}

function StudioShell({ children }: { children: React.ReactNode }) {
  return <div className="workspace-page"><header className="workspace-topbar">
    <Link className="brand brand-link" to="/"><span className="brand-mark"><Sparkles size={16} /></span><span>Zral<span className="brand-dot">.</span>ai</span></Link>
    <Link className="workspace-user workspace-link" to="/projects">All projects</Link>
  </header>{children}</div>;
}

function LoadingSkeleton() {
  return <main className="uiux-main" aria-label="Loading UI/UX Studio">
    <div className="uiux-skeleton uiux-skeleton-header" />
    <div className="uiux-skeleton uiux-skeleton-nav" />
    <div className="uiux-skeleton-grid">{[1, 2, 3, 4].map((item) => <div className="uiux-skeleton uiux-skeleton-stat" key={item} />)}</div>
    <div className="uiux-loading-state"><span className="uiux-spinner" /><p>Loading project designs...</p></div>
  </main>;
}

function OverviewSection({ data, latestGeneration, onNavigate }: { data: StudioData; latestGeneration: AgentRun | null; onNavigate: (section: StudioSection) => void }) {
  const counts = useMemo(() => screenCounts(data.screens), [data.screens]);
  const platformDistribution = [...new Set(data.screens.map((screen) => screen.platform))]
    .map((platform) => `${platformLabel(platform)} ${counts.platforms[platform] ?? 0}`)
    .join(' · ') || 'No screens yet';
  return <div className="uiux-overview">
    <section className="uiux-overview-welcome">
      <div><span className="uiux-eyebrow">DESIGN CONTEXT</span><h2>Screen design workspace</h2><p>Inspect generated screen specifications, trace their sources and review project design tokens.</p></div>
      <button className="uiux-button uiux-button-primary" onClick={() => onNavigate('generation')}><Sparkles size={15} /> Generate designs</button>
    </section>
    <div className="uiux-stat-grid">
      <StatCard label="Total screens" value={counts.total} icon={<LayoutTemplate size={17} />} detail={platformDistribution} />
      <StatCard label="Draft screens" value={counts.drafts} icon={<Layers3 size={17} />} detail="Generated designs remain drafts" />
      <StatCard label="Approved screens" value={counts.approved} icon={<CheckCircle2 size={17} />} detail="Human review status" />
      <StatCard label="Approved requirements" value={data.requirements.filter((item) => item.status === 'approved').length} icon={<FileText size={17} />} detail="Eligible generation inputs" />
    </div>
    <div className="uiux-overview-columns">
      <section className="uiux-page-panel">
        <div className="uiux-panel-heading"><div><h2>Recent screen activity</h2><p>Ordered by latest server update.</p></div><button className="uiux-link-button" onClick={() => onNavigate('screens')}>All screens <ArrowRight size={14} /></button></div>
        {data.screens.length ? <div className="uiux-activity-list">{[...data.screens].sort((a, b) => b.updated_at.localeCompare(a.updated_at)).slice(0, 5).map((screen) => <button key={screen.id} className="uiux-activity-row" onClick={() => onNavigate('screens')}>
          <span className="uiux-activity-icon"><LayoutTemplate size={15} /></span><span><strong>{screen.name}</strong><small>{screen.screen_type} · {screen.status.replace('_', ' ')}</small></span><time dateTime={screen.updated_at}>{new Date(screen.updated_at).toLocaleDateString()}</time>
        </button>)}</div> : <div className="uiux-empty uiux-empty-small"><LayoutTemplate size={21} /><strong>No screen activity yet</strong><button className="uiux-link-button" onClick={() => onNavigate('generation')}>Start with AI generation <ArrowRight size={14} /></button></div>}
      </section>
      <section className="uiux-page-panel">
        <div className="uiux-panel-heading"><div><h2>Latest generation</h2><p>Agent execution record from this project.</p></div><Clock3 size={18} /></div>
        {latestGeneration ? <div className="uiux-latest-run">
          <span className={`uiux-run-dot run-${latestGeneration.status}`} />
          <div><strong>{latestGeneration.output_summary || `UI/UX generation ${latestGeneration.status}`}</strong><small>{latestGeneration.created_at ? new Date(latestGeneration.created_at).toLocaleString() : 'Time unavailable'}</small>
            {typeof latestGeneration.error_message === 'string' && latestGeneration.error_message && <p>{latestGeneration.error_message}</p>}
          </div>
        </div> : <div className="uiux-empty uiux-empty-small"><Sparkles size={21} /><strong>No generation runs recorded</strong><button className="uiux-link-button" onClick={() => onNavigate('generation')}>Open generation <ArrowRight size={14} /></button></div>}
        <div className="uiux-overview-context"><span>Design system</span><strong>{data.designSystem?.name ?? 'Not configured'}</strong><span>Architecture records</span><strong>{data.architectures.length}</strong></div>
      </section>
    </div>
  </div>;
}

function StatCard({ label, value, icon, detail }: { label: string; value: number; icon: React.ReactNode; detail: string }) {
  return <article className="uiux-stat-card"><span className="uiux-stat-icon">{icon}</span><span className="uiux-stat-label">{label}</span><strong>{value}</strong><small>{detail}</small></article>;
}

type GenerationProps = {
  data: StudioData;
  approvedCount: number;
  architectureId: string;
  onArchitectureChange: (value: string) => void;
  platform: 'web' | 'mobile' | 'both';
  onPlatformChange: (value: 'web' | 'mobile' | 'both') => void;
  useDesignSystem: boolean;
  onDesignSystemChange: (value: boolean) => void;
  preferences: string;
  onPreferencesChange: (value: string) => void;
  instructions: string;
  onInstructionsChange: (value: string) => void;
  canEdit: boolean;
  canGenerate: boolean;
  generating: boolean;
  onGenerate: (event: FormEvent<HTMLFormElement>) => void;
  error: string;
  refreshError: string;
  result: UIUXGenerationResponse | null;
  onOpenScreens: () => void;
};

function GenerationSection(props: GenerationProps) {
  const { data, approvedCount, architectureId, onArchitectureChange, platform, onPlatformChange, useDesignSystem, onDesignSystemChange, preferences, onPreferencesChange, instructions, onInstructionsChange, canEdit, canGenerate, generating, onGenerate, error, refreshError, result, onOpenScreens } = props;
  return <div className="uiux-generation-layout">
    <section className="uiux-page-panel">
      <div className="uiux-panel-heading"><div><span className="uiux-eyebrow">PHASE 4.2 GENERATION ENGINE</span><h2>Generate screen designs</h2><p>Generate structured screen drafts from this project’s approved requirements.</p></div><Sparkles size={19} /></div>
      <div className={`uiux-prerequisite ${approvedCount ? 'is-ready' : 'is-blocked'}`}>
        <FileText size={17} /><div><strong>{approvedCount ? `${approvedCount} approved requirement${approvedCount === 1 ? '' : 's'} available` : 'Approved requirements required'}</strong>
          <span>{approvedCount ? 'The backend will use approved requirements as authoritative functional input.' : 'No approved requirements were found. Review and approve requirements before generating.'}</span>
        </div>
        <Link to={`/projects/${data.project.id}/requirements`}>Requirements <ArrowRight size={13} /></Link>
      </div>
      {!canEdit && <p className="uiux-permission-note">You have read-only access. An editor, admin or project owner can start generation.</p>}
      <form className="uiux-generation-form" onSubmit={onGenerate}>
        <label className="uiux-form-field"><span>Target platform</span><select value={platform} onChange={(event) => onPlatformChange(event.target.value as GenerationProps['platform'])}>
          <option value="web">Web</option><option value="mobile">Mobile</option><option value="both">Web and mobile</option>
        </select></label>
        <label className="uiux-form-field"><span>Architecture context <small>Optional</small></span><select value={architectureId} onChange={(event) => onArchitectureChange(event.target.value)}>
          <option value="">No architecture selected</option>
          {data.architectures.map((architecture) => <option key={architecture.id} value={architecture.id}>{architecture.name} · {architecture.status}</option>)}
        </select></label>
        {data.designSystem && <label className="uiux-checkbox-field"><input type="checkbox" checked={useDesignSystem} onChange={(event) => onDesignSystemChange(event.target.checked)} /><span>Use project design system <strong>{data.designSystem.name}</strong></span></label>}
        {!data.designSystem && <p className="uiux-muted">No project design system is available; generation will proceed without one.</p>}
        <label className="uiux-form-field"><span>Design preferences <small>Optional · comma-separated</small></span><input value={preferences} onChange={(event) => onPreferencesChange(event.target.value)} maxLength={2000} placeholder="e.g. calm, high contrast, compact navigation" /></label>
        <label className="uiux-form-field"><span>Generation instructions <small>Optional</small></span><textarea value={instructions} onChange={(event) => onInstructionsChange(event.target.value)} maxLength={5000} rows={4} placeholder="Add project-specific guidance or constraints..." /></label>
        <p className="uiux-note">Generated screens are saved as drafts and are not approved automatically. Validation checks structure and traceability; it does not prove usability or WCAG compliance.</p>
        {error && <div className="uiux-error-block" role="alert"><strong>Generation could not be completed</strong><p>{error}</p></div>}
        {refreshError && <div className="uiux-warning-block" role="status">{refreshError}</div>}
        <button className="uiux-button uiux-button-primary uiux-generate-button" disabled={!canGenerate}>
          {generating ? <><LoaderCircle className="uiux-spin" size={16} /> Generating screen drafts...</> : <><Sparkles size={15} /> {error ? 'Retry generation' : 'Generate screen drafts'}</>}
        </button>
      </form>
    </section>
    <aside className="uiux-generation-aside">
      <section className="uiux-page-panel"><h3>What generation uses</h3><ul className="uiux-input-list">
        <li><CheckCircle2 size={14} /> Approved requirements only</li>
        <li><CheckCircle2 size={14} /> {architectureId ? 'Selected project architecture' : 'Optional architecture context'}</li>
        <li><CheckCircle2 size={14} /> {useDesignSystem && data.designSystem ? 'Selected project design tokens' : 'Optional design-system context'}</li>
        <li><CheckCircle2 size={14} /> User-provided preferences as untrusted context</li>
      </ul></section>
      {result && <section className="uiux-page-panel uiux-generation-result" aria-live="polite">
        <div className="uiux-panel-heading"><div><span className="uiux-eyebrow">GENERATION RESULT</span><h3>{result.status === 'needs_clarification' ? 'Clarification needed' : 'Generation finished'}</h3></div><span className={`uiux-status uiux-status-${result.status}`}>{result.status.replace('_', ' ')}</span></div>
        <strong>{result.screens.length} screen draft{result.screens.length === 1 ? '' : 's'} returned</strong>
        {result.screens.map((screen) => <div className="uiux-generated-screen" key={screen.id}><LayoutTemplate size={14} /><span>{screen.name}</span><span>v{screen.version}</span></div>)}
        {result.clarification_questions.length > 0 && <div className="uiux-result-messages"><strong>Questions</strong><ul>{result.clarification_questions.map((question, index) => <li key={`${question}-${index}`}>{question}</li>)}</ul></div>}
        {result.assumptions.length > 0 && <div className="uiux-result-messages"><strong>Assumptions</strong><ul>{result.assumptions.map((assumption, index) => <li key={`${assumption}-${index}`}>{assumption}</li>)}</ul></div>}
        {result.validation.errors.length > 0 && <div className="uiux-result-messages"><strong>Validation errors</strong><ul>{result.validation.errors.map((message, index) => <li key={`${message}-${index}`}>{message}</li>)}</ul></div>}
        {result.validation.warnings.length > 0 && <div className="uiux-result-messages"><strong>Validation warnings</strong><ul>{result.validation.warnings.map((message, index) => <li key={`${message}-${index}`}>{message}</li>)}</ul></div>}
        {result.screens.length > 0 && <button className="uiux-link-button" onClick={onOpenScreens}>Open screen gallery <ArrowRight size={14} /></button>}
      </section>}
    </aside>
  </div>;
}

function isGenerationResponse(value: unknown): value is UIUXGenerationResponse {
  if (typeof value !== 'object' || value === null || !('project_id' in value) || !('screens' in value) || !('validation' in value)) return false;
  const candidate = value as Partial<UIUXGenerationResponse>;
  const validStatuses = ['valid', 'warning', 'invalid', 'needs_clarification'];
  return typeof candidate.project_id === 'string'
    && Array.isArray(candidate.screens)
    && candidate.screens.every((screen) => typeof screen === 'object' && screen !== null && typeof screen.id === 'string' && typeof screen.name === 'string')
    && typeof candidate.validation === 'object'
    && candidate.validation !== null
    && validStatuses.includes(candidate.validation.status)
    && Array.isArray(candidate.validation.findings)
    && Array.isArray(candidate.validation.errors)
    && Array.isArray(candidate.validation.warnings)
    && Array.isArray(candidate.clarification_questions)
    && Array.isArray(candidate.assumptions);
}

function validationForScreen(screen: ScreenDesign, runs: AgentRun[]): UIUXValidationResult | undefined {
  const run = runs.find((item) => item.id === screen.agent_run_id);
  const validation = run?.output_data?.validation;
  if (typeof validation !== 'object' || validation === null || !('status' in validation) || !('findings' in validation)) return undefined;
  const candidate = validation as Partial<UIUXValidationResult>;
  if (!['valid', 'warning', 'invalid', 'needs_clarification'].includes(candidate.status ?? '')
    || !Array.isArray(candidate.findings)
    || !Array.isArray(candidate.errors)
    || !Array.isArray(candidate.warnings)) return undefined;
  return candidate as UIUXValidationResult;
}
