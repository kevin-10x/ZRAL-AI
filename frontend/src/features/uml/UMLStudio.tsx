import { memo, useCallback, useEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent, type ReactNode, type WheelEvent as ReactWheelEvent } from 'react';
import { ArrowDownToLine, ArrowLeft, ArrowRightLeft, Check, ChevronDown, CircleAlert, Clock3, GitBranch, Image, LoaderCircle, Plus, Redo2, RotateCcw, Save, ShieldCheck, Undo2, ZoomIn, ZoomOut } from 'lucide-react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api, ApiError, type ArchitectureRecord, type Diagram, type DiagramVersion, type Project, type Requirement, type UMLValidationResult } from '../../services/api';
import { addElement, addNestedItem, cloneSpec, createRelationship, metadataWithPositions, object, paletteFor, positionsFromMetadata, records, removeElement, removeRelationship, text, toMermaid, toVisualModel, updateElement, updateNestedItem, updateRelationship, validateLocally, type DiagramSpec, type Position, type UMLType, type VisualEdge, type VisualElement, type VisualModel } from './diagramAdapter';
import { createHistory, redoChange, recordChange, undoChange, type DiagramHistory } from './diagramHistory';

type EditorDocument = { name: string; description: string; specification: DiagramSpec; metadata_json: Record<string, unknown> };
type Selection = { kind: 'element' | 'edge'; id: string } | null;
type Gesture = { kind: 'move' | 'pan'; id?: string; startX: number; startY: number; originX: number; originY: number };
type ValidationView = { result: UMLValidationResult | null; localErrors: string[]; error: string };
const umlTypes = new Set<UMLType>(['use_case', 'class', 'sequence', 'activity', 'component', 'deployment']);

export default function UMLStudio() {
  const { projectId = '', diagramId = '' } = useParams();
  const navigate = useNavigate();
  const svgRef = useRef<SVGSVGElement>(null);
  const gestureRef = useRef<Gesture | null>(null);
  const baselineRef = useRef<EditorDocument | null>(null);
  const [project, setProject] = useState<Project | null>(null);
  const [diagram, setDiagram] = useState<Diagram | null>(null);
  const [architecture, setArchitecture] = useState<ArchitectureRecord | null>(null);
  const [architectureLoadError, setArchitectureLoadError] = useState('');
  const [requirements, setRequirements] = useState<Requirement[]>([]);
  const [versions, setVersions] = useState<DiagramVersion[]>([]);
  const [history, setHistory] = useState<DiagramHistory<EditorDocument> | null>(null);
  const document = history?.present ?? null;
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [saving, setSaving] = useState(false);
  const [validating, setValidating] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [selection, setSelection] = useState<Selection>(null);
  const [connectMode, setConnectMode] = useState(false);
  const [connectSource, setConnectSource] = useState('');
  const [validation, setValidation] = useState<ValidationView>({ result: null, localErrors: [], error: '' });
  const [camera, setCamera] = useState({ x: 0, y: 0, zoom: 1 });
  const [dragPreview, setDragPreview] = useState<Position | null>(null);
  const [savingError, setSavingError] = useState('');
  const [exportOpen, setExportOpen] = useState(false);

  const type = diagram && umlTypes.has(diagram.diagram_type as UMLType) ? diagram.diagram_type as UMLType : null;
  const model = useMemo(() => document && type ? toVisualModel(type, document.specification, positionsFromMetadata(document.metadata_json)) : null, [document, type]);
  const currentPositions = useMemo(() => document ? positionsFromMetadata(document.metadata_json) : {}, [document]);
  const activeElement = selection?.kind === 'element' ? model?.elements.find((item) => item.id === selection.id) ?? null : null;
  const activeEdge = selection?.kind === 'edge' ? model?.edges.find((item) => item.id === selection.id) ?? null : null;
  const canEdit = Boolean(project && diagram && project.workspace_role !== 'viewer' && diagram.status !== 'approved');
  const dirty = Boolean(document && baselineRef.current && JSON.stringify(document) !== JSON.stringify(baselineRef.current));
  const mermaidSource = document && type ? toMermaid(type, document.specification) : null;
  const linkedRequirements = document ? stringValues(document.specification.source_requirement_ids) : [];

  const load = useCallback(async (confirmDiscard = false) => {
    if (confirmDiscard && dirty && !window.confirm('Discard your unsaved diagram changes and reload the latest server version?')) return;
    setLoading(true);
    setLoadError('');
    setSavingError('');
    try {
      const [loadedProject, loadedDiagram, loadedVersions, loadedRequirements] = await Promise.all([
        api.project(projectId), api.diagram(diagramId), api.diagramVersions(diagramId), api.requirements(projectId),
      ]);
      if (loadedDiagram.project_id !== projectId) throw new Error('This diagram does not belong to the selected project.');
      const editorDocument = documentFromDiagram(loadedDiagram);
      setProject(loadedProject);
      setDiagram(loadedDiagram);
      setVersions(loadedVersions);
      setRequirements(loadedRequirements);
      setHistory(createHistory(editorDocument));
      baselineRef.current = structuredClone(editorDocument);
      setSelection(null);
      setValidation({ result: savedValidation(loadedDiagram.validation_results[0]), localErrors: [], error: '' });
      setDragPreview(null);
      setArchitectureLoadError('');
      if (loadedDiagram.architecture_id) {
        try { setArchitecture(await api.architecture(loadedDiagram.architecture_id)); }
        catch (caught) {
          setArchitecture(null);
          setArchitectureLoadError(caught instanceof ApiError ? apiErrorMessage(caught) : 'Architecture details could not be loaded.');
        }
      } else setArchitecture(null);
      setCamera({ x: 0, y: 0, zoom: 1 });
    } catch (caught) {
      setLoadError(caught instanceof ApiError ? apiErrorMessage(caught) : caught instanceof Error ? caught.message : 'Unable to load this diagram.');
    } finally { setLoading(false); }
  }, [diagramId, dirty, projectId]);

  useEffect(() => { void load(); }, [projectId, diagramId]);

  useEffect(() => {
    if (!dirty) return;
    const preventClose = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ''; };
    window.addEventListener('beforeunload', preventClose);
    return () => window.removeEventListener('beforeunload', preventClose);
  }, [dirty]);

  useEffect(() => {
    const handleShortcut = (event: KeyboardEvent) => {
      const target = event.target;
      if (target instanceof HTMLElement && (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName))) return;
      if (!(event.metaKey || event.ctrlKey)) return;
      if (event.key.toLowerCase() === 'z' && event.shiftKey) { event.preventDefault(); redo(); }
      else if (event.key.toLowerCase() === 'z') { event.preventDefault(); undo(); }
      else if (event.key.toLowerCase() === 'y') { event.preventDefault(); redo(); }
    };
    window.addEventListener('keydown', handleShortcut);
    return () => window.removeEventListener('keydown', handleShortcut);
  });

  const commit = useCallback((next: EditorDocument) => {
    if (!history) return;
    setHistory(recordChange(history, next));
    setValidation((current) => ({ ...current, result: null, localErrors: [], error: '' }));
  }, [history]);

  const changeDiagram = useCallback((fields: Partial<EditorDocument>) => {
    if (document) commit({ ...document, ...fields });
  }, [commit, document]);

  function undo() {
    if (!history?.past.length) return;
    setHistory(undoChange(history));
    setSelection(null);
  }

  function redo() {
    if (!history?.future.length) return;
    setHistory(redoChange(history));
    setSelection(null);
  }

  function changeElement(element: VisualElement, field: string, value: unknown) {
    if (document) changeDiagram({ specification: updateElement(document.specification, element.id, field, value) });
  }

  async function save() {
    if (!document || !diagram || !canEdit || saving) return;
    if (!type) return;
    const localErrors = [
      ...(!document.name.trim() ? ['Diagram title cannot be empty.'] : []),
      ...validateLocally(type, document.specification).filter((error) => !error.includes('require at least one')),
    ];
    if (localErrors.length) {
      setValidation({ result: null, localErrors, error: 'Resolve structural errors before saving.' });
      return;
    }
    setSaving(true);
    setSavingError('');
    try {
      const saved = await api.updateDiagram(diagram.id, {
        name: document.name.trim(),
        description: document.description.trim() || null,
        specification: document.specification,
        mermaid_source: mermaidSource,
        metadata_json: document.metadata_json,
        validation_results: [],
      });
      let canonical = saved;
      try {
        const [reloaded, latestVersions] = await Promise.all([api.diagram(diagram.id), api.diagramVersions(diagram.id)]);
        canonical = reloaded;
        setVersions(latestVersions);
      } catch (caught) {
        setSavingError(`Saved as version ${saved.version}, but reloading the canonical server representation failed: ${caught instanceof ApiError ? apiErrorMessage(caught) : 'network error'}`);
      }
      const savedDocument = documentFromDiagram(canonical);
      setDiagram(canonical);
      setHistory(createHistory(savedDocument));
      baselineRef.current = structuredClone(savedDocument);
      setSelection(null);
      setValidation({ result: null, localErrors: [], error: '' });
    } catch (caught) {
      setSavingError(caught instanceof ApiError ? apiErrorMessage(caught) : 'The diagram could not be saved.');
    } finally { setSaving(false); }
  }

  async function validate() {
    if (!document || !diagram || !type) return;
    setValidating(true);
    setValidation({ result: null, localErrors: validateLocally(type, document.specification), error: '' });
    try {
      const response = await api.validateDiagram(diagram.id, document.specification);
      setValidation((current) => ({ ...current, result: response.validation_results }));
    } catch (caught) {
      setValidation((current) => ({ ...current, error: caught instanceof ApiError ? apiErrorMessage(caught) : 'Validation could not be completed.' }));
    } finally { setValidating(false); }
  }

  function addPaletteElement(kind: string) {
    if (!document || !type) return;
    try {
      const specification = addElement(type, document.specification, kind);
      const newElements = toVisualModel(type, specification, currentPositions).elements;
      const added = newElements[newElements.length - 1];
      changeDiagram({ specification });
      if (added) setSelection({ kind: 'element', id: added.id });
    } catch (caught) { setSavingError(caught instanceof Error ? caught.message : 'The element could not be added.'); }
  }

  const selectOrConnect = useCallback((elementId: string) => {
    if (!connectMode || !document || !type) { setSelection({ kind: 'element', id: elementId }); return; }
    if (!connectSource) { setConnectSource(elementId); return; }
    try {
      changeDiagram({ specification: createRelationship(type, document.specification, connectSource, elementId) });
      setSelection(null);
      setConnectMode(false);
      setConnectSource('');
    } catch (caught) { setSavingError(caught instanceof Error ? caught.message : 'The relationship could not be created.'); }
  }, [connectMode, connectSource, document, type, changeDiagram]);

  const startMove = useCallback((event: ReactPointerEvent<SVGGElement>, element: VisualElement) => {
    if (!canEdit || connectMode || !svgRef.current) return;
    event.stopPropagation();
    setSelection({ kind: 'element', id: element.id });
    const position = dragPreview ?? { x: element.x, y: element.y };
    gestureRef.current = { kind: 'move', id: element.id, startX: event.clientX, startY: event.clientY, originX: position.x, originY: position.y };
    event.currentTarget.setPointerCapture(event.pointerId);
  }, [canEdit, connectMode, dragPreview]);

  function startPan(event: ReactPointerEvent<SVGRectElement>) {
    if (event.button !== 0 || !svgRef.current) return;
    gestureRef.current = { kind: 'pan', startX: event.clientX, startY: event.clientY, originX: camera.x, originY: camera.y };
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  function moveGesture(event: ReactPointerEvent<SVGSVGElement>) {
    const gesture = gestureRef.current;
    if (!gesture || !model || !svgRef.current) return;
    const bounds = svgRef.current.getBoundingClientRect();
    const scale = Math.max(0.1, Math.min(bounds.width / model.width, bounds.height / model.height));
    const dx = (event.clientX - gesture.startX) / scale;
    const dy = (event.clientY - gesture.startY) / scale;
    if (gesture.kind === 'move' && gesture.id) setDragPreview({ x: gesture.originX + dx / camera.zoom, y: gesture.originY + dy / camera.zoom });
    if (gesture.kind === 'pan') setCamera((current) => ({ ...current, x: gesture.originX + dx, y: gesture.originY + dy }));
  }

  function finishGesture() {
    const gesture = gestureRef.current;
    gestureRef.current = null;
    if (gesture?.kind === 'move' && gesture.id && dragPreview && document) {
      const positions = { ...currentPositions, [gesture.id]: dragPreview };
      changeDiagram({ metadata_json: metadataWithPositions(document.metadata_json, positions) });
    }
    setDragPreview(null);
  }

  const selectElement = useCallback((id: string) => setSelection({ kind: 'element', id }), []);
  const selectEdge = useCallback((edge: VisualEdge) => { setConnectMode(false); setSelection({ kind: 'edge', id: edge.id }); }, []);

  function zoomBy(factor: number) {
    setCamera((current) => ({ ...current, zoom: Math.min(2.5, Math.max(0.35, current.zoom * factor)) }));
  }

  function fitView() {
    if (!model || !svgRef.current) return;
    setCamera({ x: 0, y: 0, zoom: 1 });
  }

  function autoLayout() {
    if (!document || !model || !type) return;
    const elements = model.elements;
    const columns = type === 'sequence' ? Math.max(1, elements.length) : Math.max(1, Math.ceil(Math.sqrt(elements.length)));
    const positions: Record<string, Position> = {};
    elements.forEach((element, index) => {
      positions[element.id] = type === 'sequence'
        ? { x: 90 + index * 220, y: 48 }
        : { x: 60 + (index % columns) * 220, y: 60 + Math.floor(index / columns) * 170 };
    });
    changeDiagram({ metadata_json: metadataWithPositions(document.metadata_json, positions) });
  }

  function loadVersion(version: DiagramVersion) {
    if (!document || !canEdit) return;
    if (dirty && !window.confirm('Load this snapshot into the editor? Your unsaved changes will be discarded.')) return;
    const snapshot = object(version.snapshot);
    const specification = object(snapshot.specification);
    const versionMetadata = object(snapshot.metadata_json);
    const restored: EditorDocument = {
      name: text(snapshot.name) || document.name,
      description: text(snapshot.description),
      specification,
      metadata_json: Object.keys(versionMetadata).length ? versionMetadata : document.metadata_json,
    };
    setHistory(createHistory(restored));
    setSelection(null);
    setValidation({ result: null, localErrors: [], error: '' });
  }

  async function exportSvg() {
    if (!svgRef.current) return;
    try {
      const svg = svgRef.current.cloneNode(true) as SVGSVGElement;
      prepareSvgForExport(svg, viewModel);
      const source = new XMLSerializer().serializeToString(svg);
      download(new Blob([source], { type: 'image/svg+xml;charset=utf-8' }), `${fileStem(document?.name || 'diagram')}.svg`);
    } catch { setSavingError('SVG export failed.'); }
  }

  async function exportPng() {
    if (!svgRef.current) return;
    setExporting(true);
    try {
      const svg = svgRef.current.cloneNode(true) as SVGSVGElement;
      prepareSvgForExport(svg, viewModel);
      const source = new XMLSerializer().serializeToString(svg);
      const image = new window.Image();
      const url = URL.createObjectURL(new Blob([source], { type: 'image/svg+xml;charset=utf-8' }));
      try {
        await new Promise<void>((resolve, reject) => {
          image.onload = () => resolve();
          image.onerror = () => reject(new Error('SVG image could not be rendered.'));
          image.src = url;
        });
        const viewBox = svg.viewBox.baseVal;
        const canvas = window.document.createElement('canvas');
        canvas.width = Math.ceil(viewBox.width * 2);
        canvas.height = Math.ceil(viewBox.height * 2);
        const context = canvas.getContext('2d');
        if (!context) throw new Error('Canvas rendering is unavailable.');
        context.fillStyle = '#0c1625';
        context.fillRect(0, 0, canvas.width, canvas.height);
        context.drawImage(image, 0, 0, canvas.width, canvas.height);
        const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/png'));
        if (!blob) throw new Error('PNG encoding failed.');
        download(blob, `${fileStem(document?.name || 'diagram')}.png`);
      } finally { URL.revokeObjectURL(url); }
    } catch { setSavingError('PNG export failed; try exporting SVG instead.'); }
    finally { setExporting(false); }
  }

  function exportJson() {
    if (!document || !canExport(project)) return;
    download(new Blob([JSON.stringify(document.specification, null, 2)], { type: 'application/json;charset=utf-8' }), `${fileStem(document.name)}.json`);
  }

  function exportMermaid() {
    if (!mermaidSource || !document) return;
    download(new Blob([mermaidSource], { type: 'text/plain;charset=utf-8' }), `${fileStem(document.name)}.mmd`);
  }

  function requestBack() {
    if (dirty && !window.confirm('You have unsaved changes. Leave without saving?')) return;
    navigate(`/projects/${projectId}/architecture`);
  }

  if (loading) return <WorkspaceShell><div className="uml-state"><LoaderCircle className="spin" size={25} /><p>Loading UML editor...</p></div></WorkspaceShell>;
  if (loadError || !project || !diagram || !document) return <WorkspaceShell><div className="uml-state"><CircleAlert size={25} /><h2>Diagram unavailable</h2><p>{loadError || 'The requested diagram could not be loaded.'}</p><Link className="secondary-button" to={projectId ? `/projects/${projectId}` : '/projects'}>Return to project</Link></div></WorkspaceShell>;

  const legacy = !type;
  const viewModel: VisualModel = model ?? { elements: [], edges: [], width: 920, height: 520 };
  const localErrors = validation.localErrors;
  const linkedNames = linkedRequirements.map((id) => requirements.find((requirement) => requirement.id === id)?.requirement_code || id);
  return <WorkspaceShell canLeave={() => !dirty || window.confirm('You have unsaved changes. Leave without saving?')}>
    <main className="uml-studio">
      <header className="uml-header">
        <div className="uml-title-area">
          <button className="uml-back" onClick={requestBack} aria-label="Back to Architecture Studio"><ArrowLeft size={17} /></button>
          <div className="uml-heading-copy"><div className="eyebrow"><GitBranch size={13} /> UML diagram editor</div><h1>{document.name || 'Untitled diagram'}{dirty && <span className="uml-dirty-dot" title="Unsaved changes" />}</h1><p>{project.name} <span>·</span> {diagram.diagram_type.replace(/_/g, ' ')}</p></div>
        </div>
        <div className="uml-header-meta"><Link className="secondary-button compact" to={`/projects/${project.id}/architecture${diagram.architecture_id ? `/${diagram.architecture_id}` : ''}`}>Consistency</Link><span className={`architecture-status status-${diagram.status}`}>{diagram.status.replace(/_/g, ' ')}</span><span>v{diagram.version}</span>{canEdit ? <button className="primary-button compact" onClick={() => void save()} disabled={saving || !dirty}><Save size={14} />{saving ? 'Saving...' : dirty ? 'Save changes' : 'Saved'}</button> : <span className="uml-readonly"><ShieldCheck size={14} /> Read only</span>}</div>
      </header>
      {savingError && <p className="form-error uml-banner">{savingError}</p>}
      {diagram.status === 'approved' && <p className="uml-notice"><ShieldCheck size={15} /> Approved diagrams are immutable. Open a draft version to edit; this view remains read-only.</p>}
      {project.workspace_role === 'viewer' && <p className="uml-notice"><ShieldCheck size={15} /> Viewer access is read-only and enforced by the project API.</p>}
      {legacy ? <section className="panel uml-unsupported"><CircleAlert size={20} /><h2>Interactive editing is unavailable for this legacy type</h2><p>The canonical record uses <strong>{diagram.diagram_type}</strong>, which is outside the six UML types. Its data is preserved below for inspection.</p><pre>{JSON.stringify(diagram.specification, null, 2)}</pre></section> : <>
        <div className="uml-toolbar">
          <div className="uml-toolbar-group" aria-label="History">
            <button title="Undo (Ctrl/Cmd+Z)" aria-label="Undo" onClick={undo} disabled={!canEdit || !history?.past.length}><Undo2 size={16} /></button>
            <button title="Redo (Ctrl/Cmd+Shift+Z)" aria-label="Redo" onClick={redo} disabled={!canEdit || !history?.future.length}><Redo2 size={16} /></button>
            <span className="uml-toolbar-divider" />
            <button title="Zoom out" aria-label="Zoom out" onClick={() => zoomBy(0.82)}><ZoomOut size={16} /></button><span className="uml-zoom-level">{Math.round(camera.zoom * 100)}%</span>
            <button title="Zoom in" aria-label="Zoom in" onClick={() => zoomBy(1.22)}><ZoomIn size={16} /></button>
            <button title="Fit to view" aria-label="Fit to view" onClick={fitView}><Image size={15} /></button>
            <button title="Auto-layout elements" aria-label="Auto-layout" disabled={!canEdit} onClick={autoLayout}><RotateCcw size={15} /></button>
          </div>
          <div className="uml-toolbar-group uml-toolbar-actions">
            <button title="Reload canonical server data" aria-label="Reload diagram" onClick={() => void load(true)}><RotateCcw size={15} /><span>Reload</span></button>
            <button title="Validate this specification" onClick={() => void validate()} disabled={!canEdit || validating}><Check size={15} /><span>{validating ? 'Validating...' : 'Validate'}</span></button>
            <div className="uml-export-menu">
              <button title="Export diagram" aria-label="Export diagram" onClick={() => setExportOpen((current) => !current)}><ArrowDownToLine size={15} /><span>Export</span><ChevronDown size={13} /></button>
              {exportOpen && <div className="uml-export-options">
                <button onClick={() => { void exportSvg(); setExportOpen(false); }}>SVG image</button>
                <button onClick={() => { void exportPng(); setExportOpen(false); }} disabled={exporting}>{exporting ? 'Rendering PNG...' : 'PNG image'}</button>
                {mermaidSource && <button onClick={() => { exportMermaid(); setExportOpen(false); }}>Mermaid source</button>}
                {canExport(project) && <button onClick={() => { exportJson(); setExportOpen(false); }}>Canonical JSON</button>}
              </div>}
            </div>
          </div>
        </div>
        <section className="uml-information">
          <label><span>Diagram title</span><input value={document.name} onChange={(event) => changeDiagram({ name: event.target.value, specification: { ...document.specification, title: event.target.value } })} maxLength={200} disabled={!canEdit} /></label>
          <label className="uml-description-field"><span>Description</span><input value={document.description} onChange={(event) => changeDiagram({ description: event.target.value, specification: { ...document.specification, description: event.target.value } })} maxLength={10000} placeholder="Add a short design summary" disabled={!canEdit} /></label>
          <div className="uml-info-cell"><span>Type</span><strong>{diagram.diagram_type.replace(/_/g, ' ')}</strong></div>
          <div className="uml-info-cell"><span>Version / status</span><strong>v{diagram.version} · {diagram.status.replace(/_/g, ' ')}</strong></div>
          <div className="uml-info-cell"><span>Last saved</span><strong>{new Date(diagram.updated_at).toLocaleString()}</strong></div>
          <div className="uml-info-cell"><span>Linked architecture</span><strong title={architecture?.name || diagram.architecture_id || 'None'}>{architecture?.name || (diagram.architecture_id ? `${diagram.architecture_id.slice(0, 8)}…` : 'None')}</strong></div>
        </section>
        <section className="uml-workspace">
          <aside className="uml-library">
            <div className="uml-panel-heading"><div><strong>Element library</strong><small>{diagram.diagram_type.replace(/_/g, ' ')} elements</small></div><Plus size={16} /></div>
            {paletteFor(type!).map((item) => <button key={item.kind} className="uml-palette-item" disabled={!canEdit} onClick={() => addPaletteElement(item.kind)}><span className={`uml-palette-symbol symbol-${item.kind}`}>{paletteSymbol(item.kind)}</span><span>{item.label}</span><Plus size={14} /></button>)}
            <div className="uml-library-note">{type === 'use_case' && 'System boundaries are not represented in the current canonical schema.'}{type === 'sequence' && 'Participants use node records; messages carry their canonical sequence ordering.'}{type === 'activity' && 'Flows are stored in activity next_ids and decision_branches.'}{type === 'component' && 'Component ports are represented only by interfaces and interface_ids.'}{type === 'deployment' && 'Artifacts and execution environments are not separate canonical records.'}</div>
            <button className={`uml-connect-button ${connectMode ? 'active' : ''}`} disabled={!canEdit || viewModel.elements.length < 2} onClick={() => { setConnectMode((value) => !value); setConnectSource(''); setSelection(null); }}><ArrowRightLeft size={15} />{connectMode ? 'Cancel connection' : 'Connect elements'}</button>
            {connectMode && <p className="uml-helper-copy">{connectSource ? 'Choose the target element.' : 'Choose a source element on the canvas.'}</p>}
          </aside>
          <div className="uml-canvas-shell">
            <div className="uml-canvas-topline"><span>Canvas</span><span>{viewModel.elements.length} elements · {viewModel.edges.length} relationships</span></div>
            <div className={`uml-canvas ${connectMode ? 'connecting' : ''}`}>
              {viewModel.elements.length === 0 ? <div className="uml-canvas-empty"><GitBranch size={24} /><strong>Start with a UML element</strong><span>Choose an element from the library to begin this diagram.</span></div> : null}
              <svg ref={svgRef} className="uml-svg" role="application" tabIndex={0} aria-label={`${diagram.diagram_type.replace(/_/g, ' ')} diagram canvas`} viewBox={`0 0 ${viewModel.width} ${viewModel.height}`} onPointerMove={moveGesture} onPointerUp={finishGesture} onPointerCancel={finishGesture} onWheel={(event) => handleWheel(event, zoomBy)}>
                <defs><marker id="uml-arrow" markerWidth="9" markerHeight="9" refX="8" refY="4.5" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L9,4.5 L0,9 z" fill="#8095b3" /></marker><marker id="uml-message-arrow" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto"><path d="M0,0 L10,4 L0,8" fill="none" stroke="#9580ed" strokeWidth="1.5" /></marker></defs>
                <rect className="uml-canvas-background" width={viewModel.width} height={viewModel.height} onPointerDown={startPan} />
                <g transform={`translate(${camera.x} ${camera.y}) scale(${camera.zoom})`}>
                  <CanvasContents model={viewModel} type={type!} selected={selection} connectSource={connectSource} dragPreview={dragPreview} onSelectElement={selectElement} onConnect={selectOrConnect} onMoveStart={startMove} onEdgeSelect={selectEdge} />
                </g>
              </svg>
            </div>
          </div>
          <aside className="uml-inspector">
            <div className="uml-panel-heading"><div><strong>{activeEdge ? 'Relationship properties' : activeElement ? 'Element properties' : 'Properties'}</strong><small>{activeEdge?.id || activeElement?.id || 'Select a canvas item'}</small></div></div>
            {activeElement && document && canEdit && <ElementInspector element={activeElement} type={type!} onChange={(field, value) => changeElement(activeElement, field, value)} onNestedChange={(field, index, patch) => changeDiagram({ specification: updateNestedItem(document.specification, activeElement.id, field, index, patch) })} onNestedAdd={(field) => changeDiagram({ specification: addNestedItem(document.specification, activeElement.id, field) })} onDelete={() => { const positions = { ...currentPositions }; delete positions[activeElement.id]; changeDiagram({ specification: removeElement(type!, document.specification, activeElement.id), metadata_json: metadataWithPositions(document.metadata_json, positions) }); setSelection(null); }} />}
            {activeElement && !canEdit && <ReadonlyInspector element={activeElement} />}
            {activeEdge && document && canEdit && <EdgeInspector edge={activeEdge} type={type!} specification={document.specification} onChange={(field, value) => changeDiagram({ specification: updateRelationship(document.specification, activeEdge, field, value) })} onDelete={() => { changeDiagram({ specification: removeRelationship(type!, document.specification, activeEdge) }); setSelection(null); }} />}
            {activeEdge && !canEdit && <div className="uml-property-empty"><span>{activeEdge.label || 'No relationship label'}</span><small>{activeEdge.kind.replace(/_/g, ' ')}</small></div>}
            {!selection && <div className="uml-property-empty"><GitBranch size={18} /><span>Select an element or relationship to inspect it.</span></div>}
            <div className="uml-inspector-section"><div className="uml-panel-heading"><div><strong>Traceability</strong><small>{linkedNames.length} linked requirement{linkedNames.length === 1 ? '' : 's'}</small></div></div>{linkedNames.length ? <ul className="uml-linked-list">{linkedNames.map((name, index) => <li key={`${name}-${index}`}>{name}</li>)}</ul> : <p className="uml-muted">No source requirement IDs are recorded.</p>}{diagram.architecture_id ? <p className="uml-muted">Architecture: {architecture?.name || diagram.architecture_id}</p> : <p className="uml-muted">No architecture is linked.</p>}{architectureLoadError && <p className="form-error">{architectureLoadError}</p>}</div>
          </aside>
        </section>
        {validation.result || validation.error || validation.localErrors.length > 0 ? <ValidationPanel validation={validation} unsaved={dirty} onChoose={(id) => { const element = viewModel.elements.find((item) => id.includes(item.id)); if (element) { setSelection({ kind: 'element', id: element.id }); setCamera((current) => ({ ...current, x: viewModel.width / 2 - (element.x + element.width / 2) * current.zoom, y: viewModel.height / 2 - (element.y + element.height / 2) * current.zoom })); } }} /> : null}
        <section className="uml-version-panel"><div className="uml-panel-heading"><div><strong>Diagram versions</strong><small>Saved snapshots · editing creates a new version</small></div><Clock3 size={16} /></div>{versions.length ? <div className="uml-version-list">{versions.map((version) => <div className="uml-version-row" key={version.id}><span className="version-number">v{version.version}</span><div><strong>{text(object(version.snapshot).name) || diagram.name}</strong><small>{new Date(version.created_at).toLocaleString()}</small></div>{canEdit && <button className="secondary-button compact" onClick={() => loadVersion(version)} disabled={saving}>Load snapshot</button>}</div>)}</div> : <p className="uml-muted">No saved snapshots are available.</p>}</section>
        <p className="uml-validation-footnote">Structural validation checks schema constraints and references; it does not establish formal correctness or prove system behavior.</p>
      </>}
    </main>
  </WorkspaceShell>;
}

const CanvasContents = memo(function CanvasContents({ model, type, selected, connectSource, dragPreview, onSelectElement, onConnect, onMoveStart, onEdgeSelect }: { model: VisualModel; type: UMLType; selected: Selection; connectSource: string; dragPreview: Position | null; onSelectElement: (id: string) => void; onConnect: (id: string) => void; onMoveStart: (event: ReactPointerEvent<SVGGElement>, element: VisualElement) => void; onEdgeSelect: (edge: VisualEdge) => void }) {
  const selectedId = selected?.kind === 'element' ? selected.id : '';
  const positions = useMemo(() => new Map(model.elements.map((element) => [element.id, dragPreview && selectedId === element.id ? { ...element, ...dragPreview } : element])), [dragPreview, model.elements, selectedId]);
  return <>
    {type === 'sequence' && model.elements.map((element) => <line key={`life-${element.id}`} className="uml-lifeline" x1={element.x + element.width / 2} x2={element.x + element.width / 2} y1={element.y + 76} y2={model.height - 46} />)}
    {model.edges.map((edge) => {
      const source = positions.get(edge.sourceId);
      const target = positions.get(edge.targetId);
      if (!source || !target) return null;
      const sequence = type === 'sequence';
      const x1 = sequence ? source.x + source.width / 2 : source.x + source.width / 2;
      const x2 = sequence ? target.x + target.width / 2 : target.x + target.width / 2;
      const y1 = sequence ? edge.y || 160 : source.y + source.height;
      const y2 = sequence ? edge.y || 160 : target.y;
      const path = sequence && x1 === x2 ? `M ${x1} ${y1} C ${x1 + 100} ${y1 - 20}, ${x1 + 100} ${y1 + 30}, ${x1} ${y1 + 25}` : `M ${x1} ${y1} Q ${(x1 + x2) / 2} ${sequence ? y1 : Math.min(y1, y2) - 25} ${x2} ${y2}`;
      const edgeSelected = selected?.kind === 'edge' && selected.id === edge.id;
      return <g key={`${edge.kind}-${edge.id}`} className={`uml-edge-group ${edgeSelected ? 'selected' : ''}`} role="button" tabIndex={0} aria-label={`${edge.kind.replace(/_/g, ' ')} from ${edge.sourceId} to ${edge.targetId}`} onClick={() => onEdgeSelect(edge)} onKeyDown={(event) => { if (event.key === 'Enter' || event.key === ' ') onEdgeSelect(edge); }}>
        <path className="uml-edge-hit" d={path} />
        <path className={`uml-edge-path edge-${edge.kind}`} d={path} markerEnd={sequence ? 'url(#uml-message-arrow)' : 'url(#uml-arrow)'} />
        {edge.label && <text className="uml-edge-label" x={(x1 + x2) / 2} y={sequence ? y1 - 9 : (y1 + y2) / 2 - 7} textAnchor="middle">{short(edge.label, 34)}</text>}
      </g>;
    })}
    {model.elements.map((element) => {
      const positioned = positions.get(element.id) || element;
      return <CanvasNode key={element.id} element={positioned} selected={selectedId === element.id} connecting={connectSource === element.id} onSelect={onSelectElement} onClick={onConnect} onPointerDown={onMoveStart} />;
    })}
  </>;
});

const CanvasNode = memo(function CanvasNode({ element, selected, connecting, onSelect, onClick, onPointerDown }: { element: VisualElement; selected: boolean; connecting: boolean; onSelect: (id: string) => void; onClick: (id: string) => void; onPointerDown: (event: ReactPointerEvent<SVGGElement>, element: VisualElement) => void }) {
  const { x, y, width, height, record, kind } = element;
  const className = `uml-node uml-node-${kind}${selected ? ' selected' : ''}${connecting ? ' connection-source' : ''}`;
  const title = short(element.label, 28);
  return <g className={className} transform={`translate(${x} ${y})`} role="button" tabIndex={0} aria-label={`${kind.replace(/_/g, ' ')} ${element.label}`} onPointerDown={(event) => onPointerDown(event, element)} onClick={(event) => { event.stopPropagation(); onClick(element.id); onSelect(element.id); }} onKeyDown={(event) => { if (event.key === 'Enter' || event.key === ' ') { event.stopPropagation(); onClick(element.id); onSelect(element.id); } }}>
    {kind === 'actor' ? <><circle className="uml-shape" cx={width / 2} cy={15} r={10} /><path className="uml-actor-line" d={`M ${width / 2} 25 V 49 M ${width / 2 - 14} 34 H ${width / 2 + 14} M ${width / 2} 49 L ${width / 2 - 12} 66 M ${width / 2} 49 L ${width / 2 + 12} 66`} /><text className="uml-node-label" x={width / 2} y={height + 14} textAnchor="middle">{title}</text></> : null}
    {kind === 'use_case' ? <><ellipse className="uml-shape" cx={width / 2} cy={height / 2} rx={width / 2 - 4} ry={height / 2 - 6} /><text className="uml-node-label" x={width / 2} y={height / 2 + 4} textAnchor="middle">{title}</text></> : null}
    {kind === 'class' ? <><rect className="uml-shape" width={width} height={height} rx="5" /><text className="uml-class-name" x={width / 2} y="23" textAnchor="middle">{title}</text><line className="uml-class-divider" x1="0" x2={width} y1="33" y2="33" />{records(record.attributes).slice(0, 5).map((attribute, index) => <text className="uml-class-detail" key={`a-${index}`} x="10" y={52 + index * 18}>{short(`${text(attribute.visibility)} ${text(attribute.name)}: ${text(attribute.type)}`, 28)}</text>)}<line className="uml-class-divider" x1="0" x2={width} y1={55 + Math.min(5, records(record.attributes).length) * 18} y2={55 + Math.min(5, records(record.attributes).length) * 18} />{records(record.methods).slice(0, 4).map((method, index) => <text className="uml-class-detail" key={`m-${index}`} x="10" y={75 + Math.min(5, records(record.attributes).length) * 18 + index * 18}>{short(`${text(method.visibility)} ${text(method.name)}()`, 28)}</text>)}</> : null}
    {kind === 'participant' ? <><rect className="uml-shape uml-participant-shape" width={width} height="48" rx="5" /><text className="uml-node-label" x={width / 2} y="29" textAnchor="middle">{title}</text></> : null}
    {kind === 'activity' ? record.kind === 'decision' ? <><polygon className="uml-shape" points={`${width / 2},0 ${width},${height / 2} ${width / 2},${height} 0,${height / 2}`} /><text className="uml-node-label" x={width / 2} y={height / 2 + 4} textAnchor="middle">{title}</text></> : record.kind === 'start' || record.kind === 'end' ? <><circle className={`uml-shape uml-activity-${text(record.kind)}`} cx={width / 2} cy={height / 2} r={record.kind === 'start' ? 18 : 20} /><text className="uml-node-label" x={width / 2} y={height + 16} textAnchor="middle">{title}</text></> : <><rect className="uml-shape uml-activity-action" width={width} height={height} rx="18" /><text className="uml-node-label" x={width / 2} y={height / 2 + 4} textAnchor="middle">{title}</text></> : null}
    {kind === 'component' ? <><rect className="uml-shape" x="10" width={width - 10} height={height} rx="4" /><rect className="uml-shape uml-component-tab" width="17" height="14" rx="2" /><text className="uml-node-label" x={width / 2 + 5} y={height / 2 + 4} textAnchor="middle">{title}</text><text className="uml-node-subtitle" x={width / 2 + 5} y={height + 17} textAnchor="middle">{short(element.subtitle, 25)}</text></> : null}
    {kind === 'interface' ? <><circle className="uml-shape uml-interface-shape" cx="25" cy="24" r="16" /><line className="uml-interface-stem" x1="25" x2="25" y1="40" y2="54" /><text className="uml-node-label" x="25" y="77" textAnchor="middle">{title}</text><text className="uml-node-subtitle" x="25" y="94" textAnchor="middle">{short(stringValues(record.operations).join(', '), 24)}</text></> : null}
    {kind === 'deployment_node' ? <><polygon className="uml-shape" points={`0,12 16,0 ${width},0 ${width},${height - 12} ${width - 16},${height} 0,${height}`} /><polyline className="uml-deployment-top" points={`0,12 16,24 ${width},24`} /><line className="uml-deployment-top" x1="16" y1="24" x2="16" y2={height} /><text className="uml-node-label" x={width / 2 + 7} y={height / 2} textAnchor="middle">{title}</text><text className="uml-node-subtitle" x={width / 2 + 7} y={height / 2 + 18} textAnchor="middle">{short(element.subtitle, 25)}</text></> : null}
  </g>;
});

function ElementInspector({ element, type, onChange, onNestedChange, onNestedAdd, onDelete }: { element: VisualElement; type: UMLType; onChange: (field: string, value: unknown) => void; onNestedChange: (field: 'attributes' | 'methods' | 'operations', index: number, patch: Record<string, unknown> | null) => void; onNestedAdd: (field: 'attributes' | 'methods' | 'operations') => void; onDelete: () => void }) {
  const record = element.record;
  const nameField = typeof record.name === 'string' ? 'name' : 'label';
  return <div className="uml-inspector-form">
    <label className="uml-property-field"><span>Name / label</span><input value={text(record[nameField])} onChange={(event) => onChange(nameField, event.target.value)} maxLength={300} /></label>
    {typeof record.node_type === 'string' && <label className="uml-property-field"><span>Element type</span><input value={text(record.node_type)} onChange={(event) => onChange('node_type', event.target.value)} maxLength={100} />{type === 'sequence' && <small>Participant types are represented as UML nodes.</small>}</label>}
    {typeof record.kind === 'string' && <label className="uml-property-field"><span>Activity kind</span><select value={text(record.kind)} onChange={(event) => onChange('kind', event.target.value)}>{['start', 'action', 'decision', 'end'].map((value) => <option key={value}>{value}</option>)}</select></label>}
    {typeof record.responsibility === 'string' && <label className="uml-property-field"><span>Responsibility</span><textarea rows={4} maxLength={2000} value={text(record.responsibility)} onChange={(event) => onChange('responsibility', event.target.value)} /></label>}
    {element.kind === 'class' && <NestedEditor title="Attributes" field="attributes" items={records(record.attributes)} onChange={onNestedChange} onAdd={onNestedAdd} />}
    {element.kind === 'class' && <NestedEditor title="Methods" field="methods" items={records(record.methods)} onChange={onNestedChange} onAdd={onNestedAdd} />}
    {element.kind === 'interface' && <NestedEditor title="Operations" field="operations" items={stringValues(record.operations).map((item) => ({ name: item.replace(/\(\)$/, '') }))} onChange={onNestedChange} onAdd={onNestedAdd} simple />}
    <button className="uml-delete-button" onClick={onDelete}>Remove element</button>
  </div>;
}

function NestedEditor({ title, field, items, onChange, onAdd, simple = false }: { title: string; field: 'attributes' | 'methods' | 'operations'; items: Record<string, unknown>[]; onChange: (field: 'attributes' | 'methods' | 'operations', index: number, patch: Record<string, unknown> | null) => void; onAdd: (field: 'attributes' | 'methods' | 'operations') => void; simple?: boolean }) {
  return <section className="uml-nested-editor"><div className="uml-nested-heading"><strong>{title}</strong><button aria-label={`Add ${title.toLowerCase()}`} onClick={() => onAdd(field)}><Plus size={13} /></button></div>{items.map((item, index) => <div className={`uml-nested-row uml-nested-${field}`} key={`${index}-${text(item.name)}`}><input aria-label={`${title} ${index + 1} name`} value={text(item.name)} onChange={(event) => onChange(field, index, { name: simple ? `${event.target.value}()` : event.target.value })} placeholder="Name" maxLength={200} />{!simple && field === 'attributes' && <><input aria-label={`Attribute ${index + 1} type`} value={text(item.type)} onChange={(event) => onChange(field, index, { type: event.target.value })} placeholder="Type" maxLength={200} /><input aria-label={`Attribute ${index + 1} visibility`} value={text(item.visibility)} onChange={(event) => onChange(field, index, { visibility: event.target.value || null })} placeholder="Visibility" maxLength={20} /></>}{!simple && field === 'methods' && <><input aria-label={`Method ${index + 1} return type`} value={text(item.return_type)} onChange={(event) => onChange(field, index, { return_type: event.target.value || null })} placeholder="Return type" maxLength={200} /><input aria-label={`Method ${index + 1} parameters`} value={stringValues(item.parameters).join(', ')} onChange={(event) => onChange(field, index, { parameters: event.target.value.split(',').map((part) => part.trim()).filter(Boolean) })} placeholder="Parameters" /><input aria-label={`Method ${index + 1} visibility`} value={text(item.visibility)} onChange={(event) => onChange(field, index, { visibility: event.target.value || null })} placeholder="Visibility" maxLength={20} /></> }<button aria-label={`Remove ${title.toLowerCase()} ${index + 1}`} onClick={() => onChange(field, index, null)}>×</button></div>)}</section>;
}

function EdgeInspector({ edge, type, specification, onChange, onDelete }: { edge: VisualEdge; type: UMLType; specification: DiagramSpec; onChange: (field: string, value: unknown) => void; onDelete: () => void }) {
  const record = edge.record;
  return <div className="uml-inspector-form">
    <div className="uml-edge-endpoints"><span>{edge.sourceId}</span><ArrowRightLeft size={14} /><span>{edge.targetId}</span></div>
    {edge.kind === 'relationship' && <><label className="uml-property-field"><span>Relationship type</span><input value={text(record.relationship_type)} onChange={(event) => onChange('relationship_type', event.target.value)} maxLength={100} /></label><label className="uml-property-field"><span>Label</span><input value={text(record.label)} onChange={(event) => onChange('label', event.target.value)} maxLength={300} /></label></>}
    {edge.kind === 'message' && <><label className="uml-property-field"><span>Message</span><input value={text(record.message)} onChange={(event) => onChange('message', event.target.value)} maxLength={1000} /></label><label className="uml-property-field"><span>Sequence order</span><input type="number" min={1} step={1} value={numberValue(record.sequence)} onChange={(event) => onChange('sequence', Number(event.target.value))} /></label></>}
    {edge.kind === 'connection' && <><label className="uml-property-field"><span>Protocol</span><input value={text(record.protocol)} onChange={(event) => onChange('protocol', event.target.value)} maxLength={200} /></label><label className="uml-property-field"><span>Label</span><input value={text(record.label)} onChange={(event) => onChange('label', event.target.value)} maxLength={300} /></label></>}
    {edge.kind === 'activity_flow' && type === 'activity' && records(specification.decision_branches).some((item) => text(item.decision_activity_id) === edge.sourceId && text(item.target_activity_id) === edge.targetId) && <label className="uml-property-field"><span>Decision condition</span><input value={text(records(specification.decision_branches).find((item) => text(item.decision_activity_id) === edge.sourceId && text(item.target_activity_id) === edge.targetId)?.condition)} onChange={(event) => onChange('condition', event.target.value)} maxLength={500} /></label>}
    {edge.kind === 'interface' && <p className="uml-muted">This interface attachment is stored in the component's interface_ids.</p>}
    <button className="uml-delete-button" onClick={onDelete}>Remove relationship</button>
  </div>;
}

function ReadonlyInspector({ element }: { element: VisualElement }) { return <div className="uml-property-empty"><strong>{element.label}</strong><span>{element.kind.replace(/_/g, ' ')}</span>{element.subtitle && <small>{element.subtitle}</small>}</div>; }

function ValidationPanel({ validation, unsaved, onChoose }: { validation: ValidationView; unsaved: boolean; onChoose: (id: string) => void }) {
  const errors = validation.result?.errors || [];
  const warnings = validation.result?.warnings || [];
  const status = validation.result?.status;
  const traceability = validation.result?.traceability_summary || {};
  return <section className="uml-validation-panel">
    <div className="uml-panel-heading"><div><strong>Validation</strong><small>{unsaved ? 'Checking unsaved edits · structural checks only' : 'Structural checks, not formal verification'}</small></div>{status && <span className={`uml-validation-status validation-${status}`}>{status.replace(/_/g, ' ')}</span>}</div>
    {validation.error && <p className="form-error">{validation.error}</p>}
    {validation.localErrors.length > 0 && <div className="uml-validation-group"><strong>Local structural checks</strong>{validation.localErrors.map((error, index) => <button key={`${error}-${index}`} onClick={() => onChoose(error)}><CircleAlert size={14} />{error}</button>)}</div>}
    {errors.length > 0 && <div className="uml-validation-group"><strong>Backend errors</strong>{errors.map((error, index) => <button key={`${error}-${index}`} onClick={() => onChoose(error)}><CircleAlert size={14} />{error}</button>)}</div>}
    {warnings.length > 0 && <div className="uml-validation-group warning"><strong>Warnings</strong>{warnings.map((warning, index) => <div key={`${warning}-${index}`}><CircleAlert size={14} />{warning}</div>)}</div>}
    {typeof traceability.requirements_referenced === 'number' && <p className="uml-traceability-summary">Traceability: {String(traceability.requirements_referenced)} linked source requirement(s) · structural references only.</p>}
    {!errors.length && !warnings.length && !validation.localErrors.length && status && <p className="uml-validation-success">No structural issues were reported. This is not a proof of correctness.</p>}
  </section>;
}

function WorkspaceShell({ children, canLeave = () => true }: { children: ReactNode; canLeave?: () => boolean }) { return <div className="workspace-page uml-page"><header className="workspace-topbar"><Link className="brand brand-link" to="/" onClick={(event) => { if (!canLeave()) event.preventDefault(); }}><span className="brand-mark"><GitBranch size={15} /></span><span>Zral<span className="brand-dot">.</span>ai</span></Link><Link className="workspace-user workspace-link" to="/projects" onClick={(event) => { if (!canLeave()) event.preventDefault(); }}>All projects</Link></header>{children}</div>; }

function documentFromDiagram(diagram: Diagram): EditorDocument {
  const originalMetadata = diagram.metadata_json || {};
  return { name: diagram.name, description: diagram.description || '', specification: cloneSpec(diagram.specification), metadata_json: structuredClone(originalMetadata) };
}
function savedValidation(value: unknown): UMLValidationResult | null {
  const result = object(value);
  const statuses = ['valid', 'warning', 'invalid', 'needs_clarification'];
  if (!statuses.includes(text(result.status)) || !Array.isArray(result.errors) || !Array.isArray(result.warnings)) return null;
  return {
    status: text(result.status) as UMLValidationResult['status'],
    errors: result.errors.filter((item): item is string => typeof item === 'string'),
    warnings: result.warnings.filter((item): item is string => typeof item === 'string'),
    checks_performed: Array.isArray(result.checks_performed) ? result.checks_performed.filter((item): item is string => typeof item === 'string') : [],
    traceability_summary: object(result.traceability_summary),
  };
}
function canExport(project: Project | null): boolean { return Boolean(project && project.workspace_role); }
function stringValues(value: unknown): string[] { return Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : []; }
function numberValue(value: unknown): number { return typeof value === 'number' && Number.isFinite(value) ? value : 1; }
function fileStem(value: string): string { return value.trim().toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'diagram'; }
function short(value: string, max: number): string { return value.length > max ? `${value.slice(0, max - 1)}…` : value; }
function download(blob: Blob, filename: string) { const url = URL.createObjectURL(blob); const anchor = window.document.createElement('a'); anchor.href = url; anchor.download = filename; anchor.click(); window.setTimeout(() => URL.revokeObjectURL(url), 1000); }
function prepareSvgForExport(svg: SVGSVGElement, model: VisualModel) {
  svg.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
  svg.setAttribute('width', String(model.width));
  svg.setAttribute('height', String(model.height));
  svg.setAttribute('viewBox', `0 0 ${model.width} ${model.height}`);
  svg.querySelector('g[transform]')?.removeAttribute('transform');
  svg.querySelectorAll('.selected, .connection-source').forEach((item) => item.classList.remove('selected', 'connection-source'));
  const background = window.document.createElementNS('http://www.w3.org/2000/svg', 'rect');
  background.setAttribute('width', String(model.width));
  background.setAttribute('height', String(model.height));
  background.setAttribute('fill', '#0b1625');
  svg.insertBefore(background, svg.firstChild);
  const style = window.document.createElementNS('http://www.w3.org/2000/svg', 'style');
  style.textContent = `.uml-shape{fill:#13233b;stroke:#7186a8;stroke-width:1.6}.uml-node-label{fill:#e2ebf9;font:550 12px Inter,system-ui,sans-serif}.uml-node-subtitle{fill:#8698b2;font:9px Inter,system-ui,sans-serif}.uml-actor-line{fill:none;stroke:#89a1c2;stroke-width:2}.uml-class-name{fill:#ede8ff;font:700 12px Inter,system-ui,sans-serif}.uml-class-detail{fill:#aebdd2;font:9px Inter,system-ui,sans-serif}.uml-class-divider{stroke:#405575;stroke-width:1}.uml-activity-start{fill:#5ad49a;stroke:#d2f7e5}.uml-activity-end{fill:#172943;stroke:#e79b9e;stroke-width:4}.uml-interface-stem,.uml-deployment-top{fill:none;stroke:#8297b6;stroke-width:1.5}.uml-edge-path{fill:none;stroke:#778eaf;stroke-width:1.5}.edge-message{stroke:#a08af1;stroke-width:1.8}.edge-activity_flow{stroke:#73b6c8}.edge-interface{stroke:#a189e1;stroke-dasharray:4 4}.uml-edge-label{fill:#acb9cc;font:10px Inter,system-ui,sans-serif;paint-order:stroke;stroke:#0b1625;stroke-width:4px;stroke-linejoin:round}.uml-lifeline{stroke:#546985;stroke-width:1.2;stroke-dasharray:6 6}`;
  svg.insertBefore(style, background.nextSibling);
}
function handleWheel(event: ReactWheelEvent<SVGSVGElement>, zoomBy: (factor: number) => void) { event.preventDefault(); zoomBy(event.deltaY < 0 ? 1.08 : 0.92); }
function paletteSymbol(kind: string): string { return ({ actor: '♙', use_case: '○', class: '▤', participant: '▯', action: '▱', decision: '◇', start: '●', end: '◎', component: '▣', interface: '◉', deployment_node: '▰' } as Record<string, string>)[kind] || '•'; }
function apiErrorMessage(error: ApiError): string {
  if (error.status === 401) return 'Your session expired. Sign in again before continuing.';
  if (error.status === 403) return 'Your project role does not permit this operation.';
  if (error.status === 404) return 'The diagram or linked project could not be found.';
  if (error.status === 409) return 'This diagram cannot be edited in its current state. Reload to see the latest version.';
  if (error.status === 422) return typeof error.detail === 'string' ? error.detail : JSON.stringify(error.detail);
  return error.message || 'The diagram request failed.';
}
