import {
  AlignCenter,
  AlignJustify,
  AlignLeft,
  AlignRight,
  ArrowDown,
  ArrowUp,
  Copy,
  Layers3,
  LayoutTemplate,
  Plus,
  Settings2,
  Trash2,
} from 'lucide-react';
import type {
  ComponentVisualStyle,
  DesignSystem,
  DimensionUnit,
  RegionVisualStyle,
  ScreenComponentProperties,
  ScreenDesignSpecification,
  ScreenPlatform,
} from '../../services/api';
import {
  isValidHexColor,
  paletteItemFor,
  type RegionType,
} from './designerModel';

type Selection =
  | { kind: 'screen' }
  | { kind: 'region'; id: string }
  | { kind: 'component'; id: string };

type Props = {
  selection: Selection;
  name: string;
  description: string;
  spec: ScreenDesignSpecification;
  designSystem: DesignSystem | null;
  readOnly: boolean;
  onNameChange: (name: string) => void;
  onDescriptionChange: (description: string) => void;
  onScreenMetaChange: (patch: {
    screen_type?: string;
    platform?: ScreenPlatform;
    purpose?: string;
    viewportWidth?: number;
    viewportHeight?: number;
    viewportOrientation?: 'portrait' | 'landscape' | 'any';
  }) => void;
  onAddRegion: (regionType: RegionType) => void;
  onUpdateRegion: (regionId: string, patch: { name?: string; description?: string; region_type?: RegionType }) => void;
  onUpdateRegionStyle: (regionId: string, style: Partial<RegionVisualStyle>) => void;
  onMoveRegion: (regionId: string, direction: 'up' | 'down') => void;
  onRemoveRegion: (regionId: string) => void;
  onUpdateComponent: (componentId: string, patch: { purpose?: string; region_id?: string | null; properties?: Partial<ScreenComponentProperties> }) => void;
  onUpdateComponentStyle: (componentId: string, style: Partial<ComponentVisualStyle>) => void;
  onStepComponent: (componentId: string, direction: 'up' | 'down') => void;
  onDuplicateComponent: (componentId: string) => void;
  onRemoveComponent: (componentId: string) => void;
};

const VARIANT_OPTIONS = ['primary', 'secondary', 'tertiary', 'danger', 'success', 'warning', 'info', 'outlined', 'filled'] as const;
const CHART_OPTIONS = ['bar', 'line', 'pie', 'area', 'scatter'] as const;
const REGION_TYPES: RegionType[] = ['header', 'navigation', 'main', 'sidebar', 'footer', 'modal', 'custom'];

function parseOptionalNumber(raw: string): number | null {
  if (raw.trim() === '') return null;
  const parsed = Number(raw);
  return Number.isFinite(parsed) ? parsed : null;
}

function ColorInput({
  label,
  value,
  disabled,
  colorTokens,
  onChange,
}: {
  label: string;
  value?: string | null;
  disabled: boolean;
  colorTokens: { id: string; name: string; hex: string }[];
  onChange: (next: string | null) => void;
}) {
  const safeHex = value && isValidHexColor(value) ? value.slice(0, 7) : '#1e293b';
  return (
    <div className="vd-prop-color">
      <div className="vd-prop-color-row">
        <span>{label}</span>
        <div className="vd-prop-color-controls">
          <input
            type="color"
            aria-label={`${label} color picker`}
            disabled={disabled}
            value={safeHex}
            onChange={(event) => onChange(event.target.value)}
          />
          <input
            type="text"
            aria-label={`${label} hex value`}
            disabled={disabled}
            value={value ?? ''}
            placeholder="#1e293b"
            maxLength={9}
            onChange={(event) => {
              const next = event.target.value.trim();
              onChange(next === '' ? null : next);
            }}
          />
          {value && !disabled && (
            <button type="button" className="vd-mini-clear" title="Clear color" onClick={() => onChange(null)}>×</button>
          )}
        </div>
      </div>
      {value && !isValidHexColor(value) && (
        <small className="vd-prop-error">Use hex format like #6E4DE5</small>
      )}
      {colorTokens.length > 0 && !disabled && (
        <div className="vd-token-swatches" aria-label={`${label} design token swatches`}>
          {colorTokens.slice(0, 8).map((token) => (
            <button
              key={token.id}
              type="button"
              className="vd-token-swatch"
              title={`${token.name} (${token.hex})`}
              style={{ backgroundColor: token.hex }}
              onClick={() => onChange(token.hex)}
            />
          ))}
        </div>
      )}
    </div>
  );
}

export default function PropertiesInspector(props: Props) {
  const { selection, name, description, spec, designSystem, readOnly } = props;
  const colorTokens = (designSystem?.specification.tokens ?? [])
    .filter((token): token is Extract<typeof token, { category: 'color' }> => token.category === 'color' && isValidHexColor(token.value.light))
    .map((token) => ({ id: token.id, name: token.name, hex: token.value.light }));
  const allTokens = designSystem?.specification.tokens ?? [];

  if (selection.kind === 'component') {
    const component = (spec.component_references ?? []).find((c) => c.id === selection.id);
    if (!component) {
      return <aside className="vd-inspector"><p className="vd-empty-hint">Select a component or region to inspect properties.</p></aside>;
    }
    const palette = paletteItemFor(component.component_key);
    const cProps = component.properties ?? { design_token_ids: [] };
    const style = cProps.style ?? {};
    const supported = new Set(palette?.supportedProperties ?? ['label', 'title', 'text', 'placeholder', 'variant']);
    const regions = spec.layout_regions ?? [];

    const setProp = (patch: Partial<ScreenComponentProperties>) => {
      props.onUpdateComponent(component.id, { properties: patch });
    };
    const setStyle = (patch: Partial<ComponentVisualStyle>) => {
      props.onUpdateComponentStyle(component.id, patch);
    };
    const toggleTokenId = (tokenId: string) => {
      const current = cProps.design_token_ids ?? [];
      const next = current.includes(tokenId)
        ? current.filter((id) => id !== tokenId)
        : [...current, tokenId];
      setProp({ design_token_ids: next });
    };

    return (
      <aside className="vd-inspector" aria-label="Component properties inspector">
        <header className="vd-inspector-head">
          <div>
            <span className="vd-eyebrow">COMPONENT</span>
            <h3>{palette?.label ?? component.component_key}</h3>
            <code>{component.id}</code>
          </div>
          <div className="vd-inspector-actions">
            <button type="button" title="Move up" disabled={readOnly} onClick={() => props.onStepComponent(component.id, 'up')}><ArrowUp size={13} /></button>
            <button type="button" title="Move down" disabled={readOnly} onClick={() => props.onStepComponent(component.id, 'down')}><ArrowDown size={13} /></button>
            <button type="button" title="Duplicate" disabled={readOnly} onClick={() => props.onDuplicateComponent(component.id)}><Copy size={13} /></button>
            <button type="button" title="Delete" className="is-danger" disabled={readOnly} onClick={() => props.onRemoveComponent(component.id)}><Trash2 size={13} /></button>
          </div>
        </header>

        <div className="vd-inspector-body">
          <section className="vd-prop-section">
            <h4>Placement &amp; Purpose</h4>
            <label className="vd-field">
              <span>Region</span>
              <select
                disabled={readOnly}
                value={component.region_id ?? ''}
                onChange={(event) => props.onUpdateComponent(component.id, { region_id: event.target.value || null })}
              >
                <option value="">Unassigned</option>
                {regions.map((region) => (
                  <option key={region.id} value={region.id}>{region.name}</option>
                ))}
              </select>
            </label>
            <label className="vd-field">
              <span>Purpose</span>
              <textarea
                rows={2}
                disabled={readOnly}
                maxLength={1000}
                value={component.purpose}
                onChange={(event) => props.onUpdateComponent(component.id, { purpose: event.target.value })}
              />
            </label>
          </section>

          <section className="vd-prop-section">
            <h4>Text &amp; Content</h4>
            {supported.has('label') && (
              <label className="vd-field">
                <span>Label</span>
                <input disabled={readOnly} maxLength={200} value={cProps.label ?? ''} onChange={(e) => setProp({ label: e.target.value || null })} />
              </label>
            )}
            {supported.has('title') && (
              <label className="vd-field">
                <span>Title</span>
                <input disabled={readOnly} maxLength={300} value={cProps.title ?? ''} onChange={(e) => setProp({ title: e.target.value || null })} />
              </label>
            )}
            {supported.has('text') && (
              <label className="vd-field">
                <span>Text / Body</span>
                <textarea rows={3} disabled={readOnly} maxLength={1000} value={cProps.text ?? ''} onChange={(e) => setProp({ text: e.target.value || null })} />
              </label>
            )}
            {supported.has('placeholder') && (
              <label className="vd-field">
                <span>Placeholder</span>
                <input disabled={readOnly} maxLength={200} value={cProps.placeholder ?? ''} onChange={(e) => setProp({ placeholder: e.target.value || null })} />
              </label>
            )}
          </section>

          <section className="vd-prop-section">
            <h4>Behavior &amp; Variant</h4>
            {supported.has('variant') && (
              <label className="vd-field">
                <span>Variant</span>
                <select disabled={readOnly} value={cProps.variant ?? ''} onChange={(e) => setProp({ variant: (e.target.value || null) as ScreenComponentProperties['variant'] })}>
                  <option value="">Default</option>
                  {VARIANT_OPTIONS.map((variant) => <option key={variant} value={variant}>{variant}</option>)}
                </select>
              </label>
            )}
            {supported.has('chart_type') && (
              <label className="vd-field">
                <span>Chart type</span>
                <select disabled={readOnly} value={cProps.chart_type ?? 'bar'} onChange={(e) => setProp({ chart_type: e.target.value as ScreenComponentProperties['chart_type'] })}>
                  {CHART_OPTIONS.map((type) => <option key={type} value={type}>{type}</option>)}
                </select>
              </label>
            )}
            {supported.has('page_size') && (
              <label className="vd-field">
                <span>Page size</span>
                <input
                  type="number"
                  min={1}
                  max={500}
                  disabled={readOnly}
                  value={cProps.page_size ?? ''}
                  onChange={(e) => setProp({ page_size: parseOptionalNumber(e.target.value) })}
                />
              </label>
            )}
            <div className="vd-check-grid">
              {supported.has('required') && (
                <label className="vd-check"><input type="checkbox" disabled={readOnly} checked={Boolean(cProps.required)} onChange={(e) => setProp({ required: e.target.checked })} /> Required</label>
              )}
              {supported.has('disabled') && (
                <label className="vd-check"><input type="checkbox" disabled={readOnly} checked={Boolean(cProps.disabled)} onChange={(e) => setProp({ disabled: e.target.checked })} /> Disabled</label>
              )}
              {supported.has('read_only') && (
                <label className="vd-check"><input type="checkbox" disabled={readOnly} checked={Boolean(cProps.read_only)} onChange={(e) => setProp({ read_only: e.target.checked })} /> Read only</label>
              )}
              {supported.has('sortable') && (
                <label className="vd-check"><input type="checkbox" disabled={readOnly} checked={Boolean(cProps.sortable)} onChange={(e) => setProp({ sortable: e.target.checked })} /> Sortable</label>
              )}
              {supported.has('filterable') && (
                <label className="vd-check"><input type="checkbox" disabled={readOnly} checked={Boolean(cProps.filterable)} onChange={(e) => setProp({ filterable: e.target.checked })} /> Filterable</label>
              )}
              {supported.has('searchable') && (
                <label className="vd-check"><input type="checkbox" disabled={readOnly} checked={Boolean(cProps.searchable)} onChange={(e) => setProp({ searchable: e.target.checked })} /> Searchable</label>
              )}
            </div>
          </section>

          <section className="vd-prop-section">
            <h4>Colors &amp; Border</h4>
            <ColorInput label="Background" value={style.background_color} disabled={readOnly} colorTokens={colorTokens} onChange={(v) => setStyle({ background_color: v })} />
            <ColorInput label="Text" value={style.text_color} disabled={readOnly} colorTokens={colorTokens} onChange={(v) => setStyle({ text_color: v })} />
            <ColorInput label="Border" value={style.border_color} disabled={readOnly} colorTokens={colorTokens} onChange={(v) => setStyle({ border_color: v })} />
            <div className="vd-field-row">
              <label className="vd-field">
                <span>Border (px)</span>
                <input type="number" min={0} max={20} disabled={readOnly} value={style.border_width_px ?? ''} onChange={(e) => setStyle({ border_width_px: parseOptionalNumber(e.target.value) })} />
              </label>
              <label className="vd-field">
                <span>Radius (px)</span>
                <input type="number" min={0} max={200} disabled={readOnly} value={style.border_radius_px ?? ''} onChange={(e) => setStyle({ border_radius_px: parseOptionalNumber(e.target.value) })} />
              </label>
              <label className="vd-field">
                <span>Opacity</span>
                <input type="number" min={0} max={1} step={0.05} disabled={readOnly} value={style.opacity ?? ''} onChange={(e) => setStyle({ opacity: parseOptionalNumber(e.target.value) })} />
              </label>
            </div>
          </section>

          <section className="vd-prop-section">
            <h4>Dimensions &amp; Spacing</h4>
            <div className="vd-field-row two">
              <label className="vd-field">
                <span>Width</span>
                <div className="vd-unit-input">
                  <input type="number" min={1} max={10000} disabled={readOnly} value={style.width_value ?? ''} onChange={(e) => setStyle({ width_value: parseOptionalNumber(e.target.value), width_unit: style.width_unit ?? 'px' })} />
                  <select disabled={readOnly} value={style.width_unit ?? 'px'} onChange={(e) => setStyle({ width_unit: e.target.value as DimensionUnit })}>
                    <option value="px">px</option><option value="percent">%</option><option value="rem">rem</option><option value="em">em</option>
                  </select>
                </div>
              </label>
              <label className="vd-field">
                <span>Min height</span>
                <div className="vd-unit-input">
                  <input type="number" min={1} max={10000} disabled={readOnly} value={style.height_value ?? ''} onChange={(e) => setStyle({ height_value: parseOptionalNumber(e.target.value), height_unit: style.height_unit ?? 'px' })} />
                  <select disabled={readOnly} value={style.height_unit ?? 'px'} onChange={(e) => setStyle({ height_unit: e.target.value as DimensionUnit })}>
                    <option value="px">px</option><option value="percent">%</option><option value="rem">rem</option><option value="em">em</option>
                  </select>
                </div>
              </label>
            </div>
            <div className="vd-field-row two">
              <label className="vd-field"><span>Padding X</span><input type="number" min={0} max={200} disabled={readOnly} value={style.padding_x_px ?? ''} onChange={(e) => setStyle({ padding_x_px: parseOptionalNumber(e.target.value) })} /></label>
              <label className="vd-field"><span>Padding Y</span><input type="number" min={0} max={200} disabled={readOnly} value={style.padding_y_px ?? ''} onChange={(e) => setStyle({ padding_y_px: parseOptionalNumber(e.target.value) })} /></label>
              <label className="vd-field"><span>Margin top</span><input type="number" min={0} max={200} disabled={readOnly} value={style.margin_top_px ?? ''} onChange={(e) => setStyle({ margin_top_px: parseOptionalNumber(e.target.value) })} /></label>
              <label className="vd-field"><span>Margin bottom</span><input type="number" min={0} max={200} disabled={readOnly} value={style.margin_bottom_px ?? ''} onChange={(e) => setStyle({ margin_bottom_px: parseOptionalNumber(e.target.value) })} /></label>
            </div>
          </section>

          <section className="vd-prop-section">
            <h4>Typography &amp; Alignment</h4>
            <div className="vd-field-row">
              <label className="vd-field"><span>Size (px)</span><input type="number" min={8} max={128} disabled={readOnly} value={style.font_size_px ?? ''} onChange={(e) => setStyle({ font_size_px: parseOptionalNumber(e.target.value) })} /></label>
              <label className="vd-field">
                <span>Weight</span>
                <select disabled={readOnly} value={style.font_weight ?? ''} onChange={(e) => setStyle({ font_weight: parseOptionalNumber(e.target.value) })}>
                  <option value="">Auto</option>
                  {[300, 400, 500, 600, 700, 800].map((w) => <option key={w} value={w}>{w}</option>)}
                </select>
              </label>
              <label className="vd-field"><span>Line ht</span><input type="number" min={0.8} max={4} step={0.1} disabled={readOnly} value={style.line_height ?? ''} onChange={(e) => setStyle({ line_height: parseOptionalNumber(e.target.value) })} /></label>
            </div>
            <div className="vd-field">
              <span>Text align</span>
              <div className="vd-seg-group">
                {([
                  ['left', AlignLeft],
                  ['center', AlignCenter],
                  ['right', AlignRight],
                  ['justify', AlignJustify],
                ] as const).map(([align, Icon]) => (
                  <button
                    key={align}
                    type="button"
                    disabled={readOnly}
                    aria-label={`Align text ${align}`}
                    className={style.text_align === align ? 'is-active' : ''}
                    onClick={() => setStyle({ text_align: style.text_align === align ? null : align })}
                  >
                    <Icon size={13} />
                  </button>
                ))}
              </div>
            </div>
            <label className="vd-field">
              <span>Self align</span>
              <select disabled={readOnly} value={style.align_self ?? ''} onChange={(e) => setStyle({ align_self: (e.target.value || null) as ComponentVisualStyle['align_self'] })}>
                <option value="">Default</option>
                <option value="stretch">Stretch</option>
                <option value="start">Start</option>
                <option value="center">Center</option>
                <option value="end">End</option>
              </select>
            </label>
          </section>

          {allTokens.length > 0 && (
            <section className="vd-prop-section">
              <h4>Design System Tokens</h4>
              <div className="vd-token-pills">
                {allTokens.map((token) => {
                  const active = (cProps.design_token_ids ?? []).includes(token.id);
                  return (
                    <button
                      key={token.id}
                      type="button"
                      disabled={readOnly}
                      className={active ? 'is-active' : ''}
                      onClick={() => toggleTokenId(token.id)}
                    >
                      {token.name}
                    </button>
                  );
                })}
              </div>
            </section>
          )}
        </div>
      </aside>
    );
  }

  if (selection.kind === 'region') {
    const region = (spec.layout_regions ?? []).find((r) => r.id === selection.id);
    if (!region) {
      return <aside className="vd-inspector"><p className="vd-empty-hint">Select a region to edit layout properties.</p></aside>;
    }
    const style = region.style ?? {};
    return (
      <aside className="vd-inspector" aria-label="Region properties inspector">
        <header className="vd-inspector-head">
          <div>
            <span className="vd-eyebrow">LAYOUT REGION</span>
            <h3>{region.name}</h3>
            <code>{region.id}</code>
          </div>
          <div className="vd-inspector-actions">
            <button type="button" title="Move region up" disabled={readOnly} onClick={() => props.onMoveRegion(region.id, 'up')}><ArrowUp size={13} /></button>
            <button type="button" title="Move region down" disabled={readOnly} onClick={() => props.onMoveRegion(region.id, 'down')}><ArrowDown size={13} /></button>
            <button type="button" title="Delete region" className="is-danger" disabled={readOnly} onClick={() => props.onRemoveRegion(region.id)}><Trash2 size={13} /></button>
          </div>
        </header>
        <div className="vd-inspector-body">
          <section className="vd-prop-section">
            <h4><Layers3 size={13} /> Identity</h4>
            <label className="vd-field">
              <span>Name</span>
              <input disabled={readOnly} maxLength={150} value={region.name} onChange={(e) => props.onUpdateRegion(region.id, { name: e.target.value })} />
            </label>
            <label className="vd-field">
              <span>Region type</span>
              <select disabled={readOnly} value={region.region_type} onChange={(e) => props.onUpdateRegion(region.id, { region_type: e.target.value as RegionType })}>
                {REGION_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </label>
            <label className="vd-field">
              <span>Description</span>
              <textarea rows={2} disabled={readOnly} maxLength={2000} value={region.description} onChange={(e) => props.onUpdateRegion(region.id, { description: e.target.value })} />
            </label>
          </section>
          <section className="vd-prop-section">
            <h4><LayoutTemplate size={13} /> Layout</h4>
            <div className="vd-field-row two">
              <label className="vd-field">
                <span>Direction</span>
                <select disabled={readOnly} value={style.direction ?? 'column'} onChange={(e) => props.onUpdateRegionStyle(region.id, { direction: e.target.value as RegionVisualStyle['direction'] })}>
                  <option value="column">Column</option>
                  <option value="row">Row (wrap)</option>
                  <option value="grid">Grid</option>
                </select>
              </label>
              <label className="vd-field">
                <span>Align items</span>
                <select disabled={readOnly} value={style.align_items ?? 'stretch'} onChange={(e) => props.onUpdateRegionStyle(region.id, { align_items: e.target.value as RegionVisualStyle['align_items'] })}>
                  <option value="stretch">Stretch</option>
                  <option value="start">Start</option>
                  <option value="center">Center</option>
                  <option value="end">End</option>
                </select>
              </label>
            </div>
            {style.direction === 'grid' && (
              <label className="vd-field">
                <span>Grid columns</span>
                <input type="number" min={1} max={6} disabled={readOnly} value={style.grid_columns ?? 2} onChange={(e) => props.onUpdateRegionStyle(region.id, { grid_columns: parseOptionalNumber(e.target.value) ?? 2 })} />
              </label>
            )}
            <div className="vd-field-row">
              <label className="vd-field"><span>Padding</span><input type="number" min={0} max={200} disabled={readOnly} value={style.padding_px ?? ''} onChange={(e) => props.onUpdateRegionStyle(region.id, { padding_px: parseOptionalNumber(e.target.value) })} /></label>
              <label className="vd-field"><span>Gap</span><input type="number" min={0} max={200} disabled={readOnly} value={style.gap_px ?? ''} onChange={(e) => props.onUpdateRegionStyle(region.id, { gap_px: parseOptionalNumber(e.target.value) })} /></label>
              <label className="vd-field"><span>Radius</span><input type="number" min={0} max={200} disabled={readOnly} value={style.border_radius_px ?? ''} onChange={(e) => props.onUpdateRegionStyle(region.id, { border_radius_px: parseOptionalNumber(e.target.value) })} /></label>
            </div>
          </section>
          <section className="vd-prop-section">
            <h4>Colors</h4>
            <ColorInput label="Background" value={style.background_color} disabled={readOnly} colorTokens={colorTokens} onChange={(v) => props.onUpdateRegionStyle(region.id, { background_color: v })} />
            <ColorInput label="Border" value={style.border_color} disabled={readOnly} colorTokens={colorTokens} onChange={(v) => props.onUpdateRegionStyle(region.id, { border_color: v })} />
          </section>
        </div>
      </aside>
    );
  }

  return (
    <aside className="vd-inspector" aria-label="Screen properties inspector">
      <header className="vd-inspector-head">
        <div>
          <span className="vd-eyebrow">SCREEN SETTINGS</span>
          <h3>{name || 'Untitled screen'}</h3>
          <code>{spec.metadata.platform} · {spec.viewport.width}×{spec.viewport.height}</code>
        </div>
        <Settings2 size={16} />
      </header>
      <div className="vd-inspector-body">
        <section className="vd-prop-section">
          <h4>Identity</h4>
          <label className="vd-field">
            <span>Screen name</span>
            <input disabled={readOnly} maxLength={200} value={name} onChange={(e) => props.onNameChange(e.target.value)} />
          </label>
          <label className="vd-field">
            <span>Description</span>
            <textarea rows={2} disabled={readOnly} maxLength={5000} value={description} onChange={(e) => props.onDescriptionChange(e.target.value)} />
          </label>
          <label className="vd-field">
            <span>Purpose</span>
            <textarea rows={2} disabled={readOnly} maxLength={2000} value={spec.purpose ?? ''} onChange={(e) => props.onScreenMetaChange({ purpose: e.target.value })} />
          </label>
          <div className="vd-field-row two">
            <label className="vd-field">
              <span>Screen type</span>
              <input disabled={readOnly} maxLength={100} value={spec.metadata.screen_type} onChange={(e) => props.onScreenMetaChange({ screen_type: e.target.value })} />
            </label>
            <label className="vd-field">
              <span>Platform</span>
              <select disabled={readOnly} value={spec.metadata.platform} onChange={(e) => props.onScreenMetaChange({ platform: e.target.value as ScreenPlatform })}>
                <option value="web">Web</option>
                <option value="responsive_web">Responsive web</option>
                <option value="desktop">Desktop</option>
                <option value="tablet">Tablet</option>
                <option value="ios">iOS</option>
                <option value="android">Android</option>
              </select>
            </label>
          </div>
        </section>
        <section className="vd-prop-section">
          <h4>Default Spec Viewport</h4>
          <div className="vd-field-row">
            <label className="vd-field"><span>Width</span><input type="number" min={100} max={10000} disabled={readOnly} value={spec.viewport.width} onChange={(e) => props.onScreenMetaChange({ viewportWidth: parseOptionalNumber(e.target.value) ?? spec.viewport.width })} /></label>
            <label className="vd-field"><span>Height</span><input type="number" min={100} max={10000} disabled={readOnly} value={spec.viewport.height} onChange={(e) => props.onScreenMetaChange({ viewportHeight: parseOptionalNumber(e.target.value) ?? spec.viewport.height })} /></label>
            <label className="vd-field">
              <span>Orient</span>
              <select disabled={readOnly} value={spec.viewport.orientation} onChange={(e) => props.onScreenMetaChange({ viewportOrientation: e.target.value as 'portrait' | 'landscape' | 'any' })}>
                <option value="any">Any</option>
                <option value="portrait">Portrait</option>
                <option value="landscape">Landscape</option>
              </select>
            </label>
          </div>
        </section>
        {!readOnly && (
          <section className="vd-prop-section">
            <h4>Add Layout Region</h4>
            <div className="vd-add-region-grid">
              {REGION_TYPES.map((type) => (
                <button key={type} type="button" onClick={() => props.onAddRegion(type)}>
                  <Plus size={12} /> {type}
                </button>
              ))}
            </div>
          </section>
        )}
        <p className="vd-hint">Click any region or component on the canvas to edit its properties, or drag components from the left library.</p>
      </div>
    </aside>
  );
}
