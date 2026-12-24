import { ArrowUpRight, Accessibility, ArrowRight, FileText, LayoutTemplate, PencilRuler, ShieldCheck } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { ArchitectureRecord, Requirement, ScreenDesign, UIUXValidationResult } from '../../services/api';
import { platformLabel } from './viewModel';

type Props = {
  screen: ScreenDesign | null;
  screens: ScreenDesign[];
  requirements: Requirement[];
  architectures: ArchitectureRecord[];
  validation?: UIUXValidationResult;
  onOpenDesigner?: () => void;
};

function EmptyBlock({ children }: { children: string }) {
  return <p className="uiux-muted uiux-detail-empty">{children}</p>;
}

function DetailSection({ title, icon, children }: { title: string; icon: React.ReactNode; children: React.ReactNode }) {
  return <section className="uiux-detail-section"><h3>{icon}{title}</h3>{children}</section>;
}

export default function ScreenInspector({ screen, screens, requirements, architectures, validation, onOpenDesigner }: Props) {
  if (!screen) return <div className="uiux-inspector uiux-empty"><LayoutTemplate size={24} /><strong>Select a screen</strong><span>Choose a screen from the gallery to inspect its structured specification.</span></div>;
  const spec = screen.specification;
  const componentNames = new Map((spec.component_references ?? []).map((component) => [component.id, component.component_key]));
  const requirementById = new Map(requirements.map((requirement) => [requirement.id, requirement]));
  const sourceRequirementIds = spec.source_requirement_ids ?? [];
  const architectureId = screen.architecture_id ?? spec.source_architecture_id;
  const linkedArchitecture = architectures.find((architecture) => architecture.id === architectureId);
  const statusFindings = validation?.findings.filter((finding) => finding.screen_id === screen.id || finding.screen_id === null) ?? [];
  const targetNames = new Map(screens.map((item) => [item.id, item.name]));

  return <article className="uiux-inspector">
    <header className="uiux-inspector-header">
      <div>
        <div className="uiux-eyebrow">STRUCTURED SPECIFICATION · NOT A RENDERED UI</div>
        <h2>{screen.name}</h2>
        <p>{screen.description || 'No screen description provided.'}</p>
      </div>
      <div className="uiux-inspector-header-actions" style={{ display: 'flex', alignItems: 'center', gap: '8px', flexShrink: 0 }}>
        {onOpenDesigner && (
          <button type="button" className="uiux-button uiux-button-secondary" style={{ minHeight: '30px', padding: '0 10px' }} onClick={onOpenDesigner}>
            <PencilRuler size={13} /> Open in Designer
          </button>
        )}
        <span className={`uiux-status uiux-status-${screen.status}`}>{screen.status.replace('_', ' ')}</span>
      </div>
    </header>
    <div className="uiux-inspector-tags"><span>{spec.metadata.screen_type}</span><span>{platformLabel(spec.metadata.platform)}</span><span>{spec.viewport.width} × {spec.viewport.height} {spec.viewport.unit} · {spec.viewport.orientation}</span><span>Version {screen.version}</span></div>
    {spec.purpose && <div className="uiux-purpose"><strong>Purpose</strong><p>{spec.purpose}</p></div>}

    <DetailSection title="User roles and goals" icon={<FileText size={15} />}>
      {spec.user_roles?.length ? <div className="uiux-role-list">{spec.user_roles.map((role) => <div className="uiux-role-card" key={role.role}>
        <strong>{role.role}</strong>
        <div className="uiux-role-columns">
          <div><small>Goals</small><TextList items={role.goals} /></div>
          <div><small>Information needs</small><TextList items={role.information_needs} /></div>
          <div><small>Available actions</small><TextList items={role.available_actions} /></div>
        </div>
      </div>)}</div> : <EmptyBlock>No user roles are recorded.</EmptyBlock>}
    </DetailSection>

    <DetailSection title="Layout regions" icon={<LayoutTemplate size={15} />}>
      {spec.layout_regions?.length ? <div className="uiux-region-list">{[...spec.layout_regions].sort((a, b) => a.order - b.order).map((region) => <div className="uiux-region-row" key={region.id}>
        <span className="uiux-region-order">{region.order + 1}</span><div><strong>{region.name}</strong><span>{region.region_type} · {region.description}</span>
          {region.component_reference_ids.length > 0 && <small>{region.component_reference_ids.map((id) => componentNames.get(id) ?? id).join(' · ')}</small>}
        </div>
      </div>)}</div> : <EmptyBlock>No layout regions are recorded.</EmptyBlock>}
    </DetailSection>

    <DetailSection title={`UI components (${spec.component_references?.length ?? 0})`} icon={<LayoutTemplate size={15} />}>
      {spec.component_references?.length ? <div className="uiux-component-list">{spec.component_references.map((component) => <div className="uiux-component-card" key={component.id}>
        <div><strong>{component.component_key}</strong><span>{component.purpose}</span></div>
        <small>{component.region_id ? `Region: ${spec.layout_regions?.find((region) => region.id === component.region_id)?.name ?? component.region_id}` : 'No region assigned'}</small>
        <dl>{Object.entries(component.properties ?? {}).filter(([, value]) => value !== null && value !== undefined && (!Array.isArray(value) || value.length > 0)).map(([key, value]) => <div key={key}><dt>{key.replace(/_/g, ' ')}</dt><dd>{Array.isArray(value) ? value.join(', ') : typeof value === 'object' ? JSON.stringify(value) : String(value)}</dd></div>)}</dl>
      </div>)}</div> : <EmptyBlock>No component references are recorded.</EmptyBlock>}
    </DetailSection>

    <DetailSection title="Content and interactions" icon={<ArrowRight size={15} />}>
      <div className="uiux-content-grid">
        <div><h4>Content descriptions</h4>{spec.content_descriptions?.length ? <ul className="uiux-detail-list">{spec.content_descriptions.map((item) => <li key={item.id}><strong>{item.content_type}</strong>{item.description}</li>)}</ul> : <EmptyBlock>No content descriptions recorded.</EmptyBlock>}</div>
        <div><h4>Interactions</h4>{spec.interactions?.length ? <ul className="uiux-detail-list">{spec.interactions.map((item) => <li key={item.id}><strong>{item.trigger}</strong>{item.action} → {item.outcome}</li>)}</ul> : <EmptyBlock>No interactions recorded.</EmptyBlock>}</div>
      </div>
      {spec.validation_behavior?.length ? <div className="uiux-validation-behaviors"><h4>Field validation behavior</h4>{spec.validation_behavior.map((item) => <div key={item.id}><strong>{item.condition}</strong><span>{item.message}{item.prevents_action ? ' · blocks the action' : ''}</span></div>)}</div> : null}
    </DetailSection>

    <DetailSection title="Navigation" icon={<ArrowUpRight size={15} />}>
      {spec.navigation_references?.length ? <div className="uiux-navigation-list">{spec.navigation_references.map((item) => <div key={item.id}>
        <ArrowRight size={14} /><span><strong>{item.label}</strong><small>{item.trigger}{item.condition ? ` · ${item.condition}` : ''}</small></span>
        <b>{targetNames.get(item.target_screen_id) ?? `Unknown screen (${item.target_screen_id})`}</b>
        {item.allowed_user_roles?.length ? <small>Roles: {item.allowed_user_roles.join(', ')}</small> : null}
      </div>)}</div> : <EmptyBlock>No screen transitions are recorded.</EmptyBlock>}
    </DetailSection>

    <DetailSection title="Application states" icon={<ShieldCheck size={15} />}>
      {spec.application_states?.length ? <div className="uiux-state-list">{spec.application_states.map((state) => <div key={state.id}><span className={`uiux-state-dot state-${state.state}`} /><strong>{state.state.replace('_', ' ')}</strong><span>{state.description}</span></div>)}</div> : <EmptyBlock>No loading, empty, success or error states are recorded.</EmptyBlock>}
    </DetailSection>

    <DetailSection title="Responsive behavior" icon={<LayoutTemplate size={15} />}>
      {spec.responsive_behaviors?.length ? <div className="uiux-responsive-list">{spec.responsive_behaviors.map((item) => <div key={item.breakpoint_name}><strong>{item.breakpoint_name}</strong><span>{item.behavior}</span></div>)}</div> : <EmptyBlock>No responsive behaviors are recorded.</EmptyBlock>}
    </DetailSection>

    <DetailSection title="Accessibility considerations" icon={<Accessibility size={15} />}>
      <div className="uiux-a11y-summary"><span>Keyboard navigation: <strong>{spec.accessibility?.keyboard_navigation ? 'Included' : 'Not specified'}</strong></span>
        <div><small>Semantic landmarks</small><TextList items={spec.accessibility?.semantic_landmarks ?? []} /></div>
        <div><small>Focus order</small><TextList items={spec.accessibility?.focus_order ?? []} /></div>
        <div><small>Screen reader notes</small><TextList items={spec.accessibility?.screen_reader_notes ?? []} /></div>
        <div><small>Considerations</small><TextList items={spec.accessibility?.considerations ?? []} /></div>
      </div>
      <p className="uiux-note">These are design recommendations, not an accessibility audit or WCAG conformance claim.</p>
    </DetailSection>

    {validation && <DetailSection title={`Generation validation · ${validation.status}`} icon={<ShieldCheck size={15} />}>
      {statusFindings.length ? <ul className="uiux-detail-list">{statusFindings.map((item, index) => <li key={`${item.rule_id}-${index}`}><strong>{item.severity} · {item.rule_id}</strong>{item.message}</li>)}</ul> : <EmptyBlock>No screen-specific findings were returned for this generation.</EmptyBlock>}
      <p className="uiux-note">Validation is structural and traceability-focused; it does not prove usability or formal correctness.</p>
    </DetailSection>}

    <DetailSection title="Traceability and assumptions" icon={<FileText size={15} />}>
      <div className="uiux-trace-grid"><div><h4>Source requirements</h4>{sourceRequirementIds.length ? <ul className="uiux-detail-list">{sourceRequirementIds.map((id) => {
        const requirement = requirementById.get(id);
        return <li key={id}><strong>{requirement ? `${requirement.requirement_code} · ${requirement.title}` : 'Requirement reference unavailable'}</strong>{requirement?.description ?? id}</li>;
      })}</ul> : <EmptyBlock>No source requirements are linked.</EmptyBlock>}</div>
        <div><h4>Architecture</h4>{linkedArchitecture ? <Link className="uiux-architecture-link" to={`/projects/${screen.project_id}/architecture/${linkedArchitecture.id}`}>{linkedArchitecture.name} · {linkedArchitecture.status}<ArrowUpRight size={13} /></Link> : architectureId ? <span className="uiux-muted">Architecture reference unavailable · {architectureId}</span> : <EmptyBlock>No architecture reference is recorded.</EmptyBlock>}
          <h4>Assumptions</h4>{spec.assumptions?.length ? <TextList items={spec.assumptions} /> : <EmptyBlock>No assumptions recorded.</EmptyBlock>}
        </div>
      </div>
    </DetailSection>
  </article>;
}

function TextList({ items }: { items: string[] }) {
  return items.length ? <ul className="uiux-text-list">{items.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}</ul> : <EmptyBlock>None recorded.</EmptyBlock>;
}
