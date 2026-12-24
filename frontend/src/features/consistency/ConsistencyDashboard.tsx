import { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, CheckCircle2, Clock3, ExternalLink, LoaderCircle, RefreshCw, ShieldAlert } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { api, ApiError, type ConsistencyFinding, type ConsistencyStatus, type ConsistencyValidationReport, type ConsistencyValidationRun, type Diagram, type Requirement } from '../../services/api';

type Props = {
  projectId: string;
  architectureId?: string;
  canValidate: boolean;
  diagrams: Diagram[];
  requirements: Requirement[];
};

const categoryLabels: Record<string, string> = {
  requirements_to_architecture: 'Requirements → architecture',
  architecture_to_uml: 'Architecture → UML',
  requirements_to_uml: 'Requirements → UML',
  component_dependencies: 'Components & dependencies',
  interfaces_data_flows: 'Interfaces & data flows',
  security_non_functional: 'Security & non-functional',
};

export default function ConsistencyDashboard({ projectId, architectureId, canValidate, diagrams, requirements }: Props) {
  const navigate = useNavigate();
  const [history, setHistory] = useState<ConsistencyValidationRun[]>([]);
  const [report, setReport] = useState<ConsistencyValidationReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');
  const [historyError, setHistoryError] = useState('');
  const [openingId, setOpeningId] = useState('');

  async function loadHistory(loadLatest = true) {
    setHistoryError('');
    try {
      const records = await api.consistencyReports(projectId);
      setHistory(records);
      if (loadLatest && records[0]) {
        setOpeningId(records[0].id);
        try { setReport(await api.consistencyReport(records[0].id)); }
        catch (caught) { setHistoryError(errorMessage(caught)); }
        finally { setOpeningId(''); }
      } else if (loadLatest && !records.length) setReport(null);
    } catch (caught) {
      setHistoryError(errorMessage(caught));
    }
  }

  useEffect(() => {
    let active = true;
    setLoading(true);
    setHistory([]);
    setReport(null);
    setHistoryError('');
    api.consistencyReports(projectId)
      .then(async (records) => {
        if (!active) return;
        setHistory(records);
        if (records[0]) {
          setOpeningId(records[0].id);
          try {
            const latest = await api.consistencyReport(records[0].id);
            if (active) setReport(latest);
          } catch (caught) {
            if (active) setHistoryError(errorMessage(caught));
          } finally {
            if (active) setOpeningId('');
          }
        }
      })
      .catch((caught) => { if (active) setHistoryError(errorMessage(caught)); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [projectId]);

  async function runValidation() {
    if (running || !canValidate) return;
    setRunning(true);
    setError('');
    try {
      const result = await api.validateConsistency(projectId, architectureId);
      setReport(result);
      await loadHistory(false);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally { setRunning(false); }
  }

  async function openReport(record: ConsistencyValidationRun) {
    setOpeningId(record.id);
    setError('');
    try { setReport(await api.consistencyReport(record.id)); }
    catch (caught) { setError(errorMessage(caught)); }
    finally { setOpeningId(''); }
  }

  const diagramIds = useMemo(() => new Set(diagrams.map((item) => item.id)), [diagrams]);
  const requirementIds = useMemo(() => new Set(requirements.map((item) => item.id)), [requirements]);

  function openArtifact(id: string) {
    if (requirementIds.has(id)) navigate(`/projects/${projectId}/requirements`);
    else if (diagramIds.has(id)) navigate(`/projects/${projectId}/diagrams/${id}`);
    else if (id === architectureId || report?.artifact_versions.some((item) => item.artifact_type === 'architecture' && item.artifact_id === id)) {
      navigate(`/projects/${projectId}/architecture/${id}`);
    } else if (architectureId) navigate(`/projects/${projectId}/architecture/${architectureId}`);
  }

  return <section className="consistency-dashboard panel" aria-labelledby="consistency-heading">
    <div className="consistency-heading">
      <div>
        <div className="eyebrow"><ShieldAlert size={14} /> Engineering consistency</div>
        <h2 id="consistency-heading">Cross-artifact validation</h2>
        <p>Deterministic checks for traceability and structural consistency. Passing checks do not prove design correctness.</p>
      </div>
      <div className="consistency-actions">
        <button className="secondary-button" onClick={() => void loadHistory(true)} disabled={loading || running} aria-label="Refresh validation history"><RefreshCw size={14} /> Refresh</button>
        <button className="primary-button compact" onClick={() => void runValidation()} disabled={!canValidate || running}>
          {running ? <LoaderCircle className="spin" size={14} /> : <CheckCircle2 size={14} />}{running ? 'Validating...' : 'Run validation'}
        </button>
      </div>
    </div>
    {!canValidate && <p className="consistency-notice"><ShieldAlert size={14} /> Viewer access is read-only. Only owners, admins, and editors can initiate validation.</p>}
    {error && <p className="form-error consistency-error"><AlertTriangle size={14} /> {error}</p>}
    {historyError && <p className="form-error consistency-error"><AlertTriangle size={14} /> Validation history: {historyError}</p>}
    {loading ? <div className="consistency-empty"><LoaderCircle className="spin" size={18} /><span>Loading validation history...</span></div> : !report ? <div className="consistency-empty">
      <Clock3 size={19} /><strong>No validation reports yet</strong><span>Run a check to create a report from the current saved requirements, architecture, and diagrams.</span>
    </div> : <ReportView report={report} onOpenArtifact={openArtifact} />}
    {history.length > 0 && <div className="consistency-history">
      <div className="consistency-history-heading"><strong>Validation history</strong><span>{history.length} run{history.length === 1 ? '' : 's'}</span></div>
      <div className="consistency-history-list">{history.map((item) => <button key={item.id} className={report?.id === item.id ? 'selected' : ''} onClick={() => void openReport(item)} disabled={Boolean(openingId)}>
        <span className={`consistency-status-dot status-${item.status}`} />
        <span className="consistency-history-copy"><strong>{new Date(item.validated_at).toLocaleString()}</strong><small>{item.finding_count} finding{item.finding_count === 1 ? '' : 's'}{item.is_stale ? ' · stale' : ''}</small></span>
        {openingId === item.id ? <LoaderCircle className="spin" size={14} /> : <ExternalLink size={14} />}
      </button>)}</div>
    </div>}
  </section>;
}

function ReportView({ report, onOpenArtifact }: { report: ConsistencyValidationReport; onOpenArtifact: (id: string) => void }) {
  const categories = report.categories.filter((category) => category.findings.length > 0);
  return <div className="consistency-report">
    <div className={`consistency-summary status-${report.status}`}>
      {report.status === 'failed' ? <AlertTriangle size={17} /> : <CheckCircle2 size={17} />}
      <div><strong>{statusLabel(report.status)}{report.is_stale ? ' · Stale report' : ''}</strong><span>{report.summary}</span></div>
    </div>
    <div className="consistency-coverage">
      <div><span>Approved requirements</span><strong>{report.coverage.total_approved_requirements}</strong></div>
      <div><span>Fully represented</span><strong>{report.coverage.fully_covered_requirements}</strong></div>
      <div><span>Partial / uncovered</span><strong>{report.coverage.partially_covered_requirements} / {report.coverage.uncovered_requirements}</strong></div>
      <div><span>Representation coverage</span><strong>{report.coverage.coverage_percentage === null ? 'Not calculated' : `${report.coverage.coverage_percentage}%`}</strong></div>
    </div>
    <p className="consistency-coverage-note">Coverage measures traceable architectural representation only; it is not evidence that a requirement is satisfied.</p>
    {categories.length ? <div className="consistency-findings">{categories.map((category) => <section key={category.category}>
      <h3>{categoryLabels[category.category] || category.category.replace(/_/g, ' ')}</h3>
      {category.findings.map((finding, index) => <Finding key={`${finding.rule_id}-${index}`} finding={finding} onOpenArtifact={onOpenArtifact} />)}
    </section>)}</div> : <div className="consistency-empty"><CheckCircle2 size={18} /><span>No findings were returned by the configured checks. This is not a formal correctness result.</span></div>}
  </div>;
}

function Finding({ finding, onOpenArtifact }: { finding: ConsistencyFinding; onOpenArtifact: (id: string) => void }) {
  return <article className={`consistency-finding severity-${finding.severity}`}>
    <div className="consistency-finding-top"><strong>{finding.rule_name}</strong><span>{finding.severity}</span></div>
    <p>{finding.message}</p>
    {finding.evidence && <small>Evidence: {finding.evidence}</small>}
    {finding.suggested_resolution && <small>Suggested resolution: {finding.suggested_resolution}</small>}
    {finding.source_requirement_ids.length > 0 && <div className="consistency-artifacts"><span>Requirements</span>{finding.source_requirement_ids.map((id) => <button key={id} onClick={() => onOpenArtifact(id)}>{id.slice(0, 8)}</button>)}</div>}
    {finding.affected_artifact_ids.length > 0 && <div className="consistency-artifacts"><span>Affected</span>{finding.affected_artifact_ids.map((id) => <button key={id} onClick={() => onOpenArtifact(id)} title={id}>{id.slice(0, 8)}</button>)}</div>}
  </article>;
}

function statusLabel(status: ConsistencyStatus): string {
  return status.replace(/_/g, ' ').replace(/^\w/, (letter) => letter.toUpperCase());
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  return error instanceof Error ? error.message : 'Consistency data could not be loaded.';
}
