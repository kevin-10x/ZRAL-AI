import { FormEvent, useEffect, useState, type ReactNode } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Copy,
  Database,
  Download,
  FlaskConical,
  Play,
  Plus,
  Shield,
  Sigma,
  Sparkles,
  Trash2,
  Waypoints,
} from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import {
  api,
  ApiError,
  type ApiEndpoint,
  type ApiSpecResponse,
  type DatabaseSchemaResponse,
  type DbColumn,
  type DbTable,
  type FormalModel,
  type Project,
  type SecurityFinding,
  type SecurityResponse,
  type StateTransition,
  type TestCaseRecord,
  type TestCasesResponse,
} from '../services/api';

function downloadText(filename: string, content: string, mime = 'text/plain') {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
}

function StudioShell({
  projectId,
  activeTab,
  title,
  subtitle,
  icon,
  actions,
  children,
}: {
  projectId: string;
  activeTab: 'formal-methods' | 'database' | 'api-design' | 'testing' | 'security';
  title: string;
  subtitle: string;
  icon: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
}) {
  const [project, setProject] = useState<Project | null>(null);
  useEffect(() => {
    api.project(projectId).then(setProject).catch(() => setProject(null));
  }, [projectId]);

  const tabs: { key: typeof activeTab; label: string; to: string }[] = [
    { key: 'formal-methods', label: 'Formal Methods', to: `/projects/${projectId}/formal-methods` },
    { key: 'database', label: 'Database Architect', to: `/projects/${projectId}/database` },
    { key: 'api-design', label: 'API Design', to: `/projects/${projectId}/api-design` },
    { key: 'testing', label: 'Testing Studio', to: `/projects/${projectId}/testing` },
    { key: 'security', label: 'Security Analysis', to: `/projects/${projectId}/security` },
  ];

  return (
    <div className="workspace-page">
      <header className="workspace-topbar">
        <Link className="brand brand-link" to="/">
          <span className="brand-mark"><Sparkles size={16} /></span>
          <span>Zral<span className="brand-dot">.</span>ai</span>
        </Link>
        <div className="workspace-user">
          <Link className="workspace-link" to={`/projects/${projectId}`}>Project overview</Link>
          <Link className="workspace-link" to="/services">Services</Link>
        </div>
      </header>

      <main className="workspace-main project-detail-main">
        <Link className="back-link" to={`/projects/${projectId}`}>
          <ArrowLeft size={15} /> Back to {project?.name || 'project'}
        </Link>

        <section className="project-detail-hero">
          <div>
            <div className="eyebrow">{icon} Engineering Studio</div>
            <h1>{title}</h1>
            <p>{subtitle}</p>
          </div>
          {actions && <div className="detail-actions">{actions}</div>}
        </section>

        <nav className="studio-switcher" aria-label="Engineering studios">
          {tabs.map((tab) => (
            <Link
              key={tab.key}
              to={tab.to}
              className={`studio-tab ${tab.key === activeTab ? 'active' : ''}`}
            >
              {tab.label}
            </Link>
          ))}
        </nav>

        {children}
      </main>
    </div>
  );
}

// =========================================================================
// 1. Formal Methods Studio (BFS State-Space Model Checker)
// =========================================================================
export function FormalMethodsStudio() {
  const { projectId = '' } = useParams();
  const [models, setModels] = useState<FormalModel[]>([]);
  const [selectedId, setSelectedId] = useState<string>('');
  const [name, setName] = useState('');
  const [statesText, setStatesText] = useState('draft, active, completed, error');
  const [initialState, setInitialState] = useState('draft');
  const [terminalText, setTerminalText] = useState('completed');
  const [forbiddenText, setForbiddenText] = useState('error');
  const [transitionsText, setTransitionsText] = useState('draft:start:active\nactive:finish:completed');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function load() {
    setError('');
    try {
      const data = await api.formalModels(projectId);
      setModels(data);
      if (data.length > 0 && !selectedId) setSelectedId(data[0].id);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to load formal models.');
    }
  }
  useEffect(() => {
    if (projectId) void load();
  }, [projectId]);

  const selected = models.find((m) => m.id === selectedId) ?? models[0] ?? null;

  function parseTransitions(input: string): StateTransition[] {
    return input
      .split('\n')
      .map((line) => line.trim())
      .filter(Boolean)
      .map((line) => {
        const [from, event, to, guard] = line.split(':').map((p) => p.trim());
        return { from: from || '', event: event || 'step', to: to || '', guard: guard || null };
      })
      .filter((t) => t.from && t.to);
  }

  async function handleSeed() {
    setBusy(true); setError('');
    try {
      const created = await api.seedFormalModel(projectId);
      setModels((current) => [created, ...current]);
      setSelectedId(created.id);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to seed model.');
    } finally {
      setBusy(false);
    }
  }

  async function handleCreate(event: FormEvent) {
    event.preventDefault();
    setBusy(true); setError('');
    try {
      const spec = {
        states: statesText.split(',').map((s) => s.trim()).filter(Boolean),
        initial_state: initialState.trim(),
        terminal_states: terminalText.split(',').map((s) => s.trim()).filter(Boolean),
        forbidden_states: forbiddenText.split(',').map((s) => s.trim()).filter(Boolean),
        transitions: parseTransitions(transitionsText),
      };
      const created = await api.createFormalModel(projectId, { name: name.trim(), specification: spec });
      setModels((current) => [created, ...current]);
      setSelectedId(created.id);
      setName('');
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to create model.');
    } finally {
      setBusy(false);
    }
  }

  async function handleRecheck(model: FormalModel) {
    setBusy(true); setError('');
    try {
      const updated = await api.checkFormalModel(model.id);
      setModels((current) => current.map((m) => (m.id === updated.id ? updated : m)));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to run model checker.');
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete(modelId: string) {
    setError('');
    try {
      await api.deleteFormalModel(modelId);
      setModels((current) => current.filter((m) => m.id !== modelId));
      if (selectedId === modelId) setSelectedId('');
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to delete model.');
    }
  }

  return (
    <StudioShell
      projectId={projectId}
      activeTab="formal-methods"
      title="Formal Methods"
      subtitle="Verify state machines with BFS reachability, deadlock detection, and forbidden-state invariants."
      icon={<Sigma size={14} />}
      actions={
        <button type="button" className="primary-button compact" onClick={() => void handleSeed()} disabled={busy}>
          <Sparkles size={14} /> Seed from flow
        </button>
      }
    >
      {error && <p className="form-error">{error}</p>}

      <div className="studio-two-col">
        <section className="panel">
          <div className="panel-heading"><h2>New state machine</h2></div>
          <form className="auth-form" onSubmit={handleCreate}>
            <label className="auth-field">
              <span>Model name</span>
              <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Order Approval Lifecycle" required />
            </label>
            <label className="auth-field">
              <span>States <small>Comma-separated</small></span>
              <input value={statesText} onChange={(e) => setStatesText(e.target.value)} required />
            </label>
            <div className="edit-grid">
              <label className="auth-field">
                <span>Initial state</span>
                <input value={initialState} onChange={(e) => setInitialState(e.target.value)} required />
              </label>
              <label className="auth-field">
                <span>Terminal states</span>
                <input value={terminalText} onChange={(e) => setTerminalText(e.target.value)} />
              </label>
            </div>
            <label className="auth-field">
              <span>Forbidden states <small>Must stay unreachable</small></span>
              <input value={forbiddenText} onChange={(e) => setForbiddenText(e.target.value)} />
            </label>
            <label className="auth-field">
              <span>Transitions <small>One per line: from:event:to</small></span>
              <textarea rows={4} value={transitionsText} onChange={(e) => setTransitionsText(e.target.value)} required />
            </label>
            <button className="primary-button compact" disabled={busy}>
              <Play size={14} /> Create &amp; verify
            </button>
          </form>
        </section>

        <section className="panel">
          <div className="panel-heading"><h2>Verification results</h2></div>
          {models.length === 0 ? (
            <div className="empty-state compact-empty">
              <Sigma size={22} />
              <h2>No state machines yet</h2>
              <p>Create a model on the left or click “Seed from flow” to verify immediately.</p>
            </div>
          ) : (
            <>
              <div className="model-chip-list">
                {models.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    className={`model-chip ${selected?.id === m.id ? 'active' : ''}`}
                    onClick={() => setSelectedId(m.id)}
                  >
                    <span>{m.name}</span>
                    <em className={`status-dot-label ${m.last_check?.status || 'warning'}`}>{m.last_check?.status || 'unchecked'}</em>
                  </button>
                ))}
              </div>
              {selected && selected.last_check && (
                <div className="check-report">
                  <div className="check-header">
                    <div>
                      <strong>{selected.name}</strong>
                      <span className={`status-pill status-badge-${selected.last_check.status}`}>{selected.last_check.status}</span>
                    </div>
                    <div className="row-actions">
                      <button type="button" className="secondary-button btn-xs" onClick={() => void handleRecheck(selected)} disabled={busy}>
                        <Play size={12} /> Re-run BFS
                      </button>
                      <button type="button" className="icon-danger-btn" onClick={() => void handleDelete(selected.id)} aria-label="Delete model">
                        <Trash2 size={14} />
                      </button>
                    </div>
                  </div>
                  <div className="metric-row">
                    <div className="metric-card"><span>Reachable</span><strong>{selected.last_check.reachable_states.length}</strong></div>
                    <div className="metric-card"><span>Unreachable</span><strong>{selected.last_check.unreachable_states.length}</strong></div>
                    <div className="metric-card"><span>Deadlocks</span><strong>{selected.last_check.deadlock_states.length}</strong></div>
                    <div className="metric-card"><span>Violations</span><strong>{selected.last_check.violations.length}</strong></div>
                  </div>
                  <p className="detail-caption">Reachable: {selected.last_check.reachable_states.join(', ') || 'none'}</p>
                  {selected.last_check.unreachable_states.length > 0 && (
                    <p className="detail-caption">Unreachable: {selected.last_check.unreachable_states.join(', ')}</p>
                  )}
                  {selected.last_check.violations.map((v, idx) => (
                    <div key={`${v.type}-${idx}`} className="finding-card severity-critical">
                      <strong><AlertTriangle size={13} /> {v.message}</strong>
                      {v.trace.length > 0 && <code>{v.trace.join(' ')}</code>}
                    </div>
                  ))}
                  {selected.last_check.warnings.map((w, idx) => (
                    <div key={idx} className="finding-card severity-medium">{w}</div>
                  ))}
                  {selected.last_check.violations.length === 0 && (
                    <div className="finding-card severity-ok"><CheckCircle2 size={13} /> All safety invariants passed with no reachable deadlocks.</div>
                  )}
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </StudioShell>
  );
}

// =========================================================================
// 2. Database Architect Studio
// =========================================================================
export function DatabaseArchitectStudio() {
  const { projectId = '' } = useParams();
  const [data, setData] = useState<DatabaseSchemaResponse | null>(null);
  const [tableName, setTableName] = useState('');
  const [tableDesc, setTableDesc] = useState('');
  const [columnsText, setColumnsText] = useState('id:UUID:pk\nname:VARCHAR(150)\ncreated_at:TIMESTAMPTZ');
  const [copied, setCopied] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function load() {
    setError('');
    try {
      setData(await api.databaseSchema(projectId));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to load database schema.');
    }
  }
  useEffect(() => {
    if (projectId) void load();
  }, [projectId]);

  function parseColumns(input: string): DbColumn[] {
    return input
      .split('\n')
      .map((l) => l.trim())
      .filter(Boolean)
      .map((line) => {
        const [name, type, flags = '', ref = ''] = line.split(':').map((p) => p.trim());
        const flagSet = new Set(flags.toLowerCase().split(',').map((f) => f.trim()).filter(Boolean));
        return {
          name,
          data_type: type || 'TEXT',
          primary_key: flagSet.has('pk'),
          unique: flagSet.has('unique') || flagSet.has('uk'),
          nullable: flagSet.has('null') || flagSet.has('nullable'),
          references: ref || null,
        };
      })
      .filter((c) => c.name);
  }

  async function handleSeed() {
    setBusy(true); setError('');
    try {
      setData(await api.seedDatabaseSchema(projectId));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to seed schema.');
    } finally {
      setBusy(false);
    }
  }

  async function handleAddTable(event: FormEvent) {
    event.preventDefault();
    if (!data) return;
    setBusy(true); setError('');
    try {
      const next: DbTable = {
        name: tableName.trim(),
        description: tableDesc.trim() || null,
        columns: parseColumns(columnsText),
      };
      const updated = await api.saveDatabaseSchema(projectId, [...data.tables, next]);
      setData(updated);
      setTableName('');
      setTableDesc('');
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to save table.');
    } finally {
      setBusy(false);
    }
  }

  async function handleRemoveTable(idx: number) {
    if (!data) return;
    setBusy(true); setError('');
    try {
      const updated = await api.saveDatabaseSchema(projectId, data.tables.filter((_, i) => i !== idx));
      setData(updated);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to remove table.');
    } finally {
      setBusy(false);
    }
  }

  function copy(label: string, text: string) {
    navigator.clipboard?.writeText(text).then(() => {
      setCopied(label);
      setTimeout(() => setCopied(''), 1800);
    }).catch(() => undefined);
  }

  return (
    <StudioShell
      projectId={projectId}
      activeTab="database"
      title="Database Architect"
      subtitle="Model relational tables, foreign keys, and constraints with live validation, PostgreSQL DDL, and Mermaid ERD export."
      icon={<Database size={14} />}
      actions={
        <>
          <button type="button" className="secondary-button" onClick={() => void handleSeed()} disabled={busy}>
            <Sparkles size={14} /> Seed starter schema
          </button>
          {data?.analysis.sql_ddl && (
            <button type="button" className="primary-button compact" onClick={() => downloadText('schema.sql', data.analysis.sql_ddl, 'application/sql')}>
              <Download size={14} /> Download .sql
            </button>
          )}
        </>
      }
    >
      {error && <p className="form-error">{error}</p>}

      <div className="studio-two-col">
        <section className="panel">
          <div className="panel-heading"><h2>Add table</h2></div>
          <form className="auth-form" onSubmit={handleAddTable}>
            <label className="auth-field">
              <span>Table name</span>
              <input value={tableName} onChange={(e) => setTableName(e.target.value)} placeholder="projects" required />
            </label>
            <label className="auth-field">
              <span>Description <small>Optional</small></span>
              <input value={tableDesc} onChange={(e) => setTableDesc(e.target.value)} placeholder="Stores project metadata" />
            </label>
            <label className="auth-field">
              <span>Columns <small>name:TYPE:flags(pk,unique,null):ref_table.col</small></span>
              <textarea rows={5} value={columnsText} onChange={(e) => setColumnsText(e.target.value)} required />
            </label>
            <button className="primary-button compact" disabled={busy}>
              <Plus size={14} /> Add table
            </button>
          </form>

          {data && data.tables.length > 0 && (
            <div className="table-cards">
              {data.tables.map((table, idx) => (
                <div className="schema-card" key={`${table.name}-${idx}`}>
                  <div className="check-header">
                    <strong>{table.name}</strong>
                    <button type="button" className="icon-danger-btn" onClick={() => void handleRemoveTable(idx)} aria-label={`Remove ${table.name}`}>
                      <Trash2 size={13} />
                    </button>
                  </div>
                  <ul>
                    {table.columns.map((c) => (
                      <li key={c.name}>
                        <code>{c.name}</code> <span>{c.data_type}</span>
                        {c.primary_key && <em>PK</em>}
                        {c.unique && !c.primary_key && <em>UQ</em>}
                        {c.references && <em>→ {c.references}</em>}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="panel">
          <div className="panel-heading">
            <h2>Generated SQL &amp; Mermaid ERD</h2>
            {data && <span className={`status-pill status-badge-${data.analysis.status}`}>{data.analysis.status}</span>}
          </div>
          {data?.analysis.errors.map((e, i) => <div key={i} className="finding-card severity-critical">{e}</div>)}
          {data?.analysis.warnings.map((w, i) => <div key={i} className="finding-card severity-medium">{w}</div>)}

          <div className="code-block-header">
            <span>PostgreSQL DDL</span>
            <button type="button" className="secondary-button btn-xs" onClick={() => copy('SQL', data?.analysis.sql_ddl || '')}>
              <Copy size={12} /> {copied === 'SQL' ? 'Copied' : 'Copy'}
            </button>
          </div>
          <pre className="code-output">{data?.analysis.sql_ddl || '-- Add tables or click "Seed starter schema"'}</pre>

          <div className="code-block-header" style={{ marginTop: 14 }}>
            <span>Mermaid ER Diagram</span>
            <button type="button" className="secondary-button btn-xs" onClick={() => copy('ERD', data?.analysis.mermaid_erd || '')}>
              <Copy size={12} /> {copied === 'ERD' ? 'Copied' : 'Copy'}
            </button>
          </div>
          <pre className="code-output">{data?.analysis.mermaid_erd || 'erDiagram'}</pre>
        </section>
      </div>
    </StudioShell>
  );
}

// =========================================================================
// 3. API Design Studio
// =========================================================================
export function ApiDesignStudio() {
  const { projectId = '' } = useParams();
  const [data, setData] = useState<ApiSpecResponse | null>(null);
  const [method, setMethod] = useState<ApiEndpoint['method']>('GET');
  const [path, setPath] = useState('/api/v1/items');
  const [summary, setSummary] = useState('');
  const [tag, setTag] = useState('Core');
  const [authRequired, setAuthRequired] = useState(true);
  const [codesText, setCodesText] = useState('200, 401');
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function load() {
    setError('');
    try {
      setData(await api.apiSpec(projectId));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to load API specification.');
    }
  }
  useEffect(() => {
    if (projectId) void load();
  }, [projectId]);

  async function handleSeed() {
    setBusy(true); setError('');
    try {
      setData(await api.seedApiSpec(projectId));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to seed endpoints.');
    } finally {
      setBusy(false);
    }
  }

  async function handleAdd(event: FormEvent) {
    event.preventDefault();
    if (!data) return;
    setBusy(true); setError('');
    try {
      const ep: ApiEndpoint = {
        id: crypto.randomUUID(),
        method,
        path: path.trim(),
        summary: summary.trim() || `${method} ${path.trim()}`,
        tag: tag.trim() || 'General',
        auth_required: authRequired,
        response_codes: codesText.split(',').map((n) => Number(n.trim())).filter((n) => Number.isInteger(n) && n >= 100 && n <= 599),
        linked_requirement_codes: [],
      };
      setData(await api.saveApiSpec(projectId, [...data.endpoints, ep]));
      setSummary('');
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to save endpoint.');
    } finally {
      setBusy(false);
    }
  }

  async function handleRemove(id: string) {
    if (!data) return;
    setBusy(true); setError('');
    try {
      setData(await api.saveApiSpec(projectId, data.endpoints.filter((e) => e.id !== id)));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to delete endpoint.');
    } finally {
      setBusy(false);
    }
  }

  const openApiJson = data ? JSON.stringify(data.analysis.openapi, null, 2) : '{}';

  return (
    <StudioShell
      projectId={projectId}
      activeTab="api-design"
      title="API Design"
      subtitle="Design REST endpoints, auth requirements, and status codes with automated linting and OpenAPI 3.1 export."
      icon={<Waypoints size={14} />}
      actions={
        <>
          <button type="button" className="secondary-button" onClick={() => void handleSeed()} disabled={busy}>
            <Sparkles size={14} /> Seed CRUD API
          </button>
          <button type="button" className="primary-button compact" onClick={() => downloadText('openapi.json', openApiJson, 'application/json')}>
            <Download size={14} /> Download OpenAPI
          </button>
        </>
      }
    >
      {error && <p className="form-error">{error}</p>}

      <div className="studio-two-col">
        <section className="panel">
          <div className="panel-heading"><h2>Add endpoint</h2></div>
          <form className="auth-form" onSubmit={handleAdd}>
            <div className="edit-grid">
              <label className="auth-field">
                <span>Method</span>
                <select value={method} onChange={(e) => setMethod(e.target.value as ApiEndpoint['method'])}>
                  <option value="GET">GET</option>
                  <option value="POST">POST</option>
                  <option value="PUT">PUT</option>
                  <option value="PATCH">PATCH</option>
                  <option value="DELETE">DELETE</option>
                </select>
              </label>
              <label className="auth-field">
                <span>Tag</span>
                <input value={tag} onChange={(e) => setTag(e.target.value)} />
              </label>
            </div>
            <label className="auth-field">
              <span>Path</span>
              <input value={path} onChange={(e) => setPath(e.target.value)} placeholder="/api/v1/resources/{id}" required />
            </label>
            <label className="auth-field">
              <span>Summary</span>
              <input value={summary} onChange={(e) => setSummary(e.target.value)} placeholder="Fetch item details" required />
            </label>
            <label className="auth-field">
              <span>Response codes <small>Comma-separated</small></span>
              <input value={codesText} onChange={(e) => setCodesText(e.target.value)} />
            </label>
            <label className="checkbox-row">
              <input type="checkbox" checked={authRequired} onChange={(e) => setAuthRequired(e.target.checked)} />
              <span>Require Bearer authentication</span>
            </label>
            <button className="primary-button compact" disabled={busy}>
              <Plus size={14} /> Add endpoint
            </button>
          </form>

          {data && data.endpoints.length > 0 && (
            <div className="endpoint-list">
              {data.endpoints.map((ep) => (
                <div className="endpoint-row" key={ep.id}>
                  <span className={`method-badge method-${ep.method.toLowerCase()}`}>{ep.method}</span>
                  <div className="endpoint-info">
                    <code>{ep.path}</code>
                    <span>{ep.summary} · {ep.auth_required ? 'Auth required' : 'Public'}</span>
                  </div>
                  <button type="button" className="icon-danger-btn" onClick={() => void handleRemove(ep.id)} aria-label="Remove endpoint">
                    <Trash2 size={13} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="panel">
          <div className="panel-heading">
            <h2>OpenAPI 3.1 Specification</h2>
            {data && <span className={`status-pill status-badge-${data.analysis.status}`}>{data.analysis.status}</span>}
          </div>
          {data?.analysis.errors.map((e, i) => <div key={i} className="finding-card severity-critical">{e}</div>)}
          {data?.analysis.warnings.map((w, i) => <div key={i} className="finding-card severity-medium">{w}</div>)}
          <div className="code-block-header">
            <span>openapi.json</span>
            <button
              type="button"
              className="secondary-button btn-xs"
              onClick={() => navigator.clipboard?.writeText(openApiJson).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1800); }).catch(() => undefined)}
            >
              <Copy size={12} /> {copied ? 'Copied' : 'Copy JSON'}
            </button>
          </div>
          <pre className="code-output">{openApiJson}</pre>
        </section>
      </div>
    </StudioShell>
  );
}

// =========================================================================
// 4. Testing Studio
// =========================================================================
export function TestingStudio() {
  const { projectId = '' } = useParams();
  const [data, setData] = useState<TestCasesResponse | null>(null);
  const [title, setTitle] = useState('');
  const [level, setLevel] = useState<TestCaseRecord['level']>('integration');
  const [priority, setPriority] = useState<TestCaseRecord['priority']>('high');
  const [expected, setExpected] = useState('');
  const [reqCode, setReqCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function load() {
    setError('');
    try {
      setData(await api.testCases(projectId));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to load test cases.');
    }
  }
  useEffect(() => {
    if (projectId) void load();
  }, [projectId]);

  async function handleGenerate() {
    setBusy(true); setError('');
    try {
      const result = await api.generateTestCases(projectId);
      setData({ cases: result.cases, coverage: result.coverage });
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to generate test plan.');
    } finally {
      setBusy(false);
    }
  }

  async function handleCreate(event: FormEvent) {
    event.preventDefault();
    setBusy(true); setError('');
    try {
      await api.createTestCase(projectId, {
        title: title.trim(),
        level,
        priority,
        expected_result: expected.trim(),
        linked_requirement_codes: reqCode.trim() ? [reqCode.trim()] : [],
      });
      setTitle('');
      setExpected('');
      setReqCode('');
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to create test case.');
    } finally {
      setBusy(false);
    }
  }

  async function handleStatus(id: string, status: TestCaseRecord['status']) {
    setError('');
    try {
      await api.updateTestCase(id, { status });
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to update status.');
    }
  }

  async function handleDelete(id: string) {
    setError('');
    try {
      await api.deleteTestCase(id);
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to delete test case.');
    }
  }

  return (
    <StudioShell
      projectId={projectId}
      activeTab="testing"
      title="Testing Studio"
      subtitle="Build test plans linked to project requirements, track execution status, and monitor coverage."
      icon={<FlaskConical size={14} />}
      actions={
        <button type="button" className="primary-button compact" onClick={() => void handleGenerate()} disabled={busy}>
          <Sparkles size={14} /> Generate from requirements
        </button>
      }
    >
      {error && <p className="form-error">{error}</p>}

      {data && (
        <div className="metric-row" style={{ marginBottom: 16 }}>
          <div className="metric-card"><span>Total cases</span><strong>{data.coverage.total_cases}</strong></div>
          <div className="metric-card"><span>Pass rate</span><strong>{data.coverage.pass_rate}%</strong></div>
          <div className="metric-card"><span>Req coverage</span><strong>{data.coverage.requirement_coverage_pct}%</strong></div>
          <div className="metric-card"><span>Failed / Blocked</span><strong>{data.coverage.failed} / {data.coverage.blocked}</strong></div>
        </div>
      )}

      <div className="studio-two-col">
        <section className="panel">
          <div className="panel-heading"><h2>Add test case</h2></div>
          <form className="auth-form" onSubmit={handleCreate}>
            <label className="auth-field">
              <span>Title</span>
              <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Rejects expired session tokens" required />
            </label>
            <div className="edit-grid">
              <label className="auth-field">
                <span>Level</span>
                <select value={level} onChange={(e) => setLevel(e.target.value as TestCaseRecord['level'])}>
                  <option value="unit">Unit</option>
                  <option value="integration">Integration</option>
                  <option value="e2e">End-to-end</option>
                  <option value="performance">Performance</option>
                </select>
              </label>
              <label className="auth-field">
                <span>Priority</span>
                <select value={priority} onChange={(e) => setPriority(e.target.value as TestCaseRecord['priority'])}>
                  <option value="critical">Critical</option>
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                </select>
              </label>
            </div>
            <label className="auth-field">
              <span>Linked requirement <small>Optional</small></span>
              <input value={reqCode} onChange={(e) => setReqCode(e.target.value)} placeholder="REQ-001" />
            </label>
            <label className="auth-field">
              <span>Expected result</span>
              <textarea rows={3} value={expected} onChange={(e) => setExpected(e.target.value)} placeholder="API returns 401 and prompts re-authentication." />
            </label>
            <button className="primary-button compact" disabled={busy}>
              <Plus size={14} /> Save test case
            </button>
          </form>
        </section>

        <section className="panel">
          <div className="panel-heading"><h2>Execution suite</h2></div>
          {!data || data.cases.length === 0 ? (
            <div className="empty-state compact-empty">
              <FlaskConical size={22} />
              <h2>No test cases yet</h2>
              <p>Click “Generate from requirements” or add your first case on the left.</p>
            </div>
          ) : (
            <div className="endpoint-list">
              {data.cases.map((tc) => (
                <div className="endpoint-row" key={tc.id}>
                  <span className="service-code-inline">{tc.code}</span>
                  <div className="endpoint-info">
                    <strong>{tc.title}</strong>
                    <span>{tc.level} · {tc.priority}{tc.linked_requirement_codes.length ? ` · ${tc.linked_requirement_codes.join(', ')}` : ''}</span>
                  </div>
                  <select className="inline-select" value={tc.status} onChange={(e) => void handleStatus(tc.id, e.target.value as TestCaseRecord['status'])}>
                    <option value="draft">Draft</option>
                    <option value="passed">Passed</option>
                    <option value="failed">Failed</option>
                    <option value="blocked">Blocked</option>
                  </select>
                  <button type="button" className="icon-danger-btn" onClick={() => void handleDelete(tc.id)} aria-label="Delete test case">
                    <Trash2 size={13} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </StudioShell>
  );
}

// =========================================================================
// 5. Security Analysis Studio
// =========================================================================
export function SecurityAnalysisStudio() {
  const { projectId = '' } = useParams();
  const [data, setData] = useState<SecurityResponse | null>(null);
  const [title, setTitle] = useState('');
  const [category, setCategory] = useState<SecurityFinding['category']>('authentication');
  const [severity, setSeverity] = useState<SecurityFinding['severity']>('high');
  const [recommendation, setRecommendation] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function load() {
    setError('');
    try {
      setData(await api.security(projectId));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to load security analysis.');
    }
  }
  useEffect(() => {
    if (projectId) void load();
  }, [projectId]);

  async function handleScan() {
    setBusy(true); setError('');
    try {
      setData(await api.scanSecurity(projectId));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to run security scan.');
    } finally {
      setBusy(false);
    }
  }

  async function handleCreate(event: FormEvent) {
    event.preventDefault();
    setBusy(true); setError('');
    try {
      await api.createSecurityFinding(projectId, {
        title: title.trim(),
        category,
        severity,
        recommendation: recommendation.trim() || undefined,
      });
      setTitle('');
      setRecommendation('');
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to record finding.');
    } finally {
      setBusy(false);
    }
  }

  async function handleStatus(id: string, status: SecurityFinding['status']) {
    setError('');
    try {
      await api.updateSecurityFinding(id, status);
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to update finding.');
    }
  }

  async function handleDelete(id: string) {
    setError('');
    try {
      await api.deleteSecurityFinding(id);
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Unable to delete finding.');
    }
  }

  return (
    <StudioShell
      projectId={projectId}
      activeTab="security"
      title="Security Analysis"
      subtitle="Scan project requirements, database schemas, and API specs for risks, then track mitigations."
      icon={<Shield size={14} />}
      actions={
        <button type="button" className="primary-button compact" onClick={() => void handleScan()} disabled={busy}>
          <Shield size={14} /> Run automated scan
        </button>
      }
    >
      {error && <p className="form-error">{error}</p>}

      {data && (
        <div className="metric-row" style={{ marginBottom: 16 }}>
          <div className="metric-card"><span>Open risks</span><strong>{data.summary.open}</strong></div>
          <div className="metric-card"><span>Critical</span><strong>{data.summary.critical}</strong></div>
          <div className="metric-card"><span>High</span><strong>{data.summary.high}</strong></div>
          <div className="metric-card"><span>Mitigated</span><strong>{data.summary.mitigated}</strong></div>
        </div>
      )}

      <div className="studio-two-col">
        <section className="panel">
          <div className="panel-heading"><h2>Log security finding</h2></div>
          <form className="auth-form" onSubmit={handleCreate}>
            <label className="auth-field">
              <span>Title</span>
              <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Missing brute-force throttle on login" required />
            </label>
            <div className="edit-grid">
              <label className="auth-field">
                <span>Category</span>
                <select value={category} onChange={(e) => setCategory(e.target.value as SecurityFinding['category'])}>
                  <option value="authentication">Authentication</option>
                  <option value="authorization">Authorization</option>
                  <option value="data_protection">Data protection</option>
                  <option value="input_validation">Input validation</option>
                  <option value="transport">Transport</option>
                  <option value="operations">Operations</option>
                </select>
              </label>
              <label className="auth-field">
                <span>Severity</span>
                <select value={severity} onChange={(e) => setSeverity(e.target.value as SecurityFinding['severity'])}>
                  <option value="critical">Critical</option>
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                </select>
              </label>
            </div>
            <label className="auth-field">
              <span>Recommendation</span>
              <textarea rows={3} value={recommendation} onChange={(e) => setRecommendation(e.target.value)} placeholder="Add per-IP and per-account rate limiting on /auth/login." />
            </label>
            <button className="primary-button compact" disabled={busy}>
              <Plus size={14} /> Add finding
            </button>
          </form>
        </section>

        <section className="panel">
          <div className="panel-heading"><h2>Findings &amp; mitigations</h2></div>
          {!data || data.findings.length === 0 ? (
            <div className="empty-state compact-empty">
              <Shield size={22} />
              <h2>No findings yet</h2>
              <p>Click “Run automated scan” to analyze your requirements, database, and API endpoints.</p>
            </div>
          ) : (
            <div className="finding-stack">
              {data.findings.map((finding) => (
                <div className={`finding-card severity-${finding.severity}`} key={finding.id}>
                  <div className="check-header">
                    <strong>{finding.title}</strong>
                    <div className="row-actions">
                      <select className="inline-select" value={finding.status} onChange={(e) => void handleStatus(finding.id, e.target.value as SecurityFinding['status'])}>
                        <option value="open">Open</option>
                        <option value="mitigated">Mitigated</option>
                        <option value="accepted">Accepted</option>
                      </select>
                      <button type="button" className="icon-danger-btn" onClick={() => void handleDelete(finding.id)} aria-label="Delete finding">
                        <Trash2 size={13} />
                      </button>
                    </div>
                  </div>
                  <div className="table-secondary">{finding.severity.toUpperCase()} · {finding.category.replace('_', ' ')} · {finding.source}</div>
                  <p style={{ margin: '6px 0 0', fontSize: 12 }}>{finding.recommendation}</p>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </StudioShell>
  );
}
