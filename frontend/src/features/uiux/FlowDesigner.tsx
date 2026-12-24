import {
  AlertTriangle,
  CheckCircle2,
  Clock3,
  Download,
  GitBranch,
  Link2,
  LoaderCircle,
  Plus,
  Redo2,
  Save,
  ShieldCheck,
  Trash2,
  Undo2,
  X,
} from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react';
import {
  api,
  type FlowNode,
  type FlowNodeType,
  type FlowValidationResult,
  type Requirement,
  type ScreenDesign,
  type UserFlow,
  type UserFlowSpecification,
  type UserFlowVersion,
} from '../../services/api';
import FlowOverview from './FlowOverview';
import {
  FLOW_NODE_TYPES,
  NODE_HEIGHT,
  NODE_WIDTH,
  addFlowEdge,
  addFlowNode,
  createStarterFlowSpecification,
  importScreensIntoFlow,
  removeFlowEdge,
  removeFlowNode,
  updateFlowEdge,
  updateFlowNode,
  validateFlowClient,
} from './flowModel';
import { formatUIUXError } from './viewModel';
import './flows.css';

type Props = {
  projectId: string;
  screens: ScreenDesign[];
  requirements: Requirement[];
  canEdit: boolean;
};

type FlowDraft = {
  id: string | null;
  status: UserFlow['status'];
  version: number | null;
  name: string;
  description: string;
  spec: UserFlowSpecification;
};

type FlowEditorState = {
  doc: FlowDraft;
  past: FlowDraft[];
  future: FlowDraft[];
  dirty: boolean;
};

type FlowSelection =
  | { kind: 'flow' }
  | { kind: 'node'; id: string }
  | { kind: 'edge'; id: string };

const MAX_HISTORY = 40;

function draftFromFlow(flow: UserFlow): FlowDraft {
  return {
    id: flow.id,
    status: flow.status,
    version: flow.version,
    name: flow.name,
    description: flow.description ?? '',
    spec: flow.specification,
  };
}

function newDraft(): FlowDraft {
  return {
    id: null,
    status: 'draft',
    version: null,
    name: 'Primary user journey',
    description: '',
    spec: createStarterFlowSpecification(),
  };
}

function parseRoles(raw: string): string[] {
  return raw.split(',').map((item) => item.trim()).filter(Boolean);
}

function edgeGeometry(source: FlowNode, target: FlowNode) {
  const sx = source.position.x + NODE_WIDTH;
  const sy = source.position.y + NODE_HEIGHT / 2;
  const tx = target.position.x;
  const ty = target.position.y + NODE_HEIGHT / 2;
  if (source.id === target.id) {
    const cx = source.position.x + NODE_WIDTH / 2;
    const topY = source.position.y;
    return {
      path: `M ${cx - 20} ${topY} C ${cx - 60} ${topY - 70}, ${cx + 60} ${topY - 70}, ${cx + 20} ${topY}`,
      midX: cx,
      midY: topY - 46,
    };
  }
  const dx = Math.max(60, Math.abs(tx - sx) * 0.45);
  const c1x = tx >= sx ? sx + dx : sx - dx;
  const c2x = tx >= sx ? tx - dx : tx + dx;
  return {
    path: `M ${sx} ${sy} C ${c1x} ${sy}, ${c2x} ${ty}, ${tx} ${ty}`,
    midX: (sx + tx) / 2,
    midY: (sy + ty) / 2 - 10,
  };
}

export default function FlowDesigner({ projectId, screens, requirements, canEdit }: Props) {
  const [flows, setFlows] = useState<UserFlow[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [editor, setEditor] = useState<FlowEditorState>({
    doc: newDraft(),
    past: [],
    future: [],
    dirty: false,
  });
  const [selection, setSelection] = useState<FlowSelection>({ kind: 'flow' });
  const [connectSourceId, setConnectSourceId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [validating, setValidating] = useState(false);
  const [serverValidation, setServerValidation] = useState<FlowValidationResult | null>(null);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [showVersions, setShowVersions] = useState(false);
  const [versions, setVersions] = useState<UserFlowVersion[]>([]);
  const [loadingVersions, setLoadingVersions] = useState(false);
  const dragRef = useRef<{ nodeId: string; startX: number; startY: number; originX: number; originY: number; moved: boolean } | null>(null);

  const { doc, past, future, dirty } = editor;
  const readOnly = !canEdit || (doc.id !== null && doc.status !== 'draft');
  const screenById = useMemo(() => new Map(screens.map((screen) => [screen.id, screen])), [screens]);
  const knownScreenIds = useMemo(() => screens.map((screen) => screen.id), [screens]);

  const liveValidation = useMemo(
    () => validateFlowClient(doc.spec, knownScreenIds),
    [doc.spec, knownScreenIds],
  );
  const activeValidation = serverValidation && !dirty ? serverValidation : liveValidation;

  const warningNodeIds = useMemo(() => {
    const ids = new Set<string>();
    for (const finding of activeValidation.findings) {
      if (finding.node_id) ids.add(finding.node_id);
    }
    return ids;
  }, [activeValidation]);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setLoadError('');
    void api.userFlows(projectId, controller.signal).then((items) => {
      if (controller.signal.aborted) return;
      setFlows(items);
      if (items.length > 0) {
        setEditor({ doc: draftFromFlow(items[0]), past: [], future: [], dirty: false });
      } else {
        setEditor({ doc: newDraft(), past: [], future: [], dirty: false });
      }
      setServerValidation(null);
    }).catch((err: unknown) => {
      if (!controller.signal.aborted) {
        setLoadError(formatUIUXError(err, 'Unable to load user flows.'));
      }
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false);
    });
    return () => controller.abort();
  }, [projectId]);

  const commitChange = useCallback((updater: (current: FlowDraft) => FlowDraft) => {
    setEditor((state) => ({
      doc: updater(state.doc),
      past: [...state.past.slice(-(MAX_HISTORY - 1)), state.doc],
      future: [],
      dirty: true,
    }));
    setMessage('');
    setError('');
  }, []);

  const handleUndo = useCallback(() => {
    setEditor((state) => {
      if (state.past.length === 0) return state;
      return {
        doc: state.past[state.past.length - 1],
        past: state.past.slice(0, -1),
        future: [state.doc, ...state.future.slice(0, MAX_HISTORY - 1)],
        dirty: true,
      };
    });
    setMessage('');
  }, []);

  const handleRedo = useCallback(() => {
    setEditor((state) => {
      if (state.future.length === 0) return state;
      return {
        doc: state.future[0],
        past: [...state.past.slice(-(MAX_HISTORY - 1)), state.doc],
        future: state.future.slice(1),
        dirty: true,
      };
    });
    setMessage('');
  }, []);

  function selectFlow(flowId: string) {
    if (dirty && !window.confirm('Discard unsaved flow changes and switch?')) return;
    if (flowId === '__new__') {
      setEditor({ doc: newDraft(), past: [], future: [], dirty: true });
    } else {
      const target = flows.find((item) => item.id === flowId);
      if (!target) return;
      setEditor({ doc: draftFromFlow(target), past: [], future: [], dirty: false });
    }
    setSelection({ kind: 'flow' });
    setConnectSourceId(null);
    setServerValidation(null);
    setError('');
    setMessage('');
    setShowVersions(false);
  }

  function handleAddNode(type: FlowNodeType) {
    if (readOnly) return;
    const result = addFlowNode(doc.spec, type);
    commitChange((current) => ({ ...current, spec: result.spec }));
    setSelection({ kind: 'node', id: result.nodeId });
  }

  function handleImportFromScreens() {
    if (readOnly || screens.length === 0) return;
    if (doc.spec.nodes.length > 0 && !window.confirm('Replace the current flow canvas with nodes and transitions imported from screen specifications?')) return;
    const imported = importScreensIntoFlow(screens);
    commitChange((current) => ({ ...current, spec: imported }));
    setSelection({ kind: 'flow' });
    setMessage(`Imported ${screens.length} screen(s) and stored navigation links.`);
  }

  function handleNodePointerDown(event: ReactPointerEvent<HTMLDivElement>, node: FlowNode) {
    if (readOnly || connectSourceId) return;
    if ((event.target as HTMLElement).closest('button')) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    dragRef.current = {
      nodeId: node.id,
      startX: event.clientX,
      startY: event.clientY,
      originX: node.position.x,
      originY: node.position.y,
      moved: false,
    };
  }

  function handleNodePointerMove(event: ReactPointerEvent<HTMLDivElement>) {
    const drag = dragRef.current;
    if (!drag) return;
    const dx = event.clientX - drag.startX;
    const dy = event.clientY - drag.startY;
    if (Math.abs(dx) > 2 || Math.abs(dy) > 2) drag.moved = true;
    const nextX = Math.max(0, drag.originX + dx);
    const nextY = Math.max(0, drag.originY + dy);
    setEditor((state) => ({
      ...state,
      dirty: drag.moved ? true : state.dirty,
      doc: {
        ...state.doc,
        spec: updateFlowNode(state.doc.spec, drag.nodeId, { position: { x: nextX, y: nextY } }),
      },
    }));
  }

  function handleNodePointerUp() {
    dragRef.current = null;
  }

  function handleNodeClick(node: FlowNode) {
    if (connectSourceId) {
      if (connectSourceId !== node.id) {
        const result = addFlowEdge(doc.spec, connectSourceId, node.id, { label: 'Next' });
        commitChange((current) => ({ ...current, spec: result.spec }));
        if (result.edgeId) setSelection({ kind: 'edge', id: result.edgeId });
      }
      setConnectSourceId(null);
      return;
    }
    setSelection({ kind: 'node', id: node.id });
  }

  async function handleSave() {
    if (readOnly || saving) return;
    const name = doc.name.trim();
    if (!name) {
      setError('Flow name cannot be blank.');
      return;
    }
    setSaving(true);
    setError('');
    setMessage('');
    try {
      const description = doc.description.trim() || null;
      const saved = doc.id === null
        ? await api.createUserFlow(projectId, { name, description, specification: doc.spec })
        : await api.updateUserFlow(doc.id, { name, description, specification: doc.spec });
      setFlows((current) => {
        const exists = current.some((item) => item.id === saved.id);
        return exists ? current.map((item) => (item.id === saved.id ? saved : item)) : [saved, ...current];
      });
      setEditor({ doc: draftFromFlow(saved), past: [], future: [], dirty: false });
      setServerValidation(null);
      setMessage(doc.id === null ? 'Flow draft created.' : `Saved version v${saved.version}.`);
    } catch (err: unknown) {
      setError(formatUIUXError(err, 'Could not save user flow.'));
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete() {
    if (!doc.id || readOnly || saving) return;
    if (!window.confirm(`Delete draft flow "${doc.name}"? This cannot be undone.`)) return;
    setSaving(true);
    setError('');
    try {
      await api.deleteUserFlow(doc.id);
      const remaining = flows.filter((item) => item.id !== doc.id);
      setFlows(remaining);
      setEditor({ doc: remaining[0] ? draftFromFlow(remaining[0]) : newDraft(), past: [], future: [], dirty: false });
      setSelection({ kind: 'flow' });
      setServerValidation(null);
      setMessage('Draft flow deleted.');
    } catch (err: unknown) {
      setError(formatUIUXError(err, 'Could not delete user flow.'));
    } finally {
      setSaving(false);
    }
  }

  async function handleServerValidate() {
    if (!doc.id || validating) return;
    setValidating(true);
    setError('');
    try {
      const result = await api.validateUserFlow(doc.id, dirty ? doc.spec : undefined);
      setServerValidation(result);
      setMessage(`Server validation finished: ${result.status}.`);
    } catch (err: unknown) {
      setError(formatUIUXError(err, 'Validation request failed.'));
    } finally {
      setValidating(false);
    }
  }

  async function toggleVersions() {
    if (!doc.id) return;
    const next = !showVersions;
    setShowVersions(next);
    if (!next) return;
    setLoadingVersions(true);
    try {
      setVersions(await api.userFlowVersions(doc.id));
    } catch (err: unknown) {
      setError(formatUIUXError(err, 'Could not load version history.'));
    } finally {
      setLoadingVersions(false);
    }
  }

  const nodeMap = useMemo(() => new Map(doc.spec.nodes.map((node) => [node.id, node])), [doc.spec.nodes]);
  const selectedNode = selection.kind === 'node' ? nodeMap.get(selection.id) ?? null : null;
  const selectedEdge = selection.kind === 'edge' ? doc.spec.edges.find((edge) => edge.id === selection.id) ?? null : null;

  const canvasBounds = useMemo(() => {
    const maxX = doc.spec.nodes.reduce((acc, node) => Math.max(acc, node.position.x + NODE_WIDTH + 160), 1000);
    const maxY = doc.spec.nodes.reduce((acc, node) => Math.max(acc, node.position.y + NODE_HEIGHT + 160), 620);
    return { width: maxX, height: maxY };
  }, [doc.spec.nodes]);

  if (loading) {
    return (
      <section className="uiux-page-panel">
        <div className="uiux-loading-state"><span className="uiux-spinner" /><p>Loading user flows...</p></div>
      </section>
    );
  }

  return (
    <div className="uf-container">
      <section className="uf-designer" aria-label="User journey and flow designer">
        <header className="uf-toolbar">
          <div className="uf-toolbar-group">
            <select
              aria-label="Select user flow"
              className="uf-select"
              value={doc.id ?? '__new__'}
              onChange={(event) => selectFlow(event.target.value)}
            >
              {doc.id === null && <option value="__new__">New flow: {doc.name || 'Untitled'}</option>}
              {flows.map((flow) => (
                <option key={flow.id} value={flow.id}>
                  {flow.name} · v{flow.version} ({flow.status.replace('_', ' ')})
                </option>
              ))}
            </select>
            <input
              aria-label="Flow name"
              className="uf-input"
              value={doc.name}
              disabled={readOnly}
              maxLength={200}
              placeholder="Flow name"
              onChange={(event) => commitChange((current) => ({ ...current, name: event.target.value }))}
            />
            {canEdit && (
              <button type="button" className="uf-btn" onClick={() => selectFlow('__new__')}>
                <Plus size={13} /> New
              </button>
            )}
            {canEdit && !readOnly && screens.length > 0 && (
              <button type="button" className="uf-btn" onClick={handleImportFromScreens} title="Populate nodes and links from screen specifications">
                <Download size={13} /> Import screens
              </button>
            )}
          </div>

          <div className="uf-toolbar-group">
            <button type="button" className="uf-icon-btn" aria-label="Undo" disabled={past.length === 0 || readOnly} onClick={handleUndo}>
              <Undo2 size={14} />
            </button>
            <button type="button" className="uf-icon-btn" aria-label="Redo" disabled={future.length === 0 || readOnly} onClick={handleRedo}>
              <Redo2 size={14} />
            </button>
            {doc.id && (
              <button type="button" className="uf-btn" disabled={validating} onClick={() => void handleServerValidate()}>
                {validating ? <LoaderCircle size={13} className="uiux-spin" /> : <ShieldCheck size={13} />}
                Validate
              </button>
            )}
            {doc.id && (
              <button type="button" className={`uf-btn ${showVersions ? 'is-active' : ''}`} onClick={() => void toggleVersions()}>
                <Clock3 size={13} /> History
              </button>
            )}
            {doc.id && !readOnly && (
              <button type="button" className="uf-icon-btn uf-btn is-danger" aria-label="Delete draft flow" disabled={saving} onClick={() => void handleDelete()}>
                <Trash2 size={13} />
              </button>
            )}
            <button
              type="button"
              className="uiux-button uiux-button-primary"
              disabled={readOnly || saving || (!dirty && doc.id !== null)}
              onClick={() => void handleSave()}
            >
              {saving ? <LoaderCircle size={13} className="uiux-spin" /> : <Save size={13} />}
              {doc.id === null ? 'Create flow' : 'Save draft'}
            </button>
          </div>
        </header>

        {loadError && <div className="uf-status-bar is-err" role="alert">{loadError}</div>}
        {(error || message || connectSourceId) && (
          <div className={`uf-status-bar ${error ? 'is-err' : connectSourceId ? 'is-info' : 'is-ok'}`} role="status">
            <span>
              {error ? error : connectSourceId ? 'Connect mode: click any target node on the canvas to create a transition.' : message}
            </span>
            {connectSourceId && (
              <button type="button" className="uf-btn" onClick={() => setConnectSourceId(null)}>
                <X size={12} /> Cancel
              </button>
            )}
          </div>
        )}

        <div className={`uf-status-bar ${activeValidation.status === 'invalid' ? 'is-err' : activeValidation.status === 'warning' ? 'is-warn' : 'is-ok'}`}>
          <span>
            {activeValidation.status === 'valid'
              ? <><CheckCircle2 size={13} /> Flow checks passed</>
              : <><AlertTriangle size={13} /> {activeValidation.errors.length} error(s) · {activeValidation.warnings.length} warning(s)</>}
          </span>
          <div className="uf-metrics">
            <span>{activeValidation.summary.node_count} nodes</span>
            <span>{activeValidation.summary.edge_count} edges</span>
            {activeValidation.summary.unreachable_node_ids.length > 0 && <span>{activeValidation.summary.unreachable_node_ids.length} unreachable</span>}
            {activeValidation.summary.dead_end_node_ids.length > 0 && <span>{activeValidation.summary.dead_end_node_ids.length} dead end(s)</span>}
            {activeValidation.summary.cycle_detected && <span>Loop detected</span>}
          </div>
        </div>

        {showVersions && (
          <div className="uf-versions">
            <strong>Flow version history</strong>
            {loadingVersions ? <span className="uiux-muted">Loading versions...</span> : versions.length === 0 ? (
              <span className="uiux-muted">No versions found.</span>
            ) : (
              versions.map((ver) => (
                <div key={ver.id} className="uf-version-row">
                  <span><strong>v{ver.version}</strong> · {(ver.snapshot.status as string) ?? 'draft'}</span>
                  <time dateTime={ver.created_at}>{new Date(ver.created_at).toLocaleString()}</time>
                </div>
              ))
            )}
          </div>
        )}

        <div className="uf-workspace">
          <aside className="uf-palette" aria-label="Add flow steps">
            <h4>Add step</h4>
            {FLOW_NODE_TYPES.map((item) => (
              <button
                key={item.type}
                type="button"
                className="uf-node-btn"
                disabled={readOnly}
                onClick={() => handleAddNode(item.type)}
              >
                <strong><i className={`uf-type-dot t-${item.type}`} />{item.label}</strong>
                <span>{item.description}</span>
              </button>
            ))}
            {readOnly && (
              <p className="uiux-muted" style={{ fontSize: 9, margin: 0 }}>
                {!canEdit ? 'Read-only access.' : `Status "${doc.status.replace('_', ' ')}" is read-only.`}
              </p>
            )}
          </aside>

          <div
            className="uf-canvas-wrap"
            onClick={(event) => {
              if (event.target === event.currentTarget) {
                setSelection({ kind: 'flow' });
                setConnectSourceId(null);
              }
            }}
          >
            <div
              className="uf-canvas-stage"
              style={{ width: canvasBounds.width, height: canvasBounds.height }}
              onClick={(event) => {
                if (event.target === event.currentTarget) {
                  setSelection({ kind: 'flow' });
                  setConnectSourceId(null);
                }
              }}
            >
              <svg className="uf-edges-layer" width={canvasBounds.width} height={canvasBounds.height}>
                <defs>
                  <marker id="uf-arrow" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
                    <polygon points="0 0, 10 3.5, 0 7" fill="#94a3b8" />
                  </marker>
                  <marker id="uf-arrow-active" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
                    <polygon points="0 0, 10 3.5, 0 7" fill="#a78bfa" />
                  </marker>
                </defs>
                {doc.spec.edges.map((edge) => {
                  const source = nodeMap.get(edge.source_node_id);
                  const target = nodeMap.get(edge.target_node_id);
                  if (!source || !target) return null;
                  const { path } = edgeGeometry(source, target);
                  const isSelected = selection.kind === 'edge' && selection.id === edge.id;
                  return (
                    <g key={edge.id}>
                      <path
                        d={path}
                        className="uf-edge-hit"
                        onClick={(event) => {
                          event.stopPropagation();
                          setSelection({ kind: 'edge', id: edge.id });
                        }}
                      />
                      <path
                        d={path}
                        className={`uf-edge-path ${isSelected ? 'is-selected' : edge.is_default ? 'is-default' : ''}`}
                        markerEnd={isSelected ? 'url(#uf-arrow-active)' : 'url(#uf-arrow)'}
                      />
                    </g>
                  );
                })}
              </svg>

              {doc.spec.edges.map((edge) => {
                const source = nodeMap.get(edge.source_node_id);
                const target = nodeMap.get(edge.target_node_id);
                if (!source || !target) return null;
                const { midX, midY } = edgeGeometry(source, target);
                const isSelected = selection.kind === 'edge' && selection.id === edge.id;
                const label = edge.label || edge.condition || (edge.is_default ? 'default' : '→');
                return (
                  <button
                    key={`lbl-${edge.id}`}
                    type="button"
                    className={`uf-edge-label ${isSelected ? 'is-selected' : ''}`}
                    style={{ left: midX, top: midY }}
                    onClick={(event) => {
                      event.stopPropagation();
                      setSelection({ kind: 'edge', id: edge.id });
                    }}
                  >
                    {label}
                  </button>
                );
              })}

              {doc.spec.nodes.map((node) => {
                const isSelected = selection.kind === 'node' && selection.id === node.id;
                const isSource = connectSourceId === node.id;
                const isTarget = Boolean(connectSourceId && connectSourceId !== node.id);
                const linkedScreen = node.screen_id ? screenById.get(node.screen_id) : undefined;
                return (
                  <div
                    key={node.id}
                    className={`uf-node type-${node.type} ${isSelected ? 'is-selected' : ''} ${isSource ? 'is-connect-source' : ''} ${isTarget ? 'is-connect-target' : ''} ${warningNodeIds.has(node.id) ? 'is-warn' : ''}`}
                    style={{ left: node.position.x, top: node.position.y }}
                    onPointerDown={(event) => handleNodePointerDown(event, node)}
                    onPointerMove={handleNodePointerMove}
                    onPointerUp={handleNodePointerUp}
                    onClick={(event) => {
                      event.stopPropagation();
                      handleNodeClick(node);
                    }}
                  >
                    <div className="uf-node-top">
                      <span className="uf-node-kind">{node.type}</span>
                      {!readOnly && (
                        <button
                          type="button"
                          className="uf-node-connect"
                          title="Connect transition to another node"
                          onClick={(event) => {
                            event.stopPropagation();
                            setConnectSourceId(connectSourceId === node.id ? null : node.id);
                          }}
                        >
                          <Link2 size={10} /> Link
                        </button>
                      )}
                    </div>
                    <strong>{node.label}</strong>
                    <small>{linkedScreen ? `Screen: ${linkedScreen.name}` : node.description || node.external_system || node.id}</small>
                  </div>
                );
              })}
            </div>
          </div>

          <aside className="uf-inspector" aria-label="Flow inspector">
            {selectedNode ? (
              <>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <h4>Node · {selectedNode.type}</h4>
                  {!readOnly && (
                    <button
                      type="button"
                      className="uf-icon-btn uf-btn is-danger"
                      aria-label="Delete node"
                      onClick={() => {
                        commitChange((current) => ({ ...current, spec: removeFlowNode(current.spec, selectedNode.id) }));
                        setSelection({ kind: 'flow' });
                      }}
                    >
                      <Trash2 size={13} />
                    </button>
                  )}
                </div>
                <label className="uf-field">
                  <span>Label</span>
                  <input
                    value={selectedNode.label}
                    disabled={readOnly}
                    onChange={(e) => commitChange((c) => ({ ...c, spec: updateFlowNode(c.spec, selectedNode.id, { label: e.target.value }) }))}
                  />
                </label>
                <label className="uf-field">
                  <span>Type</span>
                  <select
                    value={selectedNode.type}
                    disabled={readOnly}
                    onChange={(e) => commitChange((c) => ({ ...c, spec: updateFlowNode(c.spec, selectedNode.id, { type: e.target.value as FlowNodeType }) }))}
                  >
                    {FLOW_NODE_TYPES.map((item) => <option key={item.type} value={item.type}>{item.label}</option>)}
                  </select>
                </label>
                {selectedNode.type === 'screen' && (
                  <label className="uf-field">
                    <span>Linked screen</span>
                    <select
                      value={selectedNode.screen_id ?? ''}
                      disabled={readOnly}
                      onChange={(e) => {
                        const screenId = e.target.value || null;
                        const screen = screenId ? screenById.get(screenId) : undefined;
                        commitChange((c) => ({
                          ...c,
                          spec: updateFlowNode(c.spec, selectedNode.id, {
                            screen_id: screenId,
                            ...(screen ? { label: screen.name } : {}),
                          }),
                        }));
                      }}
                    >
                      <option value="">Not linked</option>
                      {screens.map((screen) => (
                        <option key={screen.id} value={screen.id}>{screen.name}</option>
                      ))}
                    </select>
                  </label>
                )}
                {selectedNode.type === 'external' && (
                  <label className="uf-field">
                    <span>External system</span>
                    <input
                      value={selectedNode.external_system ?? ''}
                      disabled={readOnly}
                      placeholder="e.g. Stripe Checkout"
                      onChange={(e) => commitChange((c) => ({ ...c, spec: updateFlowNode(c.spec, selectedNode.id, { external_system: e.target.value || null }) }))}
                    />
                  </label>
                )}
                <label className="uf-field">
                  <span>Description</span>
                  <textarea
                    rows={2}
                    value={selectedNode.description ?? ''}
                    disabled={readOnly}
                    onChange={(e) => commitChange((c) => ({ ...c, spec: updateFlowNode(c.spec, selectedNode.id, { description: e.target.value || null }) }))}
                  />
                </label>
                <label className="uf-field">
                  <span>Allowed roles (comma-separated)</span>
                  <input
                    value={selectedNode.allowed_roles.join(', ')}
                    disabled={readOnly}
                    placeholder="editor, admin"
                    onChange={(e) => commitChange((c) => ({ ...c, spec: updateFlowNode(c.spec, selectedNode.id, { allowed_roles: parseRoles(e.target.value) }) }))}
                  />
                </label>
                {!readOnly && doc.spec.nodes.length > 1 && (
                  <button
                    type="button"
                    className="uf-btn"
                    onClick={() => setConnectSourceId(selectedNode.id)}
                  >
                    <GitBranch size={13} /> Connect from this step
                  </button>
                )}
              </>
            ) : selectedEdge ? (
              <>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <h4>Transition</h4>
                  {!readOnly && (
                    <button
                      type="button"
                      className="uf-icon-btn uf-btn is-danger"
                      aria-label="Delete transition"
                      onClick={() => {
                        commitChange((current) => ({ ...current, spec: removeFlowEdge(current.spec, selectedEdge.id) }));
                        setSelection({ kind: 'flow' });
                      }}
                    >
                      <Trash2 size={13} />
                    </button>
                  )}
                </div>
                <label className="uf-field">
                  <span>Label</span>
                  <input
                    value={selectedEdge.label}
                    disabled={readOnly}
                    onChange={(e) => commitChange((c) => ({ ...c, spec: updateFlowEdge(c.spec, selectedEdge.id, { label: e.target.value }) }))}
                  />
                </label>
                <label className="uf-field">
                  <span>Trigger</span>
                  <input
                    value={selectedEdge.trigger ?? ''}
                    disabled={readOnly}
                    placeholder="e.g. Clicks Submit"
                    onChange={(e) => commitChange((c) => ({ ...c, spec: updateFlowEdge(c.spec, selectedEdge.id, { trigger: e.target.value || null }) }))}
                  />
                </label>
                <label className="uf-field">
                  <span>Condition</span>
                  <input
                    value={selectedEdge.condition ?? ''}
                    disabled={readOnly}
                    placeholder="e.g. form is valid"
                    onChange={(e) => commitChange((c) => ({ ...c, spec: updateFlowEdge(c.spec, selectedEdge.id, { condition: e.target.value || null }) }))}
                  />
                </label>
                <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 10, color: '#cbd5e1' }}>
                  <input
                    type="checkbox"
                    disabled={readOnly}
                    checked={selectedEdge.is_default}
                    onChange={(e) => commitChange((c) => ({ ...c, spec: updateFlowEdge(c.spec, selectedEdge.id, { is_default: e.target.checked }) }))}
                  />
                  Default branch
                </label>
                <label className="uf-field">
                  <span>Allowed roles (comma-separated)</span>
                  <input
                    value={selectedEdge.allowed_roles.join(', ')}
                    disabled={readOnly}
                    onChange={(e) => commitChange((c) => ({ ...c, spec: updateFlowEdge(c.spec, selectedEdge.id, { allowed_roles: parseRoles(e.target.value) }) }))}
                  />
                </label>
              </>
            ) : (
              <>
                <h4>Journey details</h4>
                <label className="uf-field">
                  <span>Persona</span>
                  <input
                    value={doc.spec.persona ?? ''}
                    disabled={readOnly}
                    placeholder="e.g. Returning customer"
                    onChange={(e) => commitChange((c) => ({ ...c, spec: { ...c.spec, persona: e.target.value || null } }))}
                  />
                </label>
                <label className="uf-field">
                  <span>Goal</span>
                  <textarea
                    rows={2}
                    value={doc.spec.goal ?? ''}
                    disabled={readOnly}
                    placeholder="What should the user achieve?"
                    onChange={(e) => commitChange((c) => ({ ...c, spec: { ...c.spec, goal: e.target.value || null } }))}
                  />
                </label>
                <label className="uf-field">
                  <span>Description</span>
                  <textarea
                    rows={2}
                    value={doc.description}
                    disabled={readOnly}
                    onChange={(e) => commitChange((c) => ({ ...c, description: e.target.value }))}
                  />
                </label>
                {requirements.length > 0 && (
                  <div className="uf-field">
                    <span>Linked requirements</span>
                    <div style={{ display: 'grid', gap: 4, maxHeight: 130, overflow: 'auto' }}>
                      {requirements.map((req) => {
                        const checked = doc.spec.source_requirement_ids.includes(req.id);
                        return (
                          <label key={req.id} style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 9.5, color: '#cbd5e1' }}>
                            <input
                              type="checkbox"
                              disabled={readOnly}
                              checked={checked}
                              onChange={(e) => {
                                const next = new Set(doc.spec.source_requirement_ids);
                                if (e.target.checked) next.add(req.id);
                                else next.delete(req.id);
                                commitChange((c) => ({ ...c, spec: { ...c.spec, source_requirement_ids: [...next] } }));
                              }}
                            />
                            <span>{req.requirement_code}: {req.title}</span>
                          </label>
                        );
                      })}
                    </div>
                  </div>
                )}
              </>
            )}

            <div style={{ borderTop: '1px solid #192942', paddingTop: 9 }}>
              <h4>Validation findings ({activeValidation.findings.length})</h4>
              {activeValidation.findings.length === 0 ? (
                <p className="uiux-muted" style={{ fontSize: 9.5, margin: '6px 0 0' }}>No issues detected.</p>
              ) : (
                <div className="uf-findings">
                  {activeValidation.findings.map((finding, idx) => (
                    <div key={`${finding.rule_id}-${idx}`} className={`uf-finding sev-${finding.severity}`}>
                      <span>{finding.message}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </aside>
        </div>
      </section>

      <FlowOverview screens={screens} />
    </div>
  );
}
