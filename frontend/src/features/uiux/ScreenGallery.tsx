import { Search, Sparkles } from 'lucide-react';
import { useMemo, useState } from 'react';
import type { ScreenDesign } from '../../services/api';
import { filterScreenDesigns, platformLabel, type ScreenPlatformFilter, type ScreenSort, type ScreenStatusFilter } from './viewModel';

type Props = {
  screens: ScreenDesign[];
  selectedId: string;
  onSelect: (screen: ScreenDesign) => void;
};

export default function ScreenGallery({ screens, selectedId, onSelect }: Props) {
  const [query, setQuery] = useState('');
  const [status, setStatus] = useState<ScreenStatusFilter>('all');
  const [platform, setPlatform] = useState<ScreenPlatformFilter>('all');
  const [sort, setSort] = useState<ScreenSort>('recent');
  const filtered = useMemo(
    () => filterScreenDesigns(screens, { query, status, platform, sort }),
    [screens, query, status, platform, sort],
  );

  return <section className="uiux-gallery-panel" aria-label="Screen gallery">
    <div className="uiux-gallery-toolbar">
      <label className="uiux-search">
        <Search size={16} aria-hidden="true" />
        <span className="sr-only">Search screens</span>
        <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search screens..." />
      </label>
      <label className="uiux-filter"><span>Status</span><select value={status} onChange={(event) => setStatus(event.target.value as ScreenStatusFilter)}>
        <option value="all">All statuses</option>
        <option value="draft">Draft</option>
        <option value="under_review">Under review</option>
        <option value="approved">Approved</option>
        <option value="rejected">Rejected</option>
      </select></label>
      <label className="uiux-filter"><span>Platform</span><select value={platform} onChange={(event) => setPlatform(event.target.value as ScreenPlatformFilter)}>
        <option value="all">All platforms</option>
        <option value="web">Web</option>
        <option value="responsive_web">Responsive web</option>
        <option value="ios">iOS</option>
        <option value="android">Android</option>
        <option value="desktop">Desktop</option>
        <option value="tablet">Tablet</option>
      </select></label>
      <label className="uiux-filter"><span>Sort by</span><select value={sort} onChange={(event) => setSort(event.target.value as ScreenSort)}>
        <option value="recent">Recently updated</option>
        <option value="name">Name</option>
        <option value="version">Version</option>
      </select></label>
    </div>
    <p className="uiux-result-count">{filtered.length} of {screens.length} screens</p>
    {filtered.length === 0 ? <div className="uiux-empty uiux-gallery-empty">
      <Sparkles size={22} />
      <strong>{screens.length === 0 ? 'No screens yet' : 'No matching screens'}</strong>
      <span>{screens.length === 0 ? 'Generate screen drafts from approved requirements to get started.' : 'Try adjusting your search or filters.'}</span>
    </div> : <div className="uiux-screen-list">
      {filtered.map((screen) => <button
        key={screen.id}
        type="button"
        className={`uiux-screen-card ${selectedId === screen.id ? 'is-selected' : ''}`}
        aria-pressed={selectedId === screen.id}
        onClick={() => onSelect(screen)}
      >
        <div className="uiux-screen-card-top">
          <span className="uiux-screen-glyph" aria-hidden="true"><span /><span /><span /></span>
          <span className={`uiux-status uiux-status-${screen.status}`}>{screen.status.replace('_', ' ')}</span>
        </div>
        <strong>{screen.name}</strong>
        <span className="uiux-screen-description">{screen.description || 'No description provided.'}</span>
        <div className="uiux-screen-card-meta">
          <span>{screen.screen_type}</span>
          <span>{platformLabel(screen.platform)}</span>
        </div>
        <div className="uiux-screen-card-footer"><span>v{screen.version}</span><time dateTime={screen.updated_at}>{new Date(screen.updated_at).toLocaleDateString()}</time></div>
      </button>)}
    </div>}
  </section>;
}
