import {
  AlertCircle,
  BarChart3,
  Bell,
  Box,
  Check,
  Columns,
  Eye,
  Filter,
  FormInput,
  GripVertical,
  Heading,
  Image as ImageIcon,
  Inbox,
  Layers3,
  LayoutPanelTop,
  List,
  LoaderCircle,
  Lock,
  MessageSquare,
  Monitor,
  MousePointerClick,
  Navigation,
  PanelLeft,
  PencilRuler,
  Plus,
  Redo2,
  RotateCcw,
  Save,
  Search,
  Smartphone,
  Square,
  Table2,
  Tablet,
  Type,
  Undo2,
  X,
} from 'lucide-react';
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type DragEvent,
  type FormEvent,
} from 'react';
import {
  api,
  type ComponentVisualStyle,
  type DesignSystem,
  type RegionVisualStyle,
  type ScreenComponentProperties,
  type ScreenDesign,
  type ScreenDesignSpecification,
  type ScreenPlatform,
} from '../../services/api';
import {
  createHistory,
  recordChange,
  redoChange,
  undoChange,
  type DiagramHistory,
} from '../uml/diagramHistory';
import CanvasComponentPreview from './CanvasComponentPreview';
import {
  addComponent,
  addRegion,
  COMPONENT_CATEGORIES,
  COMPONENT_LIBRARY,
  createEmptyScreenSpecification,
  duplicateComponent,
  moveComponent,
  moveRegion,
  normalizeSpecification,
  paletteItemFor,
  removeComponent,
  removeRegion,
  serializeSpecificationForApi,
  stepComponentInRegion,
  toRegionInlineStyle,
  updateComponent,
  updateComponentStyle,
  updateRegion,
  updateRegionStyle,
  validateDesignerSpecification,
  VIEWPORT_PRESETS,
  type PreviewViewportMode,
  type RegionType,
} from './designerModel';
import PropertiesInspector from './PropertiesInspector';
import { formatUIUXError } from './viewModel';
import './designer.css';

type Props = {
  projectId: string;
  screens: ScreenDesign[];
  selectedScreenId: string;
  designSystem: DesignSystem | null;
  canEdit: boolean;
  onSelectScreen: (screenId: string) => void;
  onScreenCreated: (screen: ScreenDesign) => void;
  onScreenSaved: (screen: ScreenDesign) => void;
};

type EditorState = {
  name: string;
  description: string;
  spec: ScreenDesignSpecification;
};

type Selection =
  | { kind: 'screen' }
  | { kind: 'region'; id: string }
  | { kind: 'component'; id: string };

type DragPayload =
  | { source: 'palette'; componentKey: string }
  | { source: 'canvas'; componentId: string };

type DropTarget = {
  regionId: string;
  index: number;
};

const COMPONENT_ICONS: Record<string, typeof Square> = {
  navigation_bar: Navigation,
  sidebar: PanelLeft,
  header: Heading,
  tabs: Columns,
  breadcrumbs: List,
  text: Type,
  card: Square,
  image: ImageIcon,
  table: Table2,
  chart: BarChart3,
  empty_state: Inbox,
  button: MousePointerClick,
  input: FormInput,
  form: LayoutPanelTop,
  search: Search,
  filters: Filter,
  pagination: List,
  alert: AlertCircle,
  notification: Bell,
  dialog: MessageSquare,
  modal: Box,
  loading_indicator: LoaderCircle,
};

const QUICK_REGION_TYPES: RegionType[] = ['header', 'navigation', 'sidebar', 'main', 'footer', 'modal'];

function toEditorState(screen: ScreenDesign): EditorState {
  return {
    name: screen.name,
    description: screen.description ?? '',
    spec: normalizeSpecification(screen.specification),
  };
}

export default function VisualScreenDesigner({
  projectId,
  screens,
  selectedScreenId,
  designSystem,
  canEdit,
  onSelectScreen,
  onScreenCreated,
  onScreenSaved,
}: Props) {
  const activeScreen = screens.find((screen) => screen.id === selectedScreenId) ?? screens[0] ?? null;
  const [history, setHistory] = useState<DiagramHistory<EditorState> | null>(() =>
    activeScreen ? createHistory(toEditorState(activeScreen)) : null,
  );
  const [loadedKey, setLoadedKey] = useState<string>(() =>
    activeScreen ? `${activeScreen.id}:${activeScreen.version}` : '',
  );
  const [selection, setSelection] = useState<Selection>({ kind: 'screen' });
  const [leftTab, setLeftTab] = useState<'components' | 'layers'>('components');
  const [paletteQuery, setPaletteQuery] = useState('');
  const [viewportMode, setViewportMode] = useState<PreviewViewportMode>('desktop');
  const [zoom, setZoom] = useState<number>(1);
  const [previewOnly, setPreviewOnly] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [saveNotice, setSaveNotice] = useState('');
  const [dirty, setDirty] = useState(false);
  const [showNewForm, setShowNewForm] = useState(false);
  const [newName, setNewName] = useState('');
  const [newDescription, setNewDescription] = useState('');
  const [newPlatform, setNewPlatform] = useState<ScreenPlatform>('responsive_web');
  const [creating, setCreating] = useState(false);
  const [returningToDraft, setReturningToDraft] = useState(false);
  const [dropTarget, setDropTarget] = useState<DropTarget | null>(null);
  const dragPayloadRef = useRef<DragPayload | null>(null);
  const isInitialMount = useRef(true);

  useEffect(() => {
    const nextKey = activeScreen ? `${activeScreen.id}:${activeScreen.version}` : '';
    if (isInitialMount.current) {
      isInitialMount.current = false;
      return;
    }
    if (nextKey !== loadedKey) {
      setLoadedKey(nextKey);
      setHistory(activeScreen ? createHistory(toEditorState(activeScreen)) : null);
      setSelection({ kind: 'screen' });
      setDirty(false);
      setSaveError('');
      setSaveNotice('');
    }
  }, [activeScreen, loadedKey]);

  const editor = history?.present ?? null;
  const isDraft = activeScreen?.status === 'draft';
  const readOnly = !canEdit || !isDraft || previewOnly;
  const editLocked = !canEdit || !isDraft;

  const commitEdit = useCallback((updater: (current: EditorState) => EditorState) => {
    setHistory((current) => {
      if (!current) return current;
      const next = updater(current.present);
      return recordChange(current, next);
    });
    setDirty(true);
    setSaveNotice('');
    setSaveError('');
  }, []);

  const handleSave = useCallback(async () => {
    if (!activeScreen || !editor || !canEdit || !isDraft || saving) return;
    const trimmedName = editor.name.trim();
    if (!trimmedName) {
      setSaveError('Screen name cannot be blank.');
      return;
    }
    const serialized = serializeSpecificationForApi(editor.spec);
    const issues = validateDesignerSpecification(serialized);
    if (issues.length > 0) {
      setSaveError(issues[0]);
      return;
    }
    setSaving(true);
    setSaveError('');
    setSaveNotice('');
    try {
      const saved = await api.updateScreenDesign(activeScreen.id, {
        name: trimmedName,
        description: editor.description.trim() || null,
        specification: serialized,
      });
      setLoadedKey(`${saved.id}:${saved.version}`);
      setHistory(createHistory(toEditorState(saved)));
      setDirty(false);
      setSaveNotice(`Saved v${saved.version}`);
      onScreenSaved(saved);
    } catch (error: unknown) {
      setSaveError(formatUIUXError(error, 'Unable to save screen design.'));
    } finally {
      setSaving(false);
    }
  }, [activeScreen, editor, canEdit, isDraft, saving, onScreenSaved]);

  const handleUndo = useCallback(() => {
    setHistory((current) => {
      if (!current || current.past.length === 0) return current;
      setDirty(true);
      return undoChange(current);
    });
  }, []);

  const handleRedo = useCallback(() => {
    setHistory((current) => {
      if (!current || current.future.length === 0) return current;
      setDirty(true);
      return redoChange(current);
    });
  }, []);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      const isInput = target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT');
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 's') {
        event.preventDefault();
        void handleSave();
        return;
      }
      if (isInput || editLocked) return;
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'z' && !event.shiftKey) {
        event.preventDefault();
        handleUndo();
      } else if ((event.metaKey || event.ctrlKey) && (event.key.toLowerCase() === 'y' || (event.key.toLowerCase() === 'z' && event.shiftKey))) {
        event.preventDefault();
        handleRedo();
      }
    }
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [handleSave, handleUndo, handleRedo, editLocked]);

  const filteredPalette = useMemo(() => {
    const query = paletteQuery.trim().toLocaleLowerCase();
    if (!query) return COMPONENT_LIBRARY;
    return COMPONENT_LIBRARY.filter((item) =>
      [item.label, item.key, item.category, item.description].some((field) =>
        field.toLocaleLowerCase().includes(query),
      ),
    );
  }, [paletteQuery]);

  async function handleCreateScreen(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canEdit || creating) return;
    const trimmed = newName.trim();
    if (!trimmed) {
      setSaveError('Enter a name for the new screen.');
      return;
    }
    setCreating(true);
    setSaveError('');
    try {
      const created = await api.createScreenDesign(projectId, {
        name: trimmed,
        description: newDescription.trim() || null,
        specification: createEmptyScreenSpecification(newPlatform),
      });
      setShowNewForm(false);
      setNewName('');
      setNewDescription('');
      setLoadedKey(`${created.id}:${created.version}`);
      setHistory(createHistory(toEditorState(created)));
      setSelection({ kind: 'screen' });
      setDirty(false);
      setSaveNotice(`Created draft v${created.version}`);
      onScreenCreated(created);
    } catch (error: unknown) {
      setSaveError(formatUIUXError(error, 'Unable to create screen design.'));
    } finally {
      setCreating(false);
    }
  }

  async function handleReturnToDraft() {
    if (!activeScreen || !canEdit || activeScreen.status !== 'rejected' || returningToDraft) return;
    setReturningToDraft(true);
    setSaveError('');
    try {
      const updated = await api.reviewScreenDesign(activeScreen.id, { status: 'draft' });
      setLoadedKey(`${updated.id}:${updated.version}`);
      setHistory(createHistory(toEditorState(updated)));
      setDirty(false);
      setSaveNotice('Returned to draft for editing');
      onScreenSaved(updated);
    } catch (error: unknown) {
      setSaveError(formatUIUXError(error, 'Unable to return screen to draft.'));
    } finally {
      setReturningToDraft(false);
    }
  }

  function addComponentFromPalette(componentKey: string, targetRegionId?: string | null, insertIndex?: number) {
    if (editLocked || !editor) return;
    const targetRegion = targetRegionId
      ?? (selection.kind === 'region' ? selection.id : undefined);
    let nextSpec = editor.spec;
    let regionToUse = targetRegion;
    if ((nextSpec.layout_regions ?? []).length === 0) {
      const created = addRegion(nextSpec, 'main', 'Main content');
      nextSpec = created.spec;
      regionToUse = created.regionId;
    }
    const added = addComponent(nextSpec, componentKey, regionToUse, insertIndex);
    commitEdit((current) => ({ ...current, spec: added.spec }));
    setSelection({ kind: 'component', id: added.componentId });
  }

  function handlePaletteDragStart(event: DragEvent, componentKey: string) {
    if (editLocked) {
      event.preventDefault();
      return;
    }
    dragPayloadRef.current = { source: 'palette', componentKey };
    event.dataTransfer.effectAllowed = 'copy';
    event.dataTransfer.setData('application/x-zral-component', componentKey);
    event.dataTransfer.setData('text/plain', componentKey);
  }

  function handleCanvasDragStart(event: DragEvent, componentId: string) {
    if (editLocked) {
      event.preventDefault();
      return;
    }
    event.stopPropagation();
    dragPayloadRef.current = { source: 'canvas', componentId };
    event.dataTransfer.effectAllowed = 'move';
    event.dataTransfer.setData('application/x-zral-instance', componentId);
    event.dataTransfer.setData('text/plain', componentId);
  }

  function handleDragEnd() {
    dragPayloadRef.current = null;
    setDropTarget(null);
  }

  function resolveDragPayload(event: DragEvent): DragPayload | null {
    if (dragPayloadRef.current) return dragPayloadRef.current;
    const instanceId = event.dataTransfer.getData('application/x-zral-instance');
    if (instanceId) return { source: 'canvas', componentId: instanceId };
    const componentKey = event.dataTransfer.getData('application/x-zral-component');
    if (componentKey) return { source: 'palette', componentKey };
    return null;
  }

  function handleDrop(event: DragEvent, regionId: string, index: number) {
    event.preventDefault();
    event.stopPropagation();
    setDropTarget(null);
    if (editLocked || !editor) return;
    const payload = resolveDragPayload(event);
    dragPayloadRef.current = null;
    if (!payload) return;
    if (payload.source === 'palette') {
      addComponentFromPalette(payload.componentKey, regionId, index);
    } else {
      commitEdit((current) => ({
        ...current,
        spec: moveComponent(current.spec, payload.componentId, regionId, index),
      }));
      setSelection({ kind: 'component', id: payload.componentId });
    }
  }

  function handleRegionDragOver(event: DragEvent, regionId: string, fallbackIndex: number) {
    if (editLocked) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = dragPayloadRef.current?.source === 'canvas' ? 'move' : 'copy';
    setDropTarget((current) =>
      current?.regionId === regionId && current?.index === fallbackIndex
        ? current
        : { regionId, index: fallbackIndex },
    );
  }

  function handleEmptyCanvasDrop(event: DragEvent) {
    event.preventDefault();
    setDropTarget(null);
    if (editLocked || !editor) return;
    const payload = resolveDragPayload(event);
    dragPayloadRef.current = null;
    if (!payload) return;
    if (payload.source === 'palette') {
      addComponentFromPalette(payload.componentKey);
    } else {
      commitEdit((current) => {
        const created = addRegion(current.spec, 'main', 'Main content');
        return {
          ...current,
          spec: moveComponent(created.spec, payload.componentId, created.regionId, 0),
        };
      });
      setSelection({ kind: 'component', id: payload.componentId });
    }
  }

  function handleAddRegion(regionType: RegionType) {
    if (editLocked || !editor) return;
    const added = addRegion(editor.spec, regionType);
    commitEdit((current) => ({ ...current, spec: added.spec }));
    setSelection({ kind: 'region', id: added.regionId });
  }

  const componentById = useMemo(
    () => new Map((editor?.spec.component_references ?? []).map((item) => [item.id, item])),
    [editor?.spec.component_references],
  );
  const unassignedComponents = useMemo(
    () => (editor?.spec.component_references ?? []).filter((item) => !item.region_id),
    [editor?.spec.component_references],
  );
  const preset = VIEWPORT_PRESETS[viewportMode];
  const regions = [...(editor?.spec.layout_regions ?? [])].sort((a, b) => a.order - b.order);
  const canUndo = Boolean(history && history.past.length > 0 && !editLocked);
  const canRedo = Boolean(history && history.future.length > 0 && !editLocked);

  return (
    <section className="vd-studio" aria-label="Visual Screen Designer">
      <div className="vd-toolbar">
        <div className="vd-toolbar-group">
          <label className="vd-screen-select">
            <span className="sr-only">Active screen</span>
            <select
              value={activeScreen?.id ?? ''}
              disabled={screens.length === 0}
              onChange={(event) => {
                if (dirty && !window.confirm('Discard unsaved changes to the current screen?')) return;
                onSelectScreen(event.target.value);
              }}
            >
              {screens.length === 0 && <option value="">No screens yet</option>}
              {screens.map((screen) => (
                <option key={screen.id} value={screen.id}>
                  {screen.name} · v{screen.version} ({screen.status.replace('_', ' ')})
                </option>
              ))}
            </select>
          </label>
          {activeScreen && (
            <span className={`uiux-status uiux-status-${activeScreen.status}`}>
              {activeScreen.status.replace('_', ' ')}
            </span>
          )}
          {canEdit && (
            <button
              type="button"
              className="vd-tool-btn"
              onClick={() => setShowNewForm((open) => !open)}
            >
              <Plus size={14} /> New screen
            </button>
          )}
        </div>

        <div className="vd-toolbar-group vd-viewport-group" role="group" aria-label="Responsive preview viewport">
          {([
            ['desktop', Monitor],
            ['tablet', Tablet],
            ['mobile', Smartphone],
          ] as const).map(([mode, Icon]) => (
            <button
              key={mode}
              type="button"
              className={`vd-tool-btn ${viewportMode === mode ? 'is-active' : ''}`}
              aria-pressed={viewportMode === mode}
              onClick={() => setViewportMode(mode)}
            >
              <Icon size={14} />
              <span>{VIEWPORT_PRESETS[mode].label}</span>
            </button>
          ))}
          <select
            className="vd-zoom-select"
            aria-label="Canvas zoom level"
            value={zoom}
            onChange={(event) => setZoom(Number(event.target.value))}
          >
            <option value={0.5}>50%</option>
            <option value={0.75}>75%</option>
            <option value={0.9}>90%</option>
            <option value={1}>100%</option>
            <option value={1.15}>115%</option>
          </select>
        </div>

        <div className="vd-toolbar-group">
          <button type="button" className="vd-icon-btn" title="Undo (Ctrl+Z)" disabled={!canUndo} onClick={handleUndo}>
            <Undo2 size={14} />
          </button>
          <button type="button" className="vd-icon-btn" title="Redo (Ctrl+Shift+Z)" disabled={!canRedo} onClick={handleRedo}>
            <Redo2 size={14} />
          </button>
          <button
            type="button"
            className={`vd-tool-btn ${previewOnly ? 'is-active' : ''}`}
            aria-pressed={previewOnly}
            onClick={() => setPreviewOnly((value) => !value)}
          >
            <Eye size={14} />
            <span>{previewOnly ? 'Design' : 'Preview'}</span>
          </button>
          {canEdit && activeScreen?.status === 'rejected' && (
            <button type="button" className="vd-tool-btn" disabled={returningToDraft} onClick={() => void handleReturnToDraft()}>
              <RotateCcw size={14} />
              <span>{returningToDraft ? 'Updating...' : 'Return to draft'}</span>
            </button>
          )}
          <button
            type="button"
            className="uiux-button uiux-button-primary vd-save-btn"
            disabled={!canEdit || !isDraft || !activeScreen || saving || !dirty}
            onClick={() => void handleSave()}
          >
            {saving ? <LoaderCircle size={14} className="uiux-spin" /> : <Save size={14} />}
            <span>{saving ? 'Saving...' : dirty ? 'Save changes' : 'Saved'}</span>
          </button>
        </div>
      </div>

      {showNewForm && (
        <form className="vd-new-screen-bar" onSubmit={(event) => void handleCreateScreen(event)}>
          <input
            required
            maxLength={200}
            value={newName}
            placeholder="New screen name (e.g. Landing Page)"
            onChange={(event) => setNewName(event.target.value)}
          />
          <input
            maxLength={500}
            value={newDescription}
            placeholder="Short description (optional)"
            onChange={(event) => setNewDescription(event.target.value)}
          />
          <select value={newPlatform} onChange={(event) => setNewPlatform(event.target.value as ScreenPlatform)}>
            <option value="responsive_web">Responsive web</option>
            <option value="web">Web</option>
            <option value="desktop">Desktop</option>
            <option value="tablet">Tablet</option>
            <option value="ios">iOS</option>
            <option value="android">Android</option>
          </select>
          <button type="submit" className="uiux-button uiux-button-primary" disabled={creating}>
            {creating ? 'Creating...' : 'Create draft'}
          </button>
          <button type="button" className="vd-icon-btn" aria-label="Cancel new screen" onClick={() => setShowNewForm(false)}>
            <X size={14} />
          </button>
        </form>
      )}

      {(saveError || saveNotice || (activeScreen && editLocked)) && (
        <div className="vd-status-strip">
          {saveError && <span className="vd-msg-error" role="alert"><AlertCircle size={13} /> {saveError}</span>}
          {!saveError && saveNotice && <span className="vd-msg-ok" role="status"><Check size={13} /> {saveNotice}</span>}
          {activeScreen && !canEdit && (
            <span className="vd-msg-lock"><Lock size={13} /> Read-only access (viewer role)</span>
          )}
          {activeScreen && canEdit && !isDraft && (
            <span className="vd-msg-lock">
              <Lock size={13} /> Only draft screens can be edited (current status: {activeScreen.status.replace('_', ' ')}).
            </span>
          )}
          {dirty && <span className="vd-msg-dirty">Unsaved changes · spec source of truth</span>}
        </div>
      )}

      {!activeScreen || !editor ? (
        <div className="vd-empty-studio">
          <PencilRuler size={30} />
          <h2>No screen selected</h2>
          <p>Create a blank draft screen here or generate screen drafts with the AI engine to start designing visually.</p>
          {canEdit && (
            <button type="button" className="uiux-button uiux-button-primary" onClick={() => setShowNewForm(true)}>
              <Plus size={15} /> Create blank screen
            </button>
          )}
        </div>
      ) : (
        <div className={`vd-workspace ${previewOnly ? 'is-preview' : ''}`}>
          {!previewOnly && (
            <aside className="vd-palette" aria-label="Component library and layers">
              <div className="vd-palette-tabs" role="tablist">
                <button
                  type="button"
                  role="tab"
                  aria-selected={leftTab === 'components'}
                  className={leftTab === 'components' ? 'is-active' : ''}
                  onClick={() => setLeftTab('components')}
                >
                  <Box size={13} /> Components
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={leftTab === 'layers'}
                  className={leftTab === 'layers' ? 'is-active' : ''}
                  onClick={() => setLeftTab('layers')}
                >
                  <Layers3 size={13} /> Layers
                </button>
              </div>

              {leftTab === 'components' ? (
                <div className="vd-palette-body">
                  <label className="vd-palette-search">
                    <Search size={13} aria-hidden="true" />
                    <span className="sr-only">Search components</span>
                    <input
                      value={paletteQuery}
                      placeholder="Search components..."
                      onChange={(event) => setPaletteQuery(event.target.value)}
                    />
                  </label>
                  <p className="vd-palette-hint">Drag onto a region or click to insert.</p>
                  {COMPONENT_CATEGORIES.map((category) => {
                    const items = filteredPalette.filter((item) => item.category === category);
                    if (items.length === 0) return null;
                    return (
                      <div className="vd-palette-group" key={category}>
                        <h4>{category}</h4>
                        <div className="vd-palette-grid">
                          {items.map((item) => {
                            const Icon = COMPONENT_ICONS[item.key] ?? Box;
                            return (
                              <button
                                key={item.key}
                                type="button"
                                className="vd-palette-item"
                                draggable={!editLocked}
                                disabled={editLocked}
                                title={item.description}
                                onDragStart={(event) => handlePaletteDragStart(event, item.key)}
                                onDragEnd={handleDragEnd}
                                onClick={() => addComponentFromPalette(item.key)}
                              >
                                <Icon size={15} aria-hidden="true" />
                                <span>{item.label}</span>
                              </button>
                            );
                          })}
                        </div>
                      </div>
                    );
                  })}
                  {filteredPalette.length === 0 && (
                    <p className="vd-empty-hint">No matching components.</p>
                  )}
                  <div className="vd-palette-group">
                    <h4>Add Region</h4>
                    <div className="vd-region-quick-add">
                      {QUICK_REGION_TYPES.map((type) => (
                        <button key={type} type="button" disabled={editLocked} onClick={() => handleAddRegion(type)}>
                          <Plus size={11} /> {type}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              ) : (
                <div className="vd-palette-body">
                  <button
                    type="button"
                    className={`vd-layer-row vd-layer-screen ${selection.kind === 'screen' ? 'is-selected' : ''}`}
                    onClick={() => setSelection({ kind: 'screen' })}
                  >
                    <Monitor size={13} />
                    <span>{editor.name}</span>
                  </button>
                  {regions.map((region) => (
                    <div className="vd-layer-branch" key={region.id}>
                      <button
                        type="button"
                        className={`vd-layer-row ${selection.kind === 'region' && selection.id === region.id ? 'is-selected' : ''}`}
                        onClick={() => setSelection({ kind: 'region', id: region.id })}
                      >
                        <Layers3 size={13} />
                        <span>{region.name}</span>
                        <small>{region.component_reference_ids.length}</small>
                      </button>
                      {region.component_reference_ids.map((compId) => {
                        const comp = componentById.get(compId);
                        if (!comp) return null;
                        const Icon = COMPONENT_ICONS[comp.component_key] ?? Box;
                        return (
                          <button
                            key={comp.id}
                            type="button"
                            className={`vd-layer-row is-child ${selection.kind === 'component' && selection.id === comp.id ? 'is-selected' : ''}`}
                            onClick={() => setSelection({ kind: 'component', id: comp.id })}
                          >
                            <Icon size={12} />
                            <span>{comp.properties?.title || comp.properties?.label || paletteItemFor(comp.component_key)?.label || comp.component_key}</span>
                          </button>
                        );
                      })}
                    </div>
                  ))}
                  {unassignedComponents.length > 0 && (
                    <div className="vd-layer-branch">
                      <span className="vd-layer-section-label">Unassigned</span>
                      {unassignedComponents.map((comp) => {
                        const Icon = COMPONENT_ICONS[comp.component_key] ?? Box;
                        return (
                          <button
                            key={comp.id}
                            type="button"
                            className={`vd-layer-row is-child ${selection.kind === 'component' && selection.id === comp.id ? 'is-selected' : ''}`}
                            onClick={() => setSelection({ kind: 'component', id: comp.id })}
                          >
                            <Icon size={12} />
                            <span>{comp.properties?.title || comp.properties?.label || comp.component_key}</span>
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}
            </aside>
          )}

          <div
            className="vd-canvas-stage"
            onClick={(event) => {
              if (event.target === event.currentTarget) setSelection({ kind: 'screen' });
            }}
          >
            <div
              className="vd-device-frame"
              style={{
                width: `${preset.width}px`,
                minHeight: `${Math.min(preset.height, 640)}px`,
                transform: `scale(${zoom})`,
                transformOrigin: 'top center',
              }}
              data-viewport={viewportMode}
            >
              <div className="vd-device-bar">
                <div className="vd-device-dots" aria-hidden="true"><span /><span /><span /></div>
                <span className="vd-device-title">{editor.name}</span>
                <span className="vd-device-size">{preset.label} · {preset.width} × {preset.height}</span>
              </div>

              <div
                className="vd-canvas-surface"
                onDragOver={(event) => {
                  if (regions.length === 0 && !editLocked) event.preventDefault();
                }}
                onDrop={regions.length === 0 ? handleEmptyCanvasDrop : undefined}
                onClick={(event) => {
                  if (event.target === event.currentTarget) setSelection({ kind: 'screen' });
                }}
              >
                {regions.length === 0 ? (
                  <div className="vd-canvas-empty">
                    <LayoutPanelTop size={24} />
                    <strong>Empty canvas</strong>
                    <span>Drag a component from the library or add a layout region to start building.</span>
                  </div>
                ) : (
                  regions.map((region) => {
                    const isRegionSelected = !previewOnly && selection.kind === 'region' && selection.id === region.id;
                    const isRegionOver = !previewOnly && dropTarget?.regionId === region.id;
                    const regionCss = toRegionInlineStyle(region.style) as CSSProperties;
                    return (
                      <section
                        key={region.id}
                        className={`vd-region region-${region.region_type} ${isRegionSelected ? 'is-selected' : ''} ${isRegionOver ? 'is-drag-over' : ''}`}
                        onClick={(event) => {
                          event.stopPropagation();
                          if (!previewOnly) setSelection({ kind: 'region', id: region.id });
                        }}
                        onDragOver={(event) => handleRegionDragOver(event, region.id, region.component_reference_ids.length)}
                        onDragLeave={(event) => {
                          if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
                            setDropTarget((cur) => (cur?.regionId === region.id ? null : cur));
                          }
                        }}
                        onDrop={(event) => handleDrop(event, region.id, dropTarget?.regionId === region.id ? dropTarget.index : region.component_reference_ids.length)}
                      >
                        {!previewOnly && (
                          <div className="vd-region-label">
                            <span>{region.name}</span>
                            <small>{region.region_type}</small>
                          </div>
                        )}
                        <div className="vd-region-content" style={regionCss}>
                          {region.component_reference_ids.length === 0 && !previewOnly && (
                            <div className="vd-region-drop-empty">
                              Drop components here
                            </div>
                          )}
                          {region.component_reference_ids.map((compId, index) => {
                            const comp = componentById.get(compId);
                            if (!comp) return null;
                            const isCompSelected = !previewOnly && selection.kind === 'component' && selection.id === comp.id;
                            const showBeforeIndicator = !previewOnly && dropTarget?.regionId === region.id && dropTarget.index === index;
                            return (
                              <div
                                key={comp.id}
                                className={`vd-comp-wrapper ${isCompSelected ? 'is-selected' : ''} ${showBeforeIndicator ? 'is-drop-before' : ''}`}
                                draggable={!previewOnly && !editLocked}
                                onDragStart={(event) => handleCanvasDragStart(event, comp.id)}
                                onDragEnd={handleDragEnd}
                                onDragOver={(event) => {
                                  event.stopPropagation();
                                  handleRegionDragOver(event, region.id, index);
                                }}
                                onDrop={(event) => handleDrop(event, region.id, index)}
                                onClick={(event) => {
                                  event.stopPropagation();
                                  if (!previewOnly) setSelection({ kind: 'component', id: comp.id });
                                }}
                              >
                                {!previewOnly && (
                                  <div className="vd-comp-chrome" aria-hidden="true">
                                    {!editLocked && <GripVertical size={11} />}
                                    <span>{paletteItemFor(comp.component_key)?.label ?? comp.component_key}</span>
                                  </div>
                                )}
                                <CanvasComponentPreview component={comp} />
                              </div>
                            );
                          })}
                          {!previewOnly && dropTarget?.regionId === region.id && dropTarget.index >= region.component_reference_ids.length && (
                            <div className="vd-drop-line" />
                          )}
                        </div>
                      </section>
                    );
                  })
                )}

                {unassignedComponents.length > 0 && !previewOnly && (
                  <section className="vd-region vd-unassigned-region">
                    <div className="vd-region-label">
                      <span>Unassigned components</span>
                      <small>drag into a region</small>
                    </div>
                    <div className="vd-region-content">
                      {unassignedComponents.map((comp) => (
                        <div
                          key={comp.id}
                          className={`vd-comp-wrapper ${selection.kind === 'component' && selection.id === comp.id ? 'is-selected' : ''}`}
                          draggable={!editLocked}
                          onDragStart={(event) => handleCanvasDragStart(event, comp.id)}
                          onDragEnd={handleDragEnd}
                          onClick={(event) => {
                            event.stopPropagation();
                            setSelection({ kind: 'component', id: comp.id });
                          }}
                        >
                          <div className="vd-comp-chrome" aria-hidden="true">
                            {!editLocked && <GripVertical size={11} />}
                            <span>{paletteItemFor(comp.component_key)?.label ?? comp.component_key}</span>
                          </div>
                          <CanvasComponentPreview component={comp} />
                        </div>
                      ))}
                    </div>
                  </section>
                )}
              </div>
            </div>
          </div>

          {!previewOnly && (
            <PropertiesInspector
              selection={selection}
              name={editor.name}
              description={editor.description}
              spec={editor.spec}
              designSystem={designSystem}
              readOnly={readOnly}
              onNameChange={(nextName) => commitEdit((current) => ({ ...current, name: nextName }))}
              onDescriptionChange={(nextDesc) => commitEdit((current) => ({ ...current, description: nextDesc }))}
              onScreenMetaChange={(patch) => commitEdit((current) => ({
                ...current,
                spec: {
                  ...current.spec,
                  purpose: patch.purpose !== undefined ? patch.purpose : current.spec.purpose,
                  metadata: {
                    ...current.spec.metadata,
                    screen_type: patch.screen_type !== undefined ? patch.screen_type : current.spec.metadata.screen_type,
                    platform: patch.platform !== undefined ? patch.platform : current.spec.metadata.platform,
                  },
                  viewport: {
                    ...current.spec.viewport,
                    width: patch.viewportWidth !== undefined ? patch.viewportWidth : current.spec.viewport.width,
                    height: patch.viewportHeight !== undefined ? patch.viewportHeight : current.spec.viewport.height,
                    orientation: patch.viewportOrientation !== undefined ? patch.viewportOrientation : current.spec.viewport.orientation,
                  },
                },
              }))}
              onAddRegion={handleAddRegion}
              onUpdateRegion={(regionId, patch) => commitEdit((current) => ({
                ...current,
                spec: updateRegion(current.spec, regionId, patch),
              }))}
              onUpdateRegionStyle={(regionId, style: Partial<RegionVisualStyle>) => commitEdit((current) => ({
                ...current,
                spec: updateRegionStyle(current.spec, regionId, style),
              }))}
              onMoveRegion={(regionId, direction) => commitEdit((current) => ({
                ...current,
                spec: moveRegion(current.spec, regionId, direction),
              }))}
              onRemoveRegion={(regionId) => {
                commitEdit((current) => ({
                  ...current,
                  spec: removeRegion(current.spec, regionId),
                }));
                setSelection({ kind: 'screen' });
              }}
              onUpdateComponent={(componentId, patch: { purpose?: string; region_id?: string | null; properties?: Partial<ScreenComponentProperties> }) =>
                commitEdit((current) => ({
                  ...current,
                  spec: updateComponent(current.spec, componentId, patch),
                }))
              }
              onUpdateComponentStyle={(componentId, style: Partial<ComponentVisualStyle>) =>
                commitEdit((current) => ({
                  ...current,
                  spec: updateComponentStyle(current.spec, componentId, style),
                }))
              }
              onStepComponent={(componentId, direction) =>
                commitEdit((current) => ({
                  ...current,
                  spec: stepComponentInRegion(current.spec, componentId, direction),
                }))
              }
              onDuplicateComponent={(componentId) => {
                let createdId: string | null = null;
                setHistory((current) => {
                  if (!current) return current;
                  const duplicated = duplicateComponent(current.present.spec, componentId);
                  createdId = duplicated.componentId;
                  return recordChange(current, { ...current.present, spec: duplicated.spec });
                });
                setDirty(true);
                setSaveNotice('');
                setSaveError('');
                if (createdId) setSelection({ kind: 'component', id: createdId });
              }}
              onRemoveComponent={(componentId) => {
                commitEdit((current) => ({
                  ...current,
                  spec: removeComponent(current.spec, componentId),
                }));
                setSelection({ kind: 'screen' });
              }}
            />
          )}
        </div>
      )}
    </section>
  );
}
