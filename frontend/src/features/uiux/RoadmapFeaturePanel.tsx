import { useMemo, useState, type FormEvent } from 'react';
import {
  Accessibility,
  AlertTriangle,
  CheckCircle2,
  Download,
  FileJson,
  MessageSquare,
  Plus,
  Search,
  ShieldCheck,
  Trash2,
  Users,
} from 'lucide-react';
import type {
  DesignSystem,
  Requirement,
  ScreenDesign,
} from '../../services/api';

type Mode = 'discovery' | 'validation' | 'collaboration' | 'handoff';

type Props = {
  mode: Mode;
  projectId: string;
  projectName: string;
  screens: ScreenDesign[];
  requirements: Requirement[];
  designSystem: DesignSystem | null;
  canEdit: boolean;
};

type Persona = {
  id: string;
  name: string;
  role: string;
  goals: string;
  painPoints: string;
};

type Comment = {
  id: string;
  author: string;
  screenId: string;
  body: string;
  resolved: boolean;
  createdAt: string;
};

function storageKey(projectId: string, suffix: string) {
  return `zral-uiux-${projectId}-${suffix}`;
}

function readStored<T>(key: string, fallback: T): T {
  try {
    const value = localStorage.getItem(key);
    return value ? JSON.parse(value) as T : fallback;
  } catch {
    return fallback;
  }
}

function writeStored<T>(key: string, value: T) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // The Studio remains usable if browser storage is unavailable.
  }
}

function downloadFile(name: string, content: string, type: string) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = name;
  anchor.click();
  URL.revokeObjectURL(url);
}

export default function RoadmapFeaturePanel({
  mode,
  projectId,
  projectName,
  screens,
  requirements,
  designSystem,
  canEdit,
}: Props) {
  if (mode === 'discovery') {
    return <DiscoveryPanel projectId={projectId} requirements={requirements} canEdit={canEdit} />;
  }
  if (mode === 'validation') {
    return <ValidationPanel screens={screens} designSystem={designSystem} />;
  }
  if (mode === 'collaboration') {
    return <CollaborationPanel projectId={projectId} screens={screens} canEdit={canEdit} />;
  }
  return <HandoffPanel projectName={projectName} screens={screens} designSystem={designSystem} />;
}

function DiscoveryPanel({
  projectId,
  requirements,
  canEdit,
}: {
  projectId: string;
  requirements: Requirement[];
  canEdit: boolean;
}) {
  const personaKey = storageKey(projectId, 'personas');
  const researchKey = storageKey(projectId, 'research');
  const [personas, setPersonas] = useState<Persona[]>(() => readStored(personaKey, []));
  const [research, setResearch] = useState(() => readStored(researchKey, ''));
  const [name, setName] = useState('');
  const [role, setRole] = useState('');
  const [goals, setGoals] = useState('');
  const [painPoints, setPainPoints] = useState('');

  function submitPersona(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canEdit || !name.trim()) return;
    const next = [
      ...personas,
      {
        id: crypto.randomUUID(),
        name: name.trim(),
        role: role.trim(),
        goals: goals.trim(),
        painPoints: painPoints.trim(),
      },
    ];
    setPersonas(next);
    writeStored(personaKey, next);
    setName('');
    setRole('');
    setGoals('');
    setPainPoints('');
  }

  function removePersona(id: string) {
    if (!canEdit) return;
    const next = personas.filter((persona) => persona.id !== id);
    setPersonas(next);
    writeStored(personaKey, next);
  }

  function updateResearch(value: string) {
    setResearch(value);
    writeStored(researchKey, value);
  }

  return (
    <div className="rf-grid">
      <section className="uiux-page-panel">
        <div className="uiux-panel-heading">
          <div><span className="uiux-eyebrow">4.1 DISCOVERY</span><h2>Personas & research synthesis</h2><p>Turn stakeholder evidence into design context.</p></div>
          <Users size={19} />
        </div>
        {canEdit && (
          <form className="rf-form" onSubmit={submitPersona}>
            <label><span>Persona name</span><input value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. Operations manager" required /></label>
            <label><span>Primary role</span><input value={role} onChange={(event) => setRole(event.target.value)} placeholder="Role or segment" /></label>
            <label><span>Goals</span><textarea value={goals} onChange={(event) => setGoals(event.target.value)} rows={3} /></label>
            <label><span>Pain points</span><textarea value={painPoints} onChange={(event) => setPainPoints(event.target.value)} rows={3} /></label>
            <button className="uiux-button uiux-button-primary" type="submit"><Plus size={14} /> Add persona</button>
          </form>
        )}
        <div className="rf-persona-list">
          {personas.length === 0 && <div className="uiux-empty uiux-empty-small"><Users size={21} /><strong>No personas yet</strong></div>}
          {personas.map((persona) => (
            <article className="rf-card" key={persona.id}>
              <div><strong>{persona.name}</strong><span>{persona.role || 'Unassigned role'}</span></div>
              {canEdit && <button type="button" aria-label={`Remove ${persona.name}`} onClick={() => removePersona(persona.id)}><Trash2 size={13} /></button>}
              <dl><div><dt>Goals</dt><dd>{persona.goals || 'Not recorded'}</dd></div><div><dt>Pain points</dt><dd>{persona.painPoints || 'Not recorded'}</dd></div></dl>
            </article>
          ))}
        </div>
      </section>
      <section className="uiux-page-panel">
        <div className="uiux-panel-heading"><div><h2>Research synthesis</h2><p>Evidence summary and open questions.</p></div><Search size={18} /></div>
        <textarea
          className="rf-research"
          value={research}
          disabled={!canEdit}
          onChange={(event) => updateResearch(event.target.value)}
          placeholder="Summarize interviews, analytics, support findings, constraints and unresolved questions..."
        />
        <div className="rf-evidence">
          <strong>Requirements evidence</strong>
          <span>{requirements.length} requirement(s) · {requirements.filter((item) => item.status === 'approved').length} approved</span>
        </div>
      </section>
    </div>
  );
}

function ValidationPanel({ screens, designSystem }: { screens: ScreenDesign[]; designSystem: DesignSystem | null }) {
  const findings = useMemo(() => {
    const items: { status: 'pass' | 'warn'; title: string; detail: string }[] = [];
    if (screens.length === 0) {
      items.push({ status: 'warn', title: 'No screens available', detail: 'Create or generate screens before running usability checks.' });
    }
    screens.forEach((screen) => {
      const spec = screen.specification;
      if (!spec.accessibility?.keyboard_navigation) items.push({ status: 'warn', title: `${screen.name}: keyboard navigation`, detail: 'Keyboard navigation is not enabled in the screen specification.' });
      if (!spec.application_states || spec.application_states.length === 0) items.push({ status: 'warn', title: `${screen.name}: application states`, detail: 'Add loading, empty, success or error states.' });
      if (!spec.interactions || spec.interactions.length === 0) items.push({ status: 'warn', title: `${screen.name}: interaction coverage`, detail: 'Document triggers, actions and outcomes.' });
      if (!spec.accessibility?.screen_reader_notes?.length) items.push({ status: 'warn', title: `${screen.name}: screen-reader context`, detail: 'Add screen-reader notes.' });
    });
    if (designSystem) {
      const ratio = designSystem.specification.accessibility.minimum_contrast_ratio;
      items.push(ratio >= 4.5
        ? { status: 'pass', title: 'Contrast target', detail: `Design system requires ${ratio}:1 contrast.` }
        : { status: 'warn', title: 'Contrast target', detail: `The ${ratio}:1 target is below the 4.5:1 normal-text recommendation.` });
    } else {
      items.push({ status: 'warn', title: 'Design system', detail: 'No design system is configured.' });
    }
    if (items.length === 0) items.push({ status: 'pass', title: 'Core UI checks passed', detail: 'No structural issues were found in the loaded screen data.' });
    return items;
  }, [screens, designSystem]);

  return (
    <section className="uiux-page-panel">
      <div className="uiux-panel-heading"><div><span className="uiux-eyebrow">4.7 CONTINUOUS VALIDATION</span><h2>Accessibility & usability checks</h2><p>Deterministic checks against the stored design specification.</p></div><Accessibility size={20} /></div>
      <div className="rf-validation-summary">
        <article><strong>{findings.filter((item) => item.status === 'pass').length}</strong><span>Passed</span></article>
        <article><strong>{findings.filter((item) => item.status === 'warn').length}</strong><span>Review items</span></article>
      </div>
      <div className="rf-findings">
        {findings.map((finding, index) => (
          <article className={finding.status === 'pass' ? 'is-pass' : 'is-warn'} key={`${finding.title}-${index}`}>
            {finding.status === 'pass' ? <CheckCircle2 size={16} /> : <AlertTriangle size={16} />}
            <div><strong>{finding.title}</strong><span>{finding.detail}</span></div>
          </article>
        ))}
      </div>
      <p className="rf-disclaimer"><ShieldCheck size={13} /> These checks support review; they do not certify WCAG conformance or prove usability.</p>
    </section>
  );
}

function CollaborationPanel({
  projectId,
  screens,
  canEdit,
}: {
  projectId: string;
  screens: ScreenDesign[];
  canEdit: boolean;
}) {
  const key = storageKey(projectId, 'comments');
  const [comments, setComments] = useState<Comment[]>(() => readStored(key, []));
  const [screenId, setScreenId] = useState(screens[0]?.id ?? '');
  const [body, setBody] = useState('');
  const [author, setAuthor] = useState('Design team');

  function addComment(event: FormEvent) {
    event.preventDefault();
    if (!canEdit || !screenId || !body.trim()) return;
    const next = [
      ...comments,
      { id: crypto.randomUUID(), author: author.trim() || 'Design team', screenId, body: body.trim(), resolved: false, createdAt: new Date().toISOString() },
    ];
    setComments(next);
    writeStored(key, next);
    setBody('');
  }

  function updateComment(id: string, patch: Partial<Comment>) {
    if (!canEdit) return;
    const next = comments.map((comment) => comment.id === id ? { ...comment, ...patch } : comment);
    setComments(next);
    writeStored(key, next);
  }

  return (
    <section className="uiux-page-panel">
      <div className="uiux-panel-heading"><div><span className="uiux-eyebrow">4.8 DESIGN OPS</span><h2>Comments & review threads</h2><p>Capture screen-level feedback and resolution state.</p></div><MessageSquare size={19} /></div>
      {canEdit && (
        <form className="rf-comment-form" onSubmit={addComment}>
          <label><span>Screen</span><select value={screenId} onChange={(event) => setScreenId(event.target.value)}>{screens.map((screen) => <option key={screen.id} value={screen.id}>{screen.name}</option>)}</select></label>
          <label><span>Author</span><input value={author} onChange={(event) => setAuthor(event.target.value)} /></label>
          <label className="rf-comment-body"><span>Comment</span><textarea value={body} onChange={(event) => setBody(event.target.value)} rows={3} /></label>
          <button className="uiux-button uiux-button-primary" type="submit"><Plus size={14} /> Add comment</button>
        </form>
      )}
      <div className="rf-comments">
        {comments.length === 0 && <div className="uiux-empty"><MessageSquare size={22} /><strong>No review comments</strong><span>Comments will appear here for the selected project.</span></div>}
        {comments.map((comment) => {
          const screen = screens.find((item) => item.id === comment.screenId);
          return (
            <article className={comment.resolved ? 'is-resolved' : ''} key={comment.id}>
              <div><strong>{comment.author}</strong><span>{screen?.name ?? 'Screen'}</span><time>{new Date(comment.createdAt).toLocaleString()}</time></div>
              <p>{comment.body}</p>
              {canEdit && <button type="button" className="rf-resolve" onClick={() => updateComment(comment.id, { resolved: !comment.resolved })}>{comment.resolved ? 'Reopen' : 'Resolve'}</button>}
            </article>
          );
        })}
      </div>
    </section>
  );
}

function HandoffPanel({
  projectName,
  screens,
  designSystem,
}: {
  projectName: string;
  screens: ScreenDesign[];
  designSystem: DesignSystem | null;
}) {
  const payload = useMemo(() => ({
    project: projectName,
    exportedAt: new Date().toISOString(),
    screens,
    designSystem,
  }), [projectName, screens, designSystem]);

  function exportJson() {
    downloadFile(`${projectName.toLowerCase().replace(/[^a-z0-9]+/g, '-')}-handoff.json`, JSON.stringify(payload, null, 2), 'application/json');
  }

  function exportCss() {
    const tokens = designSystem?.specification.tokens ?? [];
    const variables = tokens.map((token) => `  --${token.id}: ${typeof token.value === 'string' ? token.value : JSON.stringify(token.value)};`).join('\n');
    downloadFile(`${projectName.toLowerCase().replace(/[^a-z0-9]+/g, '-')}-tokens.css`, `:root {\n${variables}\n}\n`, 'text/css');
  }

  function exportMarkdown() {
    const content = [
      `# ${projectName} — UI/UX handoff`,
      '',
      `Exported: ${payload.exportedAt}`,
      '',
      '## Screens',
      ...screens.map((screen) => `- ${screen.name} (${screen.platform}) — ${screen.status}`),
      '',
      '## Design system',
      designSystem ? `- ${designSystem.name}: ${designSystem.specification.tokens.length} token(s)` : '- No design system configured',
      '',
      '## Implementation notes',
      '- Validate responsive behavior against the stored viewport and breakpoint specifications.',
      '- Confirm accessibility guidance during implementation and testing.',
      '- Use the exported JSON as a structured design reference, not executable UI code.',
    ].join('\n');
    downloadFile(`${projectName.toLowerCase().replace(/[^a-z0-9]+/g, '-')}-handoff.md`, content, 'text/markdown');
  }

  return (
    <section className="uiux-page-panel">
      <div className="uiux-panel-heading"><div><span className="uiux-eyebrow">4.9 CODE HANDOFF</span><h2>Tokens & design export</h2><p>Package the current project specifications for implementation teams.</p></div><Download size={19} /></div>
      <div className="rf-handoff-grid">
        <article><FileJson size={20} /><div><strong>Complete handoff</strong><span>Structured JSON for screens, requirements context and design-system metadata.</span></div><button type="button" className="uiux-button uiux-button-primary" onClick={exportJson}><Download size={13} /> Export JSON</button></article>
        <article><span className="rf-css-icon">CSS</span><div><strong>Design tokens</strong><span>CSS custom properties generated from the project design system.</span></div><button type="button" className="uiux-button uiux-button-secondary" disabled={!designSystem} onClick={exportCss}><Download size={13} /> Export CSS</button></article>
        <article><FileJson size={20} /><div><strong>Implementation brief</strong><span>Markdown summary of screens, status and handoff limitations.</span></div><button type="button" className="uiux-button uiux-button-secondary" onClick={exportMarkdown}><Download size={13} /> Export brief</button></article>
      </div>
    </section>
  );
}
