import { useEffect, useMemo, useState } from 'react';
import { Clock3, Eye, Layers3 } from 'lucide-react';
import { api, ApiError, type DesignSystem, type DesignSystemVersion, type ScreenDesign, type ScreenDesignVersion } from '../../services/api';

type VersionItem = ScreenDesignVersion | DesignSystemVersion;
type ArtifactType = 'screen' | 'design-system';

export default function VersionHistory({ screens, designSystem }: { screens: ScreenDesign[]; designSystem: DesignSystem | null }) {
  const [artifactType, setArtifactType] = useState<ArtifactType>(screens.length ? 'screen' : 'design-system');
  const [screenId, setScreenId] = useState(screens[0]?.id ?? '');
  const [versions, setVersions] = useState<VersionItem[]>([]);
  const [selectedVersionId, setSelectedVersionId] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [reloadKey, setReloadKey] = useState(0);
  const screen = useMemo(() => screens.find((item) => item.id === screenId) ?? screens[0] ?? null, [screens, screenId]);
  const canLoad = artifactType === 'screen' ? Boolean(screen) : Boolean(designSystem);
  const artifactId = artifactType === 'screen' ? screen?.id : designSystem?.id;
  const currentVersion = artifactType === 'screen' ? screen?.version : designSystem?.version;

  useEffect(() => {
    if (!screens.length && designSystem) setArtifactType('design-system');
    else if (screens.length && artifactType === 'design-system' && !designSystem) setArtifactType('screen');
    if (!screens.some((item) => item.id === screenId) && screens[0]) setScreenId(screens[0].id);
  }, [screens, designSystem, artifactType, screenId]);

  useEffect(() => {
    if (!canLoad || !artifactId) {
      setVersions([]);
      setError('');
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    setError('');
    const loadVersions = artifactType === 'screen'
      ? api.screenDesignVersions(artifactId, controller.signal)
      : api.designSystemVersions(artifactId, controller.signal);
    loadVersions.then((result) => {
      if (controller.signal.aborted) return;
      setVersions([...result].sort((a, b) => b.version - a.version));
      setSelectedVersionId('');
    }).catch((caught: unknown) => {
      if (controller.signal.aborted) return;
      setError(caught instanceof ApiError ? caught.message : 'Unable to load version history.');
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false);
    });
    return () => controller.abort();
  }, [artifactId, artifactType, canLoad, reloadKey]);

  const selectedVersion = versions.find((version) => version.id === selectedVersionId) ?? versions[0] ?? null;
  return <section className="uiux-page-panel">
    <div className="uiux-panel-heading"><div><span className="uiux-eyebrow">IMMUTABLE SNAPSHOTS</span><h2>Version history</h2><p>Inspect saved snapshots. Restoring versions is not supported.</p></div><Clock3 size={19} /></div>
    <div className="uiux-version-controls">
      <label className="uiux-filter"><span>Artifact</span><select value={artifactType} onChange={(event) => setArtifactType(event.target.value as ArtifactType)}>
        {screens.length > 0 && <option value="screen">Screen design</option>}
        {designSystem && <option value="design-system">Design system</option>}
      </select></label>
      {artifactType === 'screen' && <label className="uiux-filter"><span>Screen</span><select value={screen?.id ?? ''} onChange={(event) => setScreenId(event.target.value)}>{screens.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
      <span className="uiux-current-version">{currentVersion ? `Current version · v${currentVersion}` : ''}</span>
    </div>
    {!canLoad ? <div className="uiux-empty"><Layers3 size={23} /><strong>No versioned artifact available</strong><span>Screen or design-system versions will appear here when available.</span></div>
      : loading ? <div className="uiux-loading"><span className="uiux-spinner" /> Loading version history...</div>
        : error ? <div className="uiux-error-block" role="alert"><p>{error}</p><button className="uiux-button uiux-button-secondary" onClick={() => setReloadKey((value) => value + 1)}>Retry</button></div>
          : versions.length === 0 ? <div className="uiux-empty"><Clock3 size={22} /><strong>No snapshots yet</strong><span>No version history is available for this artifact.</span></div>
            : <div className="uiux-version-layout">
              <div className="uiux-version-list" role="list" aria-label="Available versions">{versions.map((version) => <button
                type="button" role="listitem" key={version.id}
                className={`uiux-version-item ${selectedVersion?.id === version.id ? 'is-selected' : ''}`}
                onClick={() => setSelectedVersionId(version.id)}
              >
                <span className="uiux-version-number">v{version.version}</span><span><strong>{version.version === currentVersion ? 'Current version' : 'Saved snapshot'}</strong><small>{new Date(version.created_at).toLocaleString()}</small></span><Eye size={14} />
              </button>)}</div>
              <div className="uiux-version-snapshot"><div><strong>Snapshot v{selectedVersion?.version}</strong><small>{selectedVersion ? new Date(selectedVersion.created_at).toLocaleString() : ''}</small></div>
                <pre>{selectedVersion ? JSON.stringify(selectedVersion.snapshot, null, 2) : ''}</pre>
              </div>
            </div>}
  </section>;
}
