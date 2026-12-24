import { Accessibility, Palette } from 'lucide-react';
import type { DesignSystem } from '../../services/api';
import { isSafeHexColor } from './viewModel';

export default function DesignSystemPanel({ designSystem }: { designSystem: DesignSystem | null }) {
  if (!designSystem) return <section className="uiux-page-panel">
    <div className="uiux-panel-heading"><div><span className="uiux-eyebrow">PROJECT DESIGN TOKENS</span><h2>Design system</h2></div><Palette size={19} /></div>
    <div className="uiux-empty"><Palette size={23} /><strong>No design system available</strong><span>This project has no design system. The Studio will not create or modify one.</span></div>
  </section>;

  const { specification } = designSystem;
  const categories = [
    ['color', 'Color'],
    ['typography', 'Typography'],
    ['spacing', 'Spacing'],
    ['border_radius', 'Border radius'],
    ['shadow', 'Shadows'],
    ['breakpoint', 'Breakpoints'],
  ] as const;
  return <div className="uiux-design-system">
    <section className="uiux-page-panel uiux-design-system-header">
      <div className="uiux-panel-heading"><div><span className="uiux-eyebrow">READ-ONLY PROJECT TOKENS</span><h2>{designSystem.name}</h2><p>{designSystem.description || 'No description provided.'}</p></div><span className={`uiux-status uiux-status-${designSystem.status}`}>{designSystem.status.replace('_', ' ')}</span></div>
      <div className="uiux-inspector-tags"><span>Version {designSystem.version}</span><span>{specification.tokens.length} tokens</span><span>Updated {new Date(designSystem.updated_at).toLocaleDateString()}</span></div>
    </section>
    {categories.map(([category, label]) => {
      const tokens = specification.tokens.filter((token) => token.category === category);
      return <section className="uiux-page-panel" key={category}>
        <div className="uiux-panel-heading"><div><h2>{label}</h2><p>{tokens.length} {tokens.length === 1 ? 'token' : 'tokens'}</p></div></div>
        {tokens.length ? <div className="uiux-token-grid">{tokens.map((token) => <article className="uiux-token-card" key={token.id}>
          <div className="uiux-token-card-title"><strong>{token.name}</strong><code>{token.id}</code></div>
          {token.category === 'color' ? <div className="uiux-color-values">
            <ColorValue label="Light" value={token.value.light} />
            {token.value.dark && <ColorValue label="Dark" value={token.value.dark} />}
            <span className="uiux-token-meta">Palette · {token.palette}</span>
          </div> : <pre>{JSON.stringify(token.value, null, 2)}</pre>}
        </article>)}</div> : <p className="uiux-muted uiux-empty-inline">No {label.toLowerCase()} tokens are defined.</p>}
      </section>;
    })}
    <section className="uiux-page-panel">
      <div className="uiux-panel-heading"><div><h2>Component conventions</h2><p>Guidance supplied by this project’s design system.</p></div></div>
      {specification.component_conventions.length ? <div className="uiux-convention-list">{specification.component_conventions.map((item) => <article key={item.component_key}><strong>{item.component_key}</strong><span>{item.purpose}</span><ul>{item.guidance.map((guidance, index) => <li key={`${item.component_key}-${index}`}>{guidance}</li>)}</ul></article>)}</div> : <p className="uiux-muted uiux-empty-inline">No component conventions are defined.</p>}
    </section>
    <section className="uiux-page-panel">
      <div className="uiux-panel-heading"><div><h2>Accessibility constraints</h2><p>Design-system guidance; not an accessibility evaluation.</p></div><Accessibility size={19} /></div>
      <dl className="uiux-accessibility-grid">
        <div><dt>Minimum contrast ratio</dt><dd>{specification.accessibility.minimum_contrast_ratio}:1</dd></div>
        <div><dt>Minimum touch target</dt><dd>{specification.accessibility.minimum_touch_target_px}px</dd></div>
        <div><dt>Focus indicator required</dt><dd>{specification.accessibility.focus_indicator_required ? 'Yes' : 'No'}</dd></div>
        <div><dt>Keyboard accessibility required</dt><dd>{specification.accessibility.keyboard_accessibility_required ? 'Yes' : 'No'}</dd></div>
        <div><dt>Reduced motion supported</dt><dd>{specification.accessibility.reduced_motion_supported ? 'Yes' : 'No'}</dd></div>
        <div><dt>Text scaling supported</dt><dd>{specification.accessibility.text_scaling_supported ? 'Yes' : 'No'}</dd></div>
      </dl>
      {specification.accessibility.additional_constraints.length > 0 && <ul className="uiux-detail-list">{specification.accessibility.additional_constraints.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}</ul>}
      <p className="uiux-note">Color values are displayed as swatches only when they match the backend’s validated hexadecimal format.</p>
    </section>
  </div>;
}

function ColorValue({ label, value }: { label: string; value: string }) {
  const safe = isSafeHexColor(value);
  return <div className="uiux-color-value">
    <span className="uiux-color-swatch" aria-label={`${label} color ${value}`} style={safe ? { backgroundColor: value } : undefined} />
    <span><small>{label}</small><code>{value}</code></span>
  </div>;
}
