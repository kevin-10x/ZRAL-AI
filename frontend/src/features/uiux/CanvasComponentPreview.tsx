import {
  AlertTriangle,
  BarChart3,
  Bell,
  ChevronLeft,
  ChevronRight,
  Image as ImageIcon,
  Inbox,
  Info,
  LoaderCircle,
  Search,
  SlidersHorizontal,
} from 'lucide-react';
import type { CSSProperties } from 'react';
import type { ScreenComponentProperties } from '../../services/api';
import { toComponentInlineStyle } from './designerModel';

type ComponentRef = {
  id: string;
  component_key: string;
  purpose: string;
  region_id?: string | null;
  properties?: ScreenComponentProperties;
};

export default function CanvasComponentPreview({ component }: { component: ComponentRef }) {
  const props = component.properties ?? { design_token_ids: [] };
  const customStyle = toComponentInlineStyle(props.style) as CSSProperties;
  const variant = props.variant ?? 'default';

  switch (component.component_key) {
    case 'navigation_bar': {
      const items = (props.text || 'Home · Features · Pricing · Docs')
        .split(/[·,|/\n]+/)
        .map((item) => item.trim())
        .filter(Boolean);
      return (
        <div className={`vd-preview-navbar variant-${variant}`} style={customStyle}>
          <strong className="vd-preview-brand">{props.title || props.label || 'App Name'}</strong>
          <div className="vd-preview-nav-links">
            {items.map((item, idx) => (
              <span key={`${item}-${idx}`} className={idx === 0 ? 'is-active' : ''}>{item}</span>
            ))}
          </div>
        </div>
      );
    }

    case 'sidebar': {
      const items = (props.text || 'Overview\nScreens\nAnalytics\nSettings')
        .split(/[\n,|]+/)
        .map((item) => item.trim())
        .filter(Boolean);
      return (
        <div className={`vd-preview-sidebar variant-${variant}`} style={customStyle}>
          <strong className="vd-preview-sidebar-title">{props.title || props.label || 'Workspace'}</strong>
          <div className="vd-preview-sidebar-items">
            {items.map((item, idx) => (
              <span key={`${item}-${idx}`} className={idx === 0 ? 'is-active' : ''}>{item}</span>
            ))}
          </div>
        </div>
      );
    }

    case 'header':
      return (
        <div className={`vd-preview-header variant-${variant}`} style={customStyle}>
          {props.label && <span className="vd-preview-eyebrow">{props.label}</span>}
          <h3>{props.title || 'Headline section'}</h3>
          {props.text && <p>{props.text}</p>}
        </div>
      );

    case 'tabs': {
      const tabs = (props.label || 'Overview, Details, Activity')
        .split(/[,|\n]+/)
        .map((item) => item.trim())
        .filter(Boolean);
      return (
        <div className="vd-preview-tabs" style={customStyle}>
          {tabs.map((tab, idx) => (
            <span key={`${tab}-${idx}`} className={idx === 0 ? 'is-active' : ''}>{tab}</span>
          ))}
        </div>
      );
    }

    case 'breadcrumbs': {
      const crumbs = (props.label || 'Home / Projects / Details')
        .split(/[/>|]+/)
        .map((item) => item.trim())
        .filter(Boolean);
      return (
        <div className="vd-preview-breadcrumbs" style={customStyle}>
          {crumbs.map((crumb, idx) => (
            <span key={`${crumb}-${idx}`}>
              {idx > 0 && <ChevronRight size={11} aria-hidden="true" />}
              <span className={idx === crumbs.length - 1 ? 'is-current' : ''}>{crumb}</span>
            </span>
          ))}
        </div>
      );
    }

    case 'text':
      return (
        <div className="vd-preview-text" style={customStyle}>
          {props.label && <span className="vd-preview-eyebrow">{props.label}</span>}
          {props.title && <h4>{props.title}</h4>}
          <p>{props.text || 'Descriptive body copy goes here.'}</p>
        </div>
      );

    case 'card':
      return (
        <div className={`vd-preview-card variant-${variant}`} style={customStyle}>
          {props.label && <span className="vd-preview-eyebrow">{props.label}</span>}
          <h4>{props.title || 'Card title'}</h4>
          <p>{props.text || component.purpose}</p>
        </div>
      );

    case 'image':
      return (
        <div className="vd-preview-image" style={customStyle} role="img" aria-label={props.label || props.title || 'Image placeholder'}>
          <ImageIcon size={24} aria-hidden="true" />
          <strong>{props.title || 'Image placeholder'}</strong>
          <span>{props.placeholder || props.label || 'Media asset frame (no external URL loaded)'}</span>
        </div>
      );

    case 'table':
      return (
        <div className="vd-preview-table-wrap" style={customStyle}>
          <div className="vd-preview-table-top">
            <strong>{props.title || 'Records table'}</strong>
            <div className="vd-preview-table-badges">
              {props.searchable && <span>Search</span>}
              {props.filterable && <span>Filter</span>}
              {props.sortable && <span>Sort</span>}
              {props.page_size && <span>{props.page_size}/page</span>}
            </div>
          </div>
          <div className="vd-preview-table">
            <div className="vd-preview-table-head">
              <span>Name</span><span>Status</span><span>Owner</span><span>Updated</span>
            </div>
            <div className="vd-preview-table-row">
              <span>Primary item</span><span className="vd-dot-badge is-ok">Active</span><span>Team</span><span>Today</span>
            </div>
            <div className="vd-preview-table-row">
              <span>Secondary item</span><span className="vd-dot-badge">Draft</span><span>Editor</span><span>Yesterday</span>
            </div>
          </div>
        </div>
      );

    case 'chart': {
      const chartType = props.chart_type ?? 'bar';
      const bars = chartType === 'area' ? [38, 56, 49, 76, 68, 88] : [45, 72, 58, 92, 64, 80];
      return (
        <div className="vd-preview-chart" style={customStyle}>
          <div className="vd-preview-chart-head">
            <BarChart3 size={14} aria-hidden="true" />
            <strong>{props.title || 'Chart'}</strong>
            <span className="vd-chip">{chartType}</span>
          </div>
          {chartType === 'pie' ? (
            <div className="vd-preview-pie" aria-hidden="true" />
          ) : (
            <div className="vd-preview-bars" aria-hidden="true">
              {bars.map((height, idx) => (
                <span key={idx} style={{ height: `${height}%` }} />
              ))}
            </div>
          )}
        </div>
      );
    }

    case 'empty_state':
      return (
        <div className="vd-preview-empty-state" style={customStyle}>
          <Inbox size={20} aria-hidden="true" />
          <strong>{props.title || 'No items yet'}</strong>
          <p>{props.text || 'Create your first record to populate this view.'}</p>
        </div>
      );

    case 'button':
      return (
        <div
          className={`vd-preview-button variant-${variant} ${props.disabled ? 'is-disabled' : ''}`}
          style={customStyle}
        >
          {props.label || props.text || 'Button'}
        </div>
      );

    case 'input':
      return (
        <div className="vd-preview-input-group" style={customStyle}>
          <label>
            {props.label || 'Input field'}
            {props.required && <span className="vd-req">*</span>}
          </label>
          <div className={`vd-preview-input ${props.disabled ? 'is-disabled' : ''} ${props.read_only ? 'is-readonly' : ''}`}>
            <span>{props.placeholder || props.text || 'Enter value...'}</span>
          </div>
        </div>
      );

    case 'form':
      return (
        <div className="vd-preview-form" style={customStyle}>
          <strong>{props.title || 'Form'}</strong>
          <div className="vd-preview-form-line" />
          <div className="vd-preview-form-line short" />
          <span className="vd-preview-form-submit">Submit</span>
        </div>
      );

    case 'search':
      return (
        <div className="vd-preview-search" style={customStyle}>
          <Search size={13} aria-hidden="true" />
          <span>{props.placeholder || props.label || 'Search...'}</span>
        </div>
      );

    case 'filters': {
      const chips = (props.label || 'All, Active, Draft')
        .split(/[,|\n]+/)
        .map((item) => item.trim())
        .filter(Boolean);
      return (
        <div className="vd-preview-filters" style={customStyle}>
          <SlidersHorizontal size={12} aria-hidden="true" />
          {chips.map((chip, idx) => (
            <span key={`${chip}-${idx}`} className={idx === 0 ? 'is-active' : ''}>{chip}</span>
          ))}
        </div>
      );
    }

    case 'pagination':
      return (
        <div className="vd-preview-pagination" style={customStyle}>
          <span><ChevronLeft size={12} aria-hidden="true" /> Prev</span>
          <strong className="is-active">1</strong>
          <span>2</span>
          <span>3</span>
          <span>Next <ChevronRight size={12} aria-hidden="true" /></span>
          {props.page_size && <small>{props.page_size} / page</small>}
        </div>
      );

    case 'alert':
      return (
        <div className={`vd-preview-alert variant-${variant}`} style={customStyle}>
          <AlertTriangle size={14} aria-hidden="true" />
          <div>
            <strong>{props.title || 'Alert'}</strong>
            {props.text && <p>{props.text}</p>}
          </div>
        </div>
      );

    case 'notification':
      return (
        <div className={`vd-preview-alert variant-${variant}`} style={customStyle}>
          <Bell size={14} aria-hidden="true" />
          <div>
            <strong>{props.title || 'Notification'}</strong>
            {props.text && <p>{props.text}</p>}
          </div>
        </div>
      );

    case 'dialog':
    case 'modal':
      return (
        <div className={`vd-preview-modal variant-${variant}`} style={customStyle}>
          <div className="vd-preview-modal-head">
            <Info size={13} aria-hidden="true" />
            <strong>{props.title || (component.component_key === 'dialog' ? 'Confirm action' : 'Modal panel')}</strong>
          </div>
          <p>{props.text || 'Focused content overlay preview.'}</p>
          <div className="vd-preview-modal-actions">
            <span>Cancel</span>
            <strong className="is-primary">Confirm</strong>
          </div>
        </div>
      );

    case 'loading_indicator':
      return (
        <div className="vd-preview-loading" style={customStyle}>
          <LoaderCircle size={15} className="uiux-spin" aria-hidden="true" />
          <span>{props.text || 'Loading...'}</span>
        </div>
      );

    default:
      return (
        <div className="vd-preview-generic" style={customStyle}>
          <strong>{component.component_key}</strong>
          <span>{props.title || props.label || props.text || component.purpose}</span>
        </div>
      );
  }
}
