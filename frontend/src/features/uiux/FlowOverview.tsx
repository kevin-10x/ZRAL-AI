import { ArrowRight, GitBranch } from 'lucide-react';
import type { ScreenDesign } from '../../services/api';
import { navigationLinks } from './viewModel';

export default function FlowOverview({ screens }: { screens: ScreenDesign[] }) {
  const links = navigationLinks(screens);
  return <section className="uiux-page-panel">
    <div className="uiux-panel-heading"><div><span className="uiux-eyebrow">STORED NAVIGATION</span><h2>User flow overview</h2><p>Only relationships explicitly stored on screen specifications are shown.</p></div><GitBranch size={19} /></div>
    {!links.length ? <div className="uiux-empty"><GitBranch size={23} /><strong>No screen transitions recorded</strong><span>Generated screens will appear here when their specifications include navigation relationships.</span></div>
      : <div className="uiux-flow-table-wrap"><table className="uiux-flow-table"><thead><tr><th>From</th><th aria-label="Transition" /><th>To</th><th>Trigger and condition</th><th>Allowed roles</th></tr></thead><tbody>
        {links.map((link, index) => <tr key={`${link.sourceId}-${link.targetId}-${link.label}-${index}`}>
          <td><strong>{link.sourceName}</strong></td><td><ArrowRight size={14} /></td><td><strong>{link.targetName}</strong></td>
          <td>{link.label}<small>{link.trigger}{link.condition ? ` · ${link.condition}` : ''}</small></td>
          <td>{link.allowedUserRoles?.length ? link.allowedUserRoles.join(', ') : <span className="uiux-muted">Not restricted in specification</span>}</td>
        </tr>)}
      </tbody></table></div>}
  </section>;
}
