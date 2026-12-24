import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import bcrypt from 'bcryptjs';
import express from 'express';
import type { NextFunction, Request, Response } from 'express';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PORT = Number(process.env.PORT) || 3000;
const HOST = '0.0.0.0';
const API_PREFIX = process.env.API_V1_PREFIX || '/api/v1';
const TOKEN_TTL_SECONDS = Math.max(60, Number(process.env.ACCESS_TOKEN_EXPIRE_MINUTES || 30) * 60);
const SIGNING_SECRET = process.env.SECRET_KEY || crypto.randomBytes(32).toString('hex');

type WorkspaceRole = 'owner' | 'admin' | 'editor' | 'viewer';
type WorkspaceType = 'personal' | 'team';
type ProjectStatus = 'draft' | 'active' | 'completed' | 'archived';
type DesignStatus = 'draft' | 'under_review' | 'approved' | 'rejected';
type RequirementStatus =
  | 'draft'
  | 'ai_generated'
  | 'validated'
  | 'human_review'
  | 'needs_clarification'
  | 'needs_revision'
  | 'approved'
  | 'rejected';

type UserRecord = {
  id: string;
  full_name: string;
  email: string;
  password_hash: string;
  is_active: boolean;
  created_at: string;
};

type WorkspaceRecord = {
  id: string;
  name: string;
  description: string | null;
  workspace_type: WorkspaceType;
  created_at: string;
  updated_at: string;
};

type WorkspaceMemberRecord = {
  id: string;
  workspace_id: string;
  user_id: string;
  role: WorkspaceRole;
  joined_at: string;
};

type ProjectRecord = {
  id: string;
  workspace_id: string;
  created_by: string;
  name: string;
  description: string | null;
  project_type: string;
  status: ProjectStatus;
  created_at: string;
  updated_at: string;
};

type ProjectVersionRecord = {
  id: string;
  project_id: string;
  created_by: string;
  version_number: number;
  snapshot: Record<string, unknown>;
  version_summary: string | null;
  created_at: string;
};

type RequirementRecord = {
  id: string;
  project_id: string;
  agent_run_id: string | null;
  requirement_code: string;
  title: string;
  description: string;
  requirement_type: 'functional' | 'non_functional';
  priority: 'critical' | 'high' | 'medium' | 'low';
  acceptance_criteria: string[] | null;
  rationale: string | null;
  assumptions: string[] | null;
  status: RequirementStatus;
  validation_status: 'valid' | 'warning' | 'invalid' | 'needs_clarification';
  validation_messages: { code: string; message: string; suggestion?: string | null }[] | null;
  approved_by: string | null;
  approved_at: string | null;
  rejection_reason: string | null;
  created_at: string;
  updated_at: string;
};

type AgentRunRecord = {
  id: string;
  project_id: string;
  agent_type: string;
  status: 'pending' | 'running' | 'completed' | 'failed';
  model: string | null;
  input_data: Record<string, unknown>;
  output_data: Record<string, unknown> | null;
  error_message: string | null;
  output_summary: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
};

type ArchitectureRecord = {
  id: string;
  project_id: string;
  name: string;
  description: string | null;
  architecture_type: string;
  version: number;
  status: DesignStatus;
  specification: Record<string, unknown>;
  components: Record<string, unknown>[];
  technology_recommendations: string[];
  assumptions: string[];
  technical_risks: string[];
  validation_results: Record<string, unknown>[];
  agent_run_id: string | null;
  created_by: string;
  reviewed_by: string | null;
  review_comments: string | null;
  approved_at: string | null;
  rejected_at: string | null;
  created_at: string;
  updated_at: string;
};

type DiagramRecord = {
  id: string;
  project_id: string;
  architecture_id: string | null;
  name: string;
  diagram_type: string;
  description: string | null;
  version: number;
  status: DesignStatus;
  specification: Record<string, unknown>;
  mermaid_source: string | null;
  validation_results: Record<string, unknown>[];
  metadata_json: Record<string, unknown> | null;
  agent_run_id: string | null;
  created_by: string;
  reviewed_by: string | null;
  review_comments: string | null;
  approved_at: string | null;
  rejected_at: string | null;
  created_at: string;
  updated_at: string;
};

type DiagramVersionRecord = {
  id: string;
  diagram_id: string;
  version: number;
  snapshot: Record<string, unknown>;
  created_by: string;
  created_at: string;
};

type ConsistencyFinding = {
  rule_id: string;
  rule_name: string;
  category:
    | 'requirements_to_architecture'
    | 'architecture_to_uml'
    | 'requirements_to_uml'
    | 'component_dependencies'
    | 'interfaces_data_flows'
    | 'security_non_functional';
  severity: 'critical' | 'error' | 'warning' | 'info';
  status: 'passed' | 'failed' | 'warning' | 'needs_clarification';
  message: string;
  affected_artifact_ids: string[];
  source_requirement_ids: string[];
  suggested_resolution: string | null;
  evidence: string | null;
};

type ConsistencyReportRecord = {
  id: string;
  project_id: string;
  architecture_id: string | null;
  initiated_by: string;
  status: 'passed' | 'failed' | 'warning' | 'needs_clarification';
  validated_at: string;
  artifact_versions: {
    artifact_type: 'requirement' | 'architecture' | 'diagram';
    artifact_id: string;
    version: number | null;
    status: string;
    updated_at: string;
  }[];
  categories: {
    category: ConsistencyFinding['category'];
    status: 'passed' | 'failed' | 'warning' | 'needs_clarification';
    findings: ConsistencyFinding[];
  }[];
  findings: ConsistencyFinding[];
  coverage: {
    total_approved_requirements: number;
    fully_covered_requirements: number;
    partially_covered_requirements: number;
    uncovered_requirements: number;
    invalid_traceability_links: number;
    coverage_percentage: number | null;
    items: {
      requirement_id: string;
      requirement_code: string;
      status: 'fully_covered' | 'partially_covered' | 'uncovered';
      linked_component_ids: string[];
      explanation: string;
    }[];
  };
  summary: string;
};

type ScreenDesignRecord = {
  id: string;
  project_id: string;
  architecture_id: string | null;
  name: string;
  description: string | null;
  screen_type: string;
  platform: string;
  specification: Record<string, unknown>;
  version: number;
  status: DesignStatus;
  created_by: string;
  agent_run_id: string | null;
  reviewed_by: string | null;
  review_comments: string | null;
  approved_at: string | null;
  rejected_at: string | null;
  created_at: string;
  updated_at: string;
};

type ScreenDesignVersionRecord = {
  id: string;
  screen_design_id: string;
  version: number;
  snapshot: Record<string, unknown>;
  created_by: string;
  created_at: string;
};

type DesignSystemRecord = {
  id: string;
  project_id: string;
  name: string;
  description: string | null;
  specification: {
    tokens: Record<string, unknown>[];
    component_conventions: Record<string, unknown>[];
    accessibility: Record<string, unknown>;
  };
  version: number;
  status: DesignStatus;
  created_by: string;
  agent_run_id: string | null;
  reviewed_by: string | null;
  review_comments: string | null;
  approved_at: string | null;
  rejected_at: string | null;
  created_at: string;
  updated_at: string;
};

type DesignSystemVersionRecord = {
  id: string;
  design_system_id: string;
  version: number;
  snapshot: Record<string, unknown>;
  created_by: string;
  created_at: string;
};

type UserFlowRecord = {
  id: string;
  project_id: string;
  name: string;
  description: string | null;
  specification: {
    persona?: string | null;
    goal?: string | null;
    entry_notes?: string | null;
    nodes: {
      id: string;
      type: string;
      label: string;
      description?: string | null;
      screen_id?: string | null;
      position: { x: number; y: number };
      allowed_roles: string[];
      entry_condition?: string | null;
      outcome?: string | null;
      external_system?: string | null;
    }[];
    edges: {
      id: string;
      source_node_id: string;
      target_node_id: string;
      label: string;
      trigger?: string | null;
      condition?: string | null;
      is_default: boolean;
      allowed_roles: string[];
    }[];
    source_requirement_ids: string[];
    assumptions: string[];
  };
  version: number;
  status: DesignStatus;
  created_by: string;
  reviewed_by: string | null;
  review_comments: string | null;
  approved_at: string | null;
  rejected_at: string | null;
  created_at: string;
  updated_at: string;
};

type UserFlowVersionRecord = {
  id: string;
  user_flow_id: string;
  version: number;
  snapshot: Record<string, unknown>;
  created_by: string;
  created_at: string;
};

// In-memory store (data resets when the server restarts)
const store = {
  users: new Map<string, UserRecord>(),
  usersByEmail: new Map<string, string>(),
  workspaces: new Map<string, WorkspaceRecord>(),
  members: new Map<string, WorkspaceMemberRecord>(),
  projects: new Map<string, ProjectRecord>(),
  projectVersions: new Map<string, ProjectVersionRecord[]>(),
  requirements: new Map<string, RequirementRecord>(),
  agentRuns: new Map<string, AgentRunRecord>(),
  architectures: new Map<string, ArchitectureRecord>(),
  diagrams: new Map<string, DiagramRecord>(),
  diagramVersions: new Map<string, DiagramVersionRecord[]>(),
  consistencyReports: new Map<string, ConsistencyReportRecord>(),
  screens: new Map<string, ScreenDesignRecord>(),
  screenVersions: new Map<string, ScreenDesignVersionRecord[]>(),
  designSystems: new Map<string, DesignSystemRecord>(),
  designSystemByProject: new Map<string, string>(),
  designSystemVersions: new Map<string, DesignSystemVersionRecord[]>(),
  flows: new Map<string, UserFlowRecord>(),
  flowVersions: new Map<string, UserFlowVersionRecord[]>(),
};

const EDIT_ROLES = new Set<WorkspaceRole>(['owner', 'admin', 'editor']);
const ADMIN_ROLES = new Set<WorkspaceRole>(['owner', 'admin']);
const VALID_PROJECT_TRANSITIONS: Record<ProjectStatus, Set<ProjectStatus>> = {
  draft: new Set(['draft', 'active']),
  active: new Set(['active', 'completed', 'archived']),
  completed: new Set(['completed', 'archived']),
  archived: new Set(['archived', 'active']),
};

const nowIso = () => new Date().toISOString();
const uuid = () => crypto.randomUUID();
const clone = <T>(value: T): T => structuredClone(value);
const isObj = (v: unknown): v is Record<string, unknown> =>
  Boolean(v) && typeof v === 'object' && !Array.isArray(v);
const str = (v: unknown): string => (typeof v === 'string' ? v : '');
const strArr = (v: unknown): string[] =>
  Array.isArray(v) ? v.filter((item): item is string => typeof item === 'string') : [];
const recArr = (v: unknown): Record<string, unknown>[] =>
  Array.isArray(v) ? v.filter(isObj) : [];
const param = (req: Request, name: string): string => {
  const value = req.params[name];
  return Array.isArray(value) ? value[0] || '' : value || '';
};

function sanitizeUser(user: UserRecord) {
  return {
    id: user.id,
    full_name: user.full_name,
    email: user.email,
    is_active: user.is_active,
    created_at: user.created_at,
  };
}

function base64UrlEncode(input: string | Buffer): string {
  return Buffer.from(input).toString('base64url');
}

function createAccessToken(userId: string): { access_token: string; token_type: string; expires_in: number } {
  const header = base64UrlEncode(JSON.stringify({ alg: 'HS256', typ: 'JWT' }));
  const now = Math.floor(Date.now() / 1000);
  const payload = base64UrlEncode(JSON.stringify({ sub: userId, iat: now, exp: now + TOKEN_TTL_SECONDS }));
  const signature = crypto
    .createHmac('sha256', SIGNING_SECRET)
    .update(`${header}.${payload}`)
    .digest('base64url');
  return {
    access_token: `${header}.${payload}.${signature}`,
    token_type: 'bearer',
    expires_in: TOKEN_TTL_SECONDS,
  };
}

function verifyAccessToken(token: string): string | null {
  const parts = token.split('.');
  if (parts.length !== 3) return null;
  const [header, payload, signature] = parts;
  const expected = crypto
    .createHmac('sha256', SIGNING_SECRET)
    .update(`${header}.${payload}`)
    .digest('base64url');
  const sigBuf = Buffer.from(signature);
  const expBuf = Buffer.from(expected);
  if (sigBuf.length !== expBuf.length || !crypto.timingSafeEqual(sigBuf, expBuf)) return null;
  try {
    const decoded = JSON.parse(Buffer.from(payload, 'base64url').toString('utf8')) as {
      sub?: string;
      exp?: number;
    };
    if (!decoded.sub || typeof decoded.exp !== 'number' || decoded.exp < Math.floor(Date.now() / 1000)) {
      return null;
    }
    return decoded.sub;
  } catch {
    return null;
  }
}

type AuthedRequest = Request & { currentUser?: UserRecord };

function requireAuth(req: AuthedRequest, res: Response, next: NextFunction) {
  const authHeader = req.headers.authorization;
  if (!authHeader || !authHeader.startsWith('Bearer ')) {
    res.status(401).json({ detail: 'Not authenticated' });
    return;
  }
  const userId = verifyAccessToken(authHeader.slice(7).trim());
  if (!userId) {
    res.status(401).json({ detail: 'Invalid or expired token' });
    return;
  }
  const user = store.users.get(userId);
  if (!user || !user.is_active) {
    res.status(401).json({ detail: 'User not found or inactive' });
    return;
  }
  req.currentUser = user;
  next();
}

function getMembership(workspaceId: string, userId: string): WorkspaceMemberRecord | null {
  for (const member of store.members.values()) {
    if (member.workspace_id === workspaceId && member.user_id === userId) return member;
  }
  return null;
}

function getProjectAccess(
  projectId: string,
  userId: string,
): { project: ProjectRecord; member: WorkspaceMemberRecord } | null {
  const project = store.projects.get(projectId);
  if (!project) return null;
  const member = getMembership(project.workspace_id, userId);
  if (!member) return null;
  return { project, member };
}

function buildProjectSnapshot(project: ProjectRecord): Record<string, unknown> {
  const requirements = [...store.requirements.values()].filter((r) => r.project_id === project.id);
  const architectures = [...store.architectures.values()].filter((a) => a.project_id === project.id);
  const diagrams = [...store.diagrams.values()].filter((d) => d.project_id === project.id);
  const screens = [...store.screens.values()].filter((s) => s.project_id === project.id);
  const dsId = store.designSystemByProject.get(project.id);
  const designSystem = dsId ? store.designSystems.get(dsId) ?? null : null;
  return {
    project: clone(project),
    requirements: clone(requirements),
    architectures: clone(architectures),
    diagrams: clone(diagrams),
    screens: clone(screens),
    design_system: designSystem ? clone(designSystem) : null,
  };
}

function appendProjectVersion(project: ProjectRecord, userId: string, summary: string | null): ProjectVersionRecord {
  const existing = store.projectVersions.get(project.id) ?? [];
  const version: ProjectVersionRecord = {
    id: uuid(),
    project_id: project.id,
    created_by: userId,
    version_number: existing.length + 1,
    snapshot: buildProjectSnapshot(project),
    version_summary: summary,
    created_at: nowIso(),
  };
  existing.push(version);
  store.projectVersions.set(project.id, existing);
  return version;
}

function appendDiagramVersion(diagram: DiagramRecord, userId: string) {
  const list = store.diagramVersions.get(diagram.id) ?? [];
  list.push({
    id: uuid(),
    diagram_id: diagram.id,
    version: diagram.version,
    snapshot: clone(diagram),
    created_by: userId,
    created_at: nowIso(),
  });
  store.diagramVersions.set(diagram.id, list);
}

function appendScreenVersion(screen: ScreenDesignRecord, userId: string) {
  const list = store.screenVersions.get(screen.id) ?? [];
  list.push({
    id: uuid(),
    screen_design_id: screen.id,
    version: screen.version,
    snapshot: clone(screen),
    created_by: userId,
    created_at: nowIso(),
  });
  store.screenVersions.set(screen.id, list);
}

function appendDesignSystemVersion(ds: DesignSystemRecord, userId: string) {
  const list = store.designSystemVersions.get(ds.id) ?? [];
  list.push({
    id: uuid(),
    design_system_id: ds.id,
    version: ds.version,
    snapshot: clone(ds),
    created_by: userId,
    created_at: nowIso(),
  });
  store.designSystemVersions.set(ds.id, list);
}

function appendFlowVersion(flow: UserFlowRecord, userId: string) {
  const list = store.flowVersions.get(flow.id) ?? [];
  list.push({
    id: uuid(),
    user_flow_id: flow.id,
    version: flow.version,
    snapshot: clone(flow),
    created_by: userId,
    created_at: nowIso(),
  });
  store.flowVersions.set(flow.id, list);
}

function hasProjectArtifacts(projectId: string): boolean {
  for (const r of store.requirements.values()) if (r.project_id === projectId) return true;
  for (const a of store.architectures.values()) if (a.project_id === projectId) return true;
  for (const d of store.diagrams.values()) if (d.project_id === projectId) return true;
  for (const s of store.screens.values()) if (s.project_id === projectId) return true;
  if (store.designSystemByProject.has(projectId)) return true;
  for (const f of store.flows.values()) if (f.project_id === projectId) return true;
  return false;
}

function applyReviewTransition(
  current: { status: DesignStatus; reviewed_by: string | null; review_comments: string | null; approved_at: string | null; rejected_at: string | null },
  nextStatus: DesignStatus,
  comments: string | null,
  reviewerId: string,
): { ok: true } | { ok: false; message: string } {
  if (current.status === 'approved') {
    return { ok: false, message: 'Approved designs cannot be modified or reviewed again' };
  }
  current.status = nextStatus;
  current.review_comments = comments;
  current.reviewed_by = reviewerId;
  const ts = nowIso();
  if (nextStatus === 'approved') {
    current.approved_at = ts;
    current.rejected_at = null;
  } else if (nextStatus === 'rejected') {
    current.rejected_at = ts;
    current.approved_at = null;
  }
  return { ok: true };
}

function validateDiagramSpec(diagram: DiagramRecord, specInput?: Record<string, unknown>) {
  const spec = specInput ?? diagram.specification;
  const errors: string[] = [];
  const warnings: string[] = [];
  const listFields = [
    'actors',
    'nodes',
    'classes',
    'relationships',
    'messages',
    'activities',
    'decision_branches',
    'components',
    'interfaces',
    'deployment_nodes',
    'connections',
  ];
  const allRecords = listFields.flatMap((field) => recArr(spec[field]));
  const ids = allRecords.map((item) => str(item.id)).filter(Boolean);
  const idSet = new Set<string>();
  const duplicates = new Set<string>();
  for (const id of ids) {
    if (idSet.has(id)) duplicates.add(id);
    idSet.add(id);
  }
  if (duplicates.size > 0) {
    errors.push(`Duplicate identifiers: ${[...duplicates].join(', ')}`);
  }
  for (const edgeField of ['relationships', 'messages', 'connections']) {
    for (const edge of recArr(spec[edgeField])) {
      const source = str(edge.source_id);
      const target = str(edge.target_id);
      if (source && !idSet.has(source)) errors.push(`${edgeField} '${str(edge.id)}' references missing source '${source}'`);
      if (target && !idSet.has(target)) errors.push(`${edgeField} '${str(edge.id)}' references missing target '${target}'`);
    }
  }
  if (diagram.diagram_type === 'use_case' && (recArr(spec.actors).length === 0 || recArr(spec.nodes).length === 0)) {
    errors.push('Use case diagrams require at least one actor and one use-case node.');
  }
  if (diagram.diagram_type === 'class' && recArr(spec.classes).length === 0) {
    errors.push('Class diagrams require at least one class.');
  }
  if (diagram.diagram_type === 'sequence' && recArr(spec.messages).length === 0) {
    errors.push('Sequence diagrams require at least one message.');
  }
  if (diagram.diagram_type === 'activity' && recArr(spec.activities).length === 0) {
    errors.push('Activity diagrams require at least one activity.');
  }
  if (diagram.diagram_type === 'component' && recArr(spec.components).length === 0) {
    errors.push('Component diagrams require at least one component.');
  }
  if (diagram.diagram_type === 'deployment' && recArr(spec.deployment_nodes).length === 0) {
    errors.push('Deployment diagrams require at least one deployment node.');
  }
  if (allRecords.length === 0) {
    warnings.push('Diagram contains no modeled elements yet.');
  }
  const status = errors.length > 0 ? 'invalid' : warnings.length > 0 ? 'warning' : 'valid';
  return {
    status,
    errors,
    warnings,
    checks_performed: ['duplicate_identifiers', 'endpoint_references', 'type_structure'],
    traceability_summary: { element_count: allRecords.length },
  };
}

function validateFlowSpec(projectId: string, spec: UserFlowRecord['specification']) {
  const findings: {
    rule_id: string;
    severity: 'error' | 'warning' | 'info';
    message: string;
    node_id: string | null;
    edge_id: string | null;
  }[] = [];
  const errors: string[] = [];
  const warnings: string[] = [];
  const push = (
    rule_id: string,
    severity: 'error' | 'warning' | 'info',
    message: string,
    node_id?: string | null,
    edge_id?: string | null,
  ) => {
    findings.push({ rule_id, severity, message, node_id: node_id ?? null, edge_id: edge_id ?? null });
    if (severity === 'error') errors.push(message);
    if (severity === 'warning') warnings.push(message);
  };

  const nodes = spec.nodes ?? [];
  const edges = spec.edges ?? [];
  const validScreens = new Set(
    [...store.screens.values()].filter((s) => s.project_id === projectId).map((s) => s.id),
  );
  const outgoing = new Map<string, typeof edges>();
  for (const node of nodes) outgoing.set(node.id, []);
  for (const edge of edges) outgoing.get(edge.source_node_id)?.push(edge);

  const starts = nodes.filter((n) => n.type === 'start');
  const ends = nodes.filter((n) => n.type === 'end');

  if (nodes.length === 0) push('empty_flow', 'error', 'Flow must contain at least one node.');
  else if (starts.length === 0) push('start_node_missing', 'error', 'Flow requires a start node.');
  else if (starts.length > 1) push('multiple_start_nodes', 'warning', `Flow has ${starts.length} start nodes.`);
  if (nodes.length > 0 && ends.length === 0) push('end_node_missing', 'warning', 'Flow has no end node.');

  for (const node of nodes) {
    if (node.type === 'screen') {
      if (!node.screen_id) {
        push('screen_node_unlinked', 'warning', `Screen node "${node.label}" is not linked to a screen.`, node.id);
      } else if (!validScreens.has(node.screen_id)) {
        push('screen_node_reference_invalid', 'error', `Screen node "${node.label}" references a missing screen.`, node.id);
      }
    }
  }

  const unreachable: string[] = [];
  if (starts.length > 0) {
    const visited = new Set(starts.map((s) => s.id));
    const queue = [...visited];
    while (queue.length > 0) {
      const current = queue.shift()!;
      for (const edge of outgoing.get(current) ?? []) {
        if (!visited.has(edge.target_node_id)) {
          visited.add(edge.target_node_id);
          queue.push(edge.target_node_id);
        }
      }
    }
    for (const node of nodes) {
      if (!visited.has(node.id)) {
        unreachable.push(node.id);
        push('unreachable_node', 'warning', `Node "${node.label}" cannot be reached from start.`, node.id);
      }
    }
  }

  const deadEnds: string[] = [];
  for (const node of nodes) {
    const outs = outgoing.get(node.id) ?? [];
    if (node.type !== 'end' && outs.length === 0) {
      deadEnds.push(node.id);
      push('dead_end_node', 'warning', `Node "${node.label}" has no outgoing transitions.`, node.id);
    }
    if (node.type === 'decision' && outs.length < 2) {
      push('decision_branching_incomplete', 'warning', `Decision "${node.label}" should have at least two outgoing branches.`, node.id);
    }
  }

  const state = new Map<string, number>();
  for (const node of nodes) state.set(node.id, 0);
  const dfs = (id: string): boolean => {
    state.set(id, 1);
    for (const edge of outgoing.get(id) ?? []) {
      const next = state.get(edge.target_node_id) ?? 0;
      if (next === 1) return true;
      if (next === 0 && dfs(edge.target_node_id)) return true;
    }
    state.set(id, 2);
    return false;
  };
  const cycleDetected = nodes.some((n) => (state.get(n.id) ?? 0) === 0 && dfs(n.id));
  if (cycleDetected) push('flow_cycle_detected', 'warning', 'Flow contains a loop/cycle; confirm an exit path exists.');

  return {
    status: errors.length > 0 ? 'invalid' : warnings.length > 0 ? 'warning' : 'valid',
    errors,
    warnings,
    checks_performed: [
      'start_node_presence',
      'end_node_presence',
      'screen_node_references',
      'node_reachability',
      'dead_end_detection',
      'decision_branching',
      'cycle_detection',
    ],
    findings,
    summary: {
      node_count: nodes.length,
      edge_count: edges.length,
      start_count: starts.length,
      end_count: ends.length,
      unreachable_node_ids: unreachable,
      dead_end_node_ids: deadEnds,
      cycle_detected: cycleDetected,
    },
  };
}

function artifactSnapshotForConsistency(projectId: string, architectureId: string | null) {
  const reqs = [...store.requirements.values()]
    .filter((r) => r.project_id === projectId)
    .sort((a, b) => a.id.localeCompare(b.id));
  const archs = [...store.architectures.values()]
    .filter((a) => a.project_id === projectId && (!architectureId || a.id === architectureId))
    .sort((a, b) => a.id.localeCompare(b.id));
  const diags = [...store.diagrams.values()]
    .filter((d) => d.project_id === projectId)
    .sort((a, b) => a.id.localeCompare(b.id));
  return [
    ...reqs.map((r) => ({
      artifact_type: 'requirement' as const,
      artifact_id: r.id,
      version: null,
      status: r.status,
      updated_at: r.updated_at,
    })),
    ...archs.map((a) => ({
      artifact_type: 'architecture' as const,
      artifact_id: a.id,
      version: a.version,
      status: a.status,
      updated_at: a.updated_at,
    })),
    ...diags.map((d) => ({
      artifact_type: 'diagram' as const,
      artifact_id: d.id,
      version: d.version,
      status: d.status,
      updated_at: d.updated_at,
    })),
  ];
}

function isReportStale(report: ConsistencyReportRecord): boolean {
  const current = artifactSnapshotForConsistency(report.project_id, report.architecture_id);
  return JSON.stringify(current) !== JSON.stringify(report.artifact_versions);
}

function runConsistencyCheck(projectId: string, architectureId: string | null, userId: string): ConsistencyReportRecord {
  const reqs = [...store.requirements.values()].filter((r) => r.project_id === projectId);
  const approvedReqs = reqs.filter((r) => r.status === 'approved');
  const projectArchs = [...store.architectures.values()]
    .filter((a) => a.project_id === projectId)
    .sort((a, b) => b.version - a.version);
  const arch = architectureId
    ? projectArchs.find((a) => a.id === architectureId) ?? null
    : projectArchs[0] ?? null;
  const diagrams = [...store.diagrams.values()].filter((d) => d.project_id === projectId);

  const findings: ConsistencyFinding[] = [];
  const coverageItems = approvedReqs.map((req) => {
    const linkedIds: string[] = [];
    if (arch) {
      for (const comp of arch.components) {
        const reqIds = strArr(comp.related_requirement_ids);
        const reqCodes = strArr(comp.associated_requirement_codes);
        if (reqIds.includes(req.id) || reqCodes.includes(req.requirement_code)) {
          linkedIds.push(str(comp.identifier) || str(comp.name));
        }
      }
    }
    if (linkedIds.length > 0) {
      return {
        requirement_id: req.id,
        requirement_code: req.requirement_code,
        status: 'fully_covered' as const,
        linked_component_ids: linkedIds,
        explanation: `Mapped to ${linkedIds.join(', ')}`,
      };
    }
    return {
      requirement_id: req.id,
      requirement_code: req.requirement_code,
      status: 'uncovered' as const,
      linked_component_ids: [],
      explanation: arch
        ? 'No architecture component references this requirement yet.'
        : 'No saved architecture available to trace this requirement.',
    };
  });

  if (!arch) {
    findings.push({
      rule_id: 'arch_missing',
      rule_name: 'Architecture specification required',
      category: 'requirements_to_architecture',
      severity: 'warning',
      status: 'needs_clarification',
      message: 'No architecture specification has been saved for this project yet.',
      affected_artifact_ids: [],
      source_requirement_ids: approvedReqs.map((r) => r.id),
      suggested_resolution: 'Create or generate an architecture specification to evaluate requirement coverage.',
      evidence: null,
    });
  }

  for (const item of coverageItems) {
    if (item.status === 'uncovered') {
      findings.push({
        rule_id: 'req_uncovered',
        rule_name: 'Requirement lacks component coverage',
        category: 'requirements_to_architecture',
        severity: 'warning',
        status: 'warning',
        message: `${item.requirement_code} is approved but not linked to an architecture component.`,
        affected_artifact_ids: [item.requirement_id],
        source_requirement_ids: [item.requirement_id],
        suggested_resolution: 'Assign this requirement to a component in the architecture specification.',
        evidence: item.explanation,
      });
    }
  }

  const fullyCovered = coverageItems.filter((i) => i.status === 'fully_covered').length;
  const totalApproved = approvedReqs.length;
  const hasFailed = findings.some((f) => f.status === 'failed');
  const hasWarning = findings.some((f) => f.status === 'warning');
  const hasClarification = findings.some((f) => f.status === 'needs_clarification');
  const status: ConsistencyReportRecord['status'] = hasFailed
    ? 'failed'
    : hasWarning
      ? 'warning'
      : hasClarification
        ? 'needs_clarification'
        : 'passed';

  const categories: ConsistencyFinding['category'][] = [
    'requirements_to_architecture',
    'architecture_to_uml',
    'requirements_to_uml',
    'component_dependencies',
    'interfaces_data_flows',
    'security_non_functional',
  ];

  const report: ConsistencyReportRecord = {
    id: uuid(),
    project_id: projectId,
    architecture_id: arch?.id ?? null,
    initiated_by: userId,
    status,
    validated_at: nowIso(),
    artifact_versions: artifactSnapshotForConsistency(projectId, arch?.id ?? null),
    categories: categories.map((category) => {
      const catFindings = findings.filter((f) => f.category === category);
      const catStatus = catFindings.some((f) => f.status === 'failed')
        ? 'failed'
        : catFindings.some((f) => f.status === 'warning')
          ? 'warning'
          : catFindings.some((f) => f.status === 'needs_clarification')
            ? 'needs_clarification'
            : 'passed';
      return { category, status: catStatus, findings: catFindings };
    }),
    findings,
    coverage: {
      total_approved_requirements: totalApproved,
      fully_covered_requirements: fullyCovered,
      partially_covered_requirements: 0,
      uncovered_requirements: totalApproved - fullyCovered,
      invalid_traceability_links: 0,
      coverage_percentage: totalApproved > 0 ? Math.round((fullyCovered / totalApproved) * 100) : null,
      items: coverageItems,
    },
    summary:
      findings.length === 0
        ? `Checked ${totalApproved} approved requirement(s), ${arch ? 1 : 0} architecture(s), and ${diagrams.length} diagram(s) with no issues found.`
        : `Identified ${findings.length} finding(s) across ${totalApproved} approved requirement(s), ${arch ? 1 : 0} architecture(s), and ${diagrams.length} diagram(s).`,
  };
  store.consistencyReports.set(report.id, report);
  return report;
}

const app = express();
app.disable('x-powered-by');
app.use(express.json({ limit: '5mb' }));
app.use(express.urlencoded({ extended: false }));

const api = express.Router();

// Health & root
api.get('/health', (_req, res) => {
  res.json({ status: 'ok', database: 'available', version: '0.1.0' });
});
api.get('/', (_req, res) => {
  res.json({ name: 'Zral AI API', version: 'v1', message: 'Engineering intelligence API is ready' });
});

// Auth routes
api.post('/auth/register', async (req, res) => {
  const full_name = str(req.body?.full_name).trim();
  const email = str(req.body?.email).trim().toLowerCase();
  const password = str(req.body?.password);
  if (!full_name || !email || password.length < 8) {
    res.status(422).json({ detail: 'Full name, valid email, and password (8+ characters) are required' });
    return;
  }
  if (store.usersByEmail.has(email)) {
    res.status(409).json({ detail: 'An account with this email already exists' });
    return;
  }
  const now = nowIso();
  const user: UserRecord = {
    id: uuid(),
    full_name,
    email,
    password_hash: await bcrypt.hash(password, 10),
    is_active: true,
    created_at: now,
  };
  store.users.set(user.id, user);
  store.usersByEmail.set(email, user.id);

  // Create default personal workspace matching the original backend
  const workspace: WorkspaceRecord = {
    id: uuid(),
    name: `${full_name.split(/\s+/)[0]}'s Workspace`,
    description: 'Personal engineering workspace',
    workspace_type: 'personal',
    created_at: now,
    updated_at: now,
  };
  store.workspaces.set(workspace.id, workspace);
  const member: WorkspaceMemberRecord = {
    id: uuid(),
    workspace_id: workspace.id,
    user_id: user.id,
    role: 'owner',
    joined_at: now,
  };
  store.members.set(member.id, member);

  res.status(201).json(sanitizeUser(user));
});

async function handleLogin(emailInput: string, passwordInput: string, res: Response) {
  const email = emailInput.trim().toLowerCase();
  const userId = store.usersByEmail.get(email);
  const user = userId ? store.users.get(userId) : undefined;
  if (!user || !(await bcrypt.compare(passwordInput, user.password_hash))) {
    res.status(401).json({ detail: 'Invalid email or password' });
    return;
  }
  res.json(createAccessToken(user.id));
}

api.post('/auth/login', async (req, res) => {
  await handleLogin(str(req.body?.email), str(req.body?.password), res);
});
api.post('/auth/token', async (req, res) => {
  await handleLogin(str(req.body?.username), str(req.body?.password), res);
});
api.get('/auth/me', requireAuth, (req: AuthedRequest, res) => {
  res.json(sanitizeUser(req.currentUser!));
});
api.post('/auth/logout', requireAuth, (_req, res) => {
  res.json({ message: 'Logout acknowledged; dispose of the bearer token on the client' });
});

// Workspace routes
api.get('/workspaces', requireAuth, (req: AuthedRequest, res) => {
  const userId = req.currentUser!.id;
  const workspaces: WorkspaceRecord[] = [];
  for (const member of store.members.values()) {
    if (member.user_id === userId) {
      const ws = store.workspaces.get(member.workspace_id);
      if (ws) workspaces.push(ws);
    }
  }
  res.json(workspaces);
});

api.post('/workspaces', requireAuth, (req: AuthedRequest, res) => {
  const name = str(req.body?.name).trim();
  const description = typeof req.body?.description === 'string' ? req.body.description : null;
  const workspace_type: WorkspaceType = req.body?.workspace_type === 'team' ? 'team' : 'personal';
  if (!name) {
    res.status(422).json({ detail: 'Workspace name is required' });
    return;
  }
  const now = nowIso();
  const workspace: WorkspaceRecord = {
    id: uuid(),
    name,
    description,
    workspace_type,
    created_at: now,
    updated_at: now,
  };
  store.workspaces.set(workspace.id, workspace);
  const member: WorkspaceMemberRecord = {
    id: uuid(),
    workspace_id: workspace.id,
    user_id: req.currentUser!.id,
    role: 'owner',
    joined_at: now,
  };
  store.members.set(member.id, member);
  res.status(201).json(workspace);
});

api.get('/workspaces/:workspaceId', requireAuth, (req: AuthedRequest, res) => {
  const workspaceId = param(req, 'workspaceId');
  const member = getMembership(workspaceId, req.currentUser!.id);
  const ws = store.workspaces.get(workspaceId);
  if (!member || !ws) {
    res.status(404).json({ detail: 'Workspace not found' });
    return;
  }
  res.json(ws);
});

api.patch('/workspaces/:workspaceId', requireAuth, (req: AuthedRequest, res) => {
  const workspaceId = param(req, 'workspaceId');
  const member = getMembership(workspaceId, req.currentUser!.id);
  const ws = store.workspaces.get(workspaceId);
  if (!member || !ws) {
    res.status(404).json({ detail: 'Workspace not found' });
    return;
  }
  if (!ADMIN_ROLES.has(member.role)) {
    res.status(403).json({ detail: 'Insufficient permissions' });
    return;
  }
  if (typeof req.body?.name === 'string' && req.body.name.trim()) ws.name = req.body.name.trim();
  if (req.body?.description !== undefined) ws.description = typeof req.body.description === 'string' ? req.body.description : null;
  ws.updated_at = nowIso();
  res.json(ws);
});

api.delete('/workspaces/:workspaceId', requireAuth, (req: AuthedRequest, res) => {
  const workspaceId = param(req, 'workspaceId');
  const member = getMembership(workspaceId, req.currentUser!.id);
  if (!member || !store.workspaces.has(workspaceId)) {
    res.status(404).json({ detail: 'Workspace not found' });
    return;
  }
  if (member.role !== 'owner') {
    res.status(403).json({ detail: 'Only owners can delete workspaces' });
    return;
  }
  const hasProjects = [...store.projects.values()].some((p) => p.workspace_id === workspaceId);
  const memberCount = [...store.members.values()].filter((m) => m.workspace_id === workspaceId).length;
  if (hasProjects || memberCount > 1) {
    res.status(409).json({ detail: 'Workspace must have no projects and no other members before deletion' });
    return;
  }
  store.members.delete(member.id);
  store.workspaces.delete(workspaceId);
  res.status(204).end();
});

api.get('/workspaces/:workspaceId/members', requireAuth, (req: AuthedRequest, res) => {
  const workspaceId = param(req, 'workspaceId');
  if (!getMembership(workspaceId, req.currentUser!.id)) {
    res.status(404).json({ detail: 'Workspace not found' });
    return;
  }
  const result = [...store.members.values()]
    .filter((m) => m.workspace_id === workspaceId)
    .map((m) => {
      const u = store.users.get(m.user_id);
      return {
        id: m.id,
        user_id: m.user_id,
        full_name: u?.full_name ?? '',
        email: u?.email ?? '',
        role: m.role,
        joined_at: m.joined_at,
      };
    });
  res.json(result);
});

// Project routes
api.post('/projects', requireAuth, (req: AuthedRequest, res) => {
  const workspaceId = str(req.body?.workspace_id);
  const name = str(req.body?.name).trim();
  const project_type = str(req.body?.project_type).trim() || 'web_application';
  const description = typeof req.body?.description === 'string' ? req.body.description : null;
  if (!store.workspaces.has(workspaceId)) {
    res.status(404).json({ detail: 'Workspace not found' });
    return;
  }
  const member = getMembership(workspaceId, req.currentUser!.id);
  if (!member) {
    res.status(404).json({ detail: 'Workspace not found' });
    return;
  }
  if (!EDIT_ROLES.has(member.role)) {
    res.status(403).json({ detail: 'Viewers cannot create projects' });
    return;
  }
  if (!name) {
    res.status(422).json({ detail: 'Project name is required' });
    return;
  }
  const now = nowIso();
  const project: ProjectRecord = {
    id: uuid(),
    workspace_id: workspaceId,
    created_by: req.currentUser!.id,
    name,
    description,
    project_type,
    status: 'draft',
    created_at: now,
    updated_at: now,
  };
  store.projects.set(project.id, project);
  appendProjectVersion(project, req.currentUser!.id, 'Initial project definition');
  res.status(201).json({ ...project, workspace_role: member.role });
});

api.get('/projects', requireAuth, (req: AuthedRequest, res) => {
  const userId = req.currentUser!.id;
  const roleByWorkspace = new Map<string, WorkspaceRole>();
  for (const m of store.members.values()) {
    if (m.user_id === userId) roleByWorkspace.set(m.workspace_id, m.role);
  }
  const wsFilter = str(req.query.workspace_id);
  const statusFilter = str(req.query.status);
  const typeFilter = str(req.query.project_type);
  const search = str(req.query.search).toLowerCase();
  const page = Math.max(1, Number(req.query.page || 1));
  const pageSize = Math.min(100, Math.max(1, Number(req.query.page_size || 20)));
  const limit = req.query.limit !== undefined ? Math.min(100, Math.max(1, Number(req.query.limit))) : pageSize;
  const offset = req.query.offset !== undefined ? Math.max(0, Number(req.query.offset)) : (page - 1) * pageSize;

  const list = [...store.projects.values()]
    .filter((p) => roleByWorkspace.has(p.workspace_id))
    .filter((p) => (!wsFilter || p.workspace_id === wsFilter))
    .filter((p) => (!statusFilter || p.status === statusFilter))
    .filter((p) => (!typeFilter || p.project_type === typeFilter))
    .filter((p) => (!search || p.name.toLowerCase().includes(search)))
    .sort((a, b) => b.updated_at.localeCompare(a.updated_at))
    .slice(offset, offset + limit)
    .map((p) => ({ ...p, workspace_role: roleByWorkspace.get(p.workspace_id) ?? null }));

  res.json(list);
});

api.get('/projects/:projectId', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  res.json({ ...access.project, workspace_role: access.member.role });
});

api.patch('/projects/:projectId', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot update projects' });
    return;
  }
  const { project } = access;
  if (req.body?.status !== undefined) {
    const nextStatus = str(req.body.status) as ProjectStatus;
    if (!VALID_PROJECT_TRANSITIONS[project.status]?.has(nextStatus)) {
      res.status(422).json({ detail: `Cannot transition project from ${project.status} to ${nextStatus}` });
      return;
    }
    project.status = nextStatus;
  }
  if (typeof req.body?.name === 'string' && req.body.name.trim()) project.name = req.body.name.trim();
  if (req.body?.description !== undefined) project.description = typeof req.body.description === 'string' ? req.body.description : null;
  if (typeof req.body?.project_type === 'string' && req.body.project_type.trim()) project.project_type = req.body.project_type.trim();
  project.updated_at = nowIso();
  res.json({ ...project, workspace_role: access.member.role });
});

api.delete('/projects/:projectId', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  if (!ADMIN_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Only owners and admins can delete projects' });
    return;
  }
  if (hasProjectArtifacts(access.project.id)) {
    res.status(409).json({ detail: 'Project has dependent engineering artifacts; archive it instead' });
    return;
  }
  store.projects.delete(access.project.id);
  store.projectVersions.delete(access.project.id);
  res.status(204).end();
});

api.post('/projects/:projectId/versions', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot create project versions' });
    return;
  }
  const summary = typeof req.body?.version_summary === 'string' ? req.body.version_summary : null;
  res.status(201).json(appendProjectVersion(access.project, req.currentUser!.id, summary));
});

api.get('/projects/:projectId/versions', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  const versions = [...(store.projectVersions.get(access.project.id) ?? [])].sort(
    (a, b) => b.version_number - a.version_number,
  );
  res.json(versions);
});

api.get('/projects/:projectId/versions/:versionId', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  const version = (store.projectVersions.get(access.project.id) ?? []).find(
    (v) => v.id === param(req, 'versionId'),
  );
  if (!version) {
    res.status(404).json({ detail: 'Project version not found' });
    return;
  }
  res.json(version);
});

// Requirements & Agent runs
api.get('/projects/:projectId/requirements', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  const list = [...store.requirements.values()]
    .filter((r) => r.project_id === access.project.id)
    .sort((a, b) => a.requirement_code.localeCompare(b.requirement_code));
  res.json(list);
});

api.get('/projects/:projectId/agent-runs', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  const list = [...store.agentRuns.values()]
    .filter((r) => r.project_id === access.project.id)
    .sort((a, b) => b.created_at.localeCompare(a.created_at));
  res.json(list);
});

api.get('/requirements/:requirementId', requireAuth, (req: AuthedRequest, res) => {
  const requirement = store.requirements.get(param(req, 'requirementId'));
  if (!requirement || !getProjectAccess(requirement.project_id, req.currentUser!.id)) {
    res.status(404).json({ detail: 'Requirement not found' });
    return;
  }
  res.json(requirement);
});

api.patch('/requirements/:requirementId', requireAuth, (req: AuthedRequest, res) => {
  const requirement = store.requirements.get(param(req, 'requirementId'));
  const access = requirement ? getProjectAccess(requirement.project_id, req.currentUser!.id) : null;
  if (!requirement || !access) {
    res.status(404).json({ detail: 'Requirement not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot edit requirements' });
    return;
  }
  if (typeof req.body?.title === 'string') requirement.title = req.body.title;
  if (typeof req.body?.description === 'string') requirement.description = req.body.description;
  if (typeof req.body?.priority === 'string') requirement.priority = req.body.priority as RequirementRecord['priority'];
  if (Array.isArray(req.body?.acceptance_criteria)) requirement.acceptance_criteria = strArr(req.body.acceptance_criteria);
  if (typeof req.body?.rationale === 'string') requirement.rationale = req.body.rationale;
  if (Array.isArray(req.body?.assumptions)) requirement.assumptions = strArr(req.body.assumptions);
  requirement.updated_at = nowIso();
  res.json(requirement);
});

api.post('/requirements/:requirementId/approve', requireAuth, (req: AuthedRequest, res) => {
  const requirement = store.requirements.get(param(req, 'requirementId'));
  const access = requirement ? getProjectAccess(requirement.project_id, req.currentUser!.id) : null;
  if (!requirement || !access) {
    res.status(404).json({ detail: 'Requirement not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot approve requirements' });
    return;
  }
  if (requirement.validation_status === 'invalid') {
    res.status(409).json({ detail: 'Invalid requirements cannot be approved until issues are resolved' });
    return;
  }
  const ts = nowIso();
  requirement.status = 'approved';
  requirement.approved_by = req.currentUser!.id;
  requirement.approved_at = ts;
  requirement.rejection_reason = null;
  requirement.updated_at = ts;
  res.json(requirement);
});

api.post('/requirements/:requirementId/reject', requireAuth, (req: AuthedRequest, res) => {
  const requirement = store.requirements.get(param(req, 'requirementId'));
  const access = requirement ? getProjectAccess(requirement.project_id, req.currentUser!.id) : null;
  if (!requirement || !access) {
    res.status(404).json({ detail: 'Requirement not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot reject requirements' });
    return;
  }
  requirement.status = 'rejected';
  requirement.rejection_reason = str(req.body?.reason) || 'Rejected during review';
  requirement.approved_by = null;
  requirement.approved_at = null;
  requirement.updated_at = nowIso();
  res.json(requirement);
});

// Architecture & Diagram design routes
api.post('/projects/:projectId/architectures', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot create architectures' });
    return;
  }
  const existing = [...store.architectures.values()].filter((a) => a.project_id === access.project.id);
  const now = nowIso();
  const arch: ArchitectureRecord = {
    id: uuid(),
    project_id: access.project.id,
    name: str(req.body?.name) || 'System Architecture',
    description: typeof req.body?.description === 'string' ? req.body.description : null,
    architecture_type: str(req.body?.architecture_type) || 'modular_monolith',
    version: existing.length + 1,
    status: 'draft',
    specification: isObj(req.body?.specification) ? req.body.specification : {},
    components: recArr(req.body?.components),
    technology_recommendations: strArr(req.body?.technology_recommendations),
    assumptions: strArr(req.body?.assumptions),
    technical_risks: strArr(req.body?.technical_risks),
    validation_results: recArr(req.body?.validation_results),
    agent_run_id: null,
    created_by: req.currentUser!.id,
    reviewed_by: null,
    review_comments: null,
    approved_at: null,
    rejected_at: null,
    created_at: now,
    updated_at: now,
  };
  store.architectures.set(arch.id, arch);
  res.status(201).json(arch);
});

api.get('/projects/:projectId/architectures', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  const list = [...store.architectures.values()]
    .filter((a) => a.project_id === access.project.id)
    .sort((a, b) => b.version - a.version);
  res.json(list);
});

api.get('/architectures/:architectureId', requireAuth, (req: AuthedRequest, res) => {
  const arch = store.architectures.get(param(req, 'architectureId'));
  if (!arch || !getProjectAccess(arch.project_id, req.currentUser!.id)) {
    res.status(404).json({ detail: 'Architecture not found' });
    return;
  }
  res.json(arch);
});

api.patch('/architectures/:architectureId', requireAuth, (req: AuthedRequest, res) => {
  const arch = store.architectures.get(param(req, 'architectureId'));
  const access = arch ? getProjectAccess(arch.project_id, req.currentUser!.id) : null;
  if (!arch || !access) {
    res.status(404).json({ detail: 'Architecture not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot edit architectures' });
    return;
  }
  if (typeof req.body?.name === 'string') arch.name = req.body.name;
  if (req.body?.description !== undefined) arch.description = typeof req.body.description === 'string' ? req.body.description : null;
  if (isObj(req.body?.specification)) arch.specification = req.body.specification;
  if (Array.isArray(req.body?.components)) arch.components = recArr(req.body.components);
  if (req.body?.status === 'approved' || req.body?.status === 'rejected' || req.body?.status === 'draft' || req.body?.status === 'under_review') {
    arch.status = req.body.status;
    arch.reviewed_by = req.currentUser!.id;
    const ts = nowIso();
    if (req.body.status === 'approved') arch.approved_at = ts;
    if (req.body.status === 'rejected') arch.rejected_at = ts;
  }
  arch.updated_at = nowIso();
  res.json(arch);
});

api.post('/projects/:projectId/diagrams', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot create diagrams' });
    return;
  }
  const archId = typeof req.body?.architecture_id === 'string' ? req.body.architecture_id : null;
  if (archId) {
    const arch = store.architectures.get(archId);
    if (!arch || arch.project_id !== access.project.id) {
      res.status(404).json({ detail: 'Architecture not found' });
      return;
    }
  }
  const now = nowIso();
  const diagram: DiagramRecord = {
    id: uuid(),
    project_id: access.project.id,
    architecture_id: archId,
    name: str(req.body?.name) || 'Untitled Diagram',
    diagram_type: str(req.body?.diagram_type) || 'component',
    description: typeof req.body?.description === 'string' ? req.body.description : null,
    version: 1,
    status: 'draft',
    specification: isObj(req.body?.specification) ? req.body.specification : {},
    mermaid_source: typeof req.body?.mermaid_source === 'string' ? req.body.mermaid_source : null,
    validation_results: recArr(req.body?.validation_results),
    metadata_json: isObj(req.body?.metadata_json) ? req.body.metadata_json : {},
    agent_run_id: null,
    created_by: req.currentUser!.id,
    reviewed_by: null,
    review_comments: null,
    approved_at: null,
    rejected_at: null,
    created_at: now,
    updated_at: now,
  };
  store.diagrams.set(diagram.id, diagram);
  appendDiagramVersion(diagram, req.currentUser!.id);
  res.status(201).json(diagram);
});

api.get('/projects/:projectId/diagrams', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  const list = [...store.diagrams.values()]
    .filter((d) => d.project_id === access.project.id)
    .sort((a, b) => b.updated_at.localeCompare(a.updated_at));
  res.json(list);
});

api.get('/diagrams/:diagramId', requireAuth, (req: AuthedRequest, res) => {
  const diagram = store.diagrams.get(param(req, 'diagramId'));
  if (!diagram || !getProjectAccess(diagram.project_id, req.currentUser!.id)) {
    res.status(404).json({ detail: 'Diagram not found' });
    return;
  }
  res.json(diagram);
});

api.patch('/diagrams/:diagramId', requireAuth, (req: AuthedRequest, res) => {
  const diagram = store.diagrams.get(param(req, 'diagramId'));
  const access = diagram ? getProjectAccess(diagram.project_id, req.currentUser!.id) : null;
  if (!diagram || !access) {
    res.status(404).json({ detail: 'Diagram not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot edit diagrams' });
    return;
  }
  if (diagram.status === 'approved' && req.body?.status !== 'rejected') {
    res.status(409).json({ detail: 'Approved diagrams cannot be edited' });
    return;
  }
  if (typeof req.body?.name === 'string') diagram.name = req.body.name;
  if (req.body?.description !== undefined) diagram.description = typeof req.body.description === 'string' ? req.body.description : null;
  if (isObj(req.body?.specification)) diagram.specification = req.body.specification;
  if (req.body?.mermaid_source !== undefined) diagram.mermaid_source = typeof req.body.mermaid_source === 'string' ? req.body.mermaid_source : null;
  if (isObj(req.body?.metadata_json)) diagram.metadata_json = req.body.metadata_json;
  if (Array.isArray(req.body?.validation_results)) diagram.validation_results = recArr(req.body.validation_results);
  diagram.version += 1;
  diagram.updated_at = nowIso();
  appendDiagramVersion(diagram, req.currentUser!.id);
  res.json(diagram);
});

api.post('/diagrams/:diagramId/validate', requireAuth, (req: AuthedRequest, res) => {
  const diagram = store.diagrams.get(param(req, 'diagramId'));
  const access = diagram ? getProjectAccess(diagram.project_id, req.currentUser!.id) : null;
  if (!diagram || !access) {
    res.status(404).json({ detail: 'Diagram not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot validate diagrams' });
    return;
  }
  const spec = isObj(req.body?.specification) ? req.body.specification : undefined;
  const result = validateDiagramSpec(diagram, spec);
  if (!spec) {
    diagram.validation_results = [result];
    diagram.updated_at = nowIso();
  }
  res.json({ diagram_id: diagram.id, validation_results: result });
});

api.get('/diagrams/:diagramId/versions', requireAuth, (req: AuthedRequest, res) => {
  const diagram = store.diagrams.get(param(req, 'diagramId'));
  if (!diagram || !getProjectAccess(diagram.project_id, req.currentUser!.id)) {
    res.status(404).json({ detail: 'Diagram not found' });
    return;
  }
  const versions = [...(store.diagramVersions.get(diagram.id) ?? [])].sort((a, b) => b.version - a.version);
  res.json(versions);
});

// Consistency routes
api.post('/projects/:projectId/consistency/validate', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot run consistency validation' });
    return;
  }
  const archId = typeof req.body?.architecture_id === 'string' ? req.body.architecture_id : null;
  if (archId) {
    const arch = store.architectures.get(archId);
    if (!arch || arch.project_id !== access.project.id) {
      res.status(404).json({ detail: 'Architecture not found' });
      return;
    }
  }
  const report = runConsistencyCheck(access.project.id, archId, req.currentUser!.id);
  res.json({ ...report, is_stale: false });
});

api.get('/projects/:projectId/consistency/reports', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  const reports = [...store.consistencyReports.values()]
    .filter((r) => r.project_id === access.project.id)
    .sort((a, b) => b.validated_at.localeCompare(a.validated_at))
    .map((r) => ({
      id: r.id,
      project_id: r.project_id,
      architecture_id: r.architecture_id,
      initiated_by: r.initiated_by,
      status: r.status,
      validated_at: r.validated_at,
      is_stale: isReportStale(r),
      finding_count: r.findings.length,
      summary: r.summary,
    }));
  res.json(reports);
});

api.get('/consistency/reports/:reportId', requireAuth, (req: AuthedRequest, res) => {
  const report = store.consistencyReports.get(param(req, 'reportId'));
  if (!report || !getProjectAccess(report.project_id, req.currentUser!.id)) {
    res.status(404).json({ detail: 'Consistency report not found' });
    return;
  }
  res.json({ ...report, is_stale: isReportStale(report) });
});

api.post('/projects/:projectId/consistency/impact', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  const requirement_id = typeof req.body?.requirement_id === 'string' ? req.body.requirement_id : null;
  const architecture_id = typeof req.body?.architecture_id === 'string' ? req.body.architecture_id : null;
  const component_id = typeof req.body?.component_id === 'string' ? req.body.component_id : null;

  const confirmed_impacts: Record<string, unknown>[] = [];
  const potential_impacts: Record<string, unknown>[] = [];

  const archs = [...store.architectures.values()].filter(
    (a) => a.project_id === access.project.id && (!architecture_id || a.id === architecture_id),
  );
  if (requirement_id) {
    const reqRecord = store.requirements.get(requirement_id);
    if (!reqRecord || reqRecord.project_id !== access.project.id) {
      res.status(404).json({ detail: 'Requirement or component not found' });
      return;
    }
    for (const arch of archs) {
      for (const comp of arch.components) {
        if (strArr(comp.related_requirement_ids).includes(requirement_id)) {
          confirmed_impacts.push({
            artifact_type: 'component',
            artifact_id: str(comp.identifier) || str(comp.name),
            name: str(comp.name),
            relationship: 'implements_requirement',
            evidence: `Linked to ${reqRecord.requirement_code}`,
          });
        }
      }
    }
  }
  res.json({
    project_id: access.project.id,
    requirement_id,
    architecture_id,
    component_id,
    confirmed_impacts,
    potential_impacts,
    limitation: 'Impact analysis covers direct explicit links only; transitive effects are not computed.',
  });
});

// Screen Design routes
api.post('/projects/:projectId/screens', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot edit UI/UX designs' });
    return;
  }
  const spec = isObj(req.body?.specification) ? req.body.specification : {};
  const meta = isObj(spec.metadata) ? spec.metadata : {};
  const now = nowIso();
  const screen: ScreenDesignRecord = {
    id: uuid(),
    project_id: access.project.id,
    architecture_id: typeof spec.source_architecture_id === 'string' ? spec.source_architecture_id : null,
    name: str(req.body?.name) || 'Untitled Screen',
    description: typeof req.body?.description === 'string' ? req.body.description : null,
    screen_type: str(meta.screen_type) || 'page',
    platform: str(meta.platform) || 'web',
    specification: spec,
    version: 1,
    status: 'draft',
    created_by: req.currentUser!.id,
    agent_run_id: null,
    reviewed_by: null,
    review_comments: null,
    approved_at: null,
    rejected_at: null,
    created_at: now,
    updated_at: now,
  };
  store.screens.set(screen.id, screen);
  appendScreenVersion(screen, req.currentUser!.id);
  res.status(201).json(screen);
});

api.get('/projects/:projectId/screens', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  const list = [...store.screens.values()]
    .filter((s) => s.project_id === access.project.id)
    .sort((a, b) => b.updated_at.localeCompare(a.updated_at));
  res.json(list);
});

api.get('/screens/:screenId', requireAuth, (req: AuthedRequest, res) => {
  const screen = store.screens.get(param(req, 'screenId'));
  if (!screen || !getProjectAccess(screen.project_id, req.currentUser!.id)) {
    res.status(404).json({ detail: 'Screen design not found' });
    return;
  }
  res.json(screen);
});

api.patch('/screens/:screenId', requireAuth, (req: AuthedRequest, res) => {
  const screen = store.screens.get(param(req, 'screenId'));
  const access = screen ? getProjectAccess(screen.project_id, req.currentUser!.id) : null;
  if (!screen || !access) {
    res.status(404).json({ detail: 'Screen design not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot edit UI/UX designs' });
    return;
  }
  if (screen.status !== 'draft') {
    res.status(409).json({ detail: 'Only draft screen designs can be edited' });
    return;
  }
  if (typeof req.body?.name === 'string') screen.name = req.body.name;
  if (req.body?.description !== undefined) screen.description = typeof req.body.description === 'string' ? req.body.description : null;
  if (isObj(req.body?.specification)) {
    screen.specification = req.body.specification;
    const meta = isObj(req.body.specification.metadata) ? req.body.specification.metadata : {};
    if (typeof meta.screen_type === 'string') screen.screen_type = meta.screen_type;
    if (typeof meta.platform === 'string') screen.platform = meta.platform;
  }
  screen.version += 1;
  screen.updated_at = nowIso();
  appendScreenVersion(screen, req.currentUser!.id);
  res.json(screen);
});

api.post('/screens/:screenId/review', requireAuth, (req: AuthedRequest, res) => {
  const screen = store.screens.get(param(req, 'screenId'));
  const access = screen ? getProjectAccess(screen.project_id, req.currentUser!.id) : null;
  if (!screen || !access) {
    res.status(404).json({ detail: 'Screen design not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot edit UI/UX designs' });
    return;
  }
  const result = applyReviewTransition(
    screen,
    str(req.body?.status) as DesignStatus,
    typeof req.body?.review_comments === 'string' ? req.body.review_comments : null,
    req.currentUser!.id,
  );
  if (!result.ok) {
    res.status(409).json({ detail: result.message });
    return;
  }
  screen.updated_at = nowIso();
  res.json(screen);
});

api.get('/screens/:screenId/versions', requireAuth, (req: AuthedRequest, res) => {
  const screen = store.screens.get(param(req, 'screenId'));
  if (!screen || !getProjectAccess(screen.project_id, req.currentUser!.id)) {
    res.status(404).json({ detail: 'Screen design not found' });
    return;
  }
  const versions = [...(store.screenVersions.get(screen.id) ?? [])].sort((a, b) => b.version - a.version);
  res.json(versions);
});

// Design System routes
api.post('/projects/:projectId/design-system', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot edit UI/UX designs' });
    return;
  }
  if (store.designSystemByProject.has(access.project.id)) {
    res.status(409).json({ detail: 'This project already has a design system' });
    return;
  }
  const incomingSpec = isObj(req.body?.specification) ? req.body.specification : {};
  const now = nowIso();
  const ds: DesignSystemRecord = {
    id: uuid(),
    project_id: access.project.id,
    name: str(req.body?.name) || 'Design System',
    description: typeof req.body?.description === 'string' ? req.body.description : null,
    specification: {
      tokens: recArr(incomingSpec.tokens),
      component_conventions: recArr(incomingSpec.component_conventions),
      accessibility: isObj(incomingSpec.accessibility)
        ? incomingSpec.accessibility
        : {
            minimum_contrast_ratio: 4.5,
            minimum_touch_target_px: 44,
            focus_indicator_required: true,
            keyboard_accessibility_required: true,
            reduced_motion_supported: true,
            text_scaling_supported: true,
            additional_constraints: [],
          },
    },
    version: 1,
    status: 'draft',
    created_by: req.currentUser!.id,
    agent_run_id: null,
    reviewed_by: null,
    review_comments: null,
    approved_at: null,
    rejected_at: null,
    created_at: now,
    updated_at: now,
  };
  store.designSystems.set(ds.id, ds);
  store.designSystemByProject.set(access.project.id, ds.id);
  appendDesignSystemVersion(ds, req.currentUser!.id);
  res.status(201).json(ds);
});

api.get('/projects/:projectId/design-system', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  const dsId = store.designSystemByProject.get(access.project.id);
  const ds = dsId ? store.designSystems.get(dsId) : undefined;
  if (!ds) {
    res.status(404).json({ detail: 'Design system not found' });
    return;
  }
  res.json(ds);
});

api.patch('/design-systems/:designSystemId', requireAuth, (req: AuthedRequest, res) => {
  const ds = store.designSystems.get(param(req, 'designSystemId'));
  const access = ds ? getProjectAccess(ds.project_id, req.currentUser!.id) : null;
  if (!ds || !access) {
    res.status(404).json({ detail: 'Design system not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot edit UI/UX designs' });
    return;
  }
  if (ds.status !== 'draft') {
    res.status(409).json({ detail: 'Only draft design systems can be edited' });
    return;
  }
  if (typeof req.body?.name === 'string') ds.name = req.body.name;
  if (req.body?.description !== undefined) ds.description = typeof req.body.description === 'string' ? req.body.description : null;
  if (isObj(req.body?.specification)) {
    ds.specification = {
      tokens: recArr(req.body.specification.tokens),
      component_conventions: recArr(req.body.specification.component_conventions),
      accessibility: isObj(req.body.specification.accessibility)
        ? req.body.specification.accessibility
        : ds.specification.accessibility,
    };
  }
  ds.version += 1;
  ds.updated_at = nowIso();
  appendDesignSystemVersion(ds, req.currentUser!.id);
  res.json(ds);
});

api.post('/design-systems/:designSystemId/review', requireAuth, (req: AuthedRequest, res) => {
  const ds = store.designSystems.get(param(req, 'designSystemId'));
  const access = ds ? getProjectAccess(ds.project_id, req.currentUser!.id) : null;
  if (!ds || !access) {
    res.status(404).json({ detail: 'Design system not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot edit UI/UX designs' });
    return;
  }
  const result = applyReviewTransition(
    ds,
    str(req.body?.status) as DesignStatus,
    typeof req.body?.review_comments === 'string' ? req.body.review_comments : null,
    req.currentUser!.id,
  );
  if (!result.ok) {
    res.status(409).json({ detail: result.message });
    return;
  }
  ds.updated_at = nowIso();
  res.json(ds);
});

api.get('/design-systems/:designSystemId/versions', requireAuth, (req: AuthedRequest, res) => {
  const ds = store.designSystems.get(param(req, 'designSystemId'));
  if (!ds || !getProjectAccess(ds.project_id, req.currentUser!.id)) {
    res.status(404).json({ detail: 'Design system not found' });
    return;
  }
  const versions = [...(store.designSystemVersions.get(ds.id) ?? [])].sort((a, b) => b.version - a.version);
  res.json(versions);
});

api.put('/design-systems/:designSystemId/tokens/:tokenId', requireAuth, (req: AuthedRequest, res) => {
  const ds = store.designSystems.get(param(req, 'designSystemId'));
  const access = ds ? getProjectAccess(ds.project_id, req.currentUser!.id) : null;
  if (!ds || !access) {
    res.status(404).json({ detail: 'Design system not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot edit UI/UX designs' });
    return;
  }
  if (ds.status !== 'draft') {
    res.status(409).json({ detail: 'Only draft design systems can be edited' });
    return;
  }
  const tokenId = param(req, 'tokenId');
  const token = isObj(req.body) ? req.body : null;
  if (!token || str(token.id) !== tokenId) {
    res.status(422).json({ detail: 'Token ID in body must match URL parameter' });
    return;
  }
  const idx = ds.specification.tokens.findIndex((t) => str(t.id) === tokenId);
  if (idx >= 0) ds.specification.tokens[idx] = token;
  else ds.specification.tokens.push(token);
  ds.version += 1;
  ds.updated_at = nowIso();
  appendDesignSystemVersion(ds, req.currentUser!.id);
  res.json(ds);
});

api.delete('/design-systems/:designSystemId/tokens/:tokenId', requireAuth, (req: AuthedRequest, res) => {
  const ds = store.designSystems.get(param(req, 'designSystemId'));
  const access = ds ? getProjectAccess(ds.project_id, req.currentUser!.id) : null;
  if (!ds || !access) {
    res.status(404).json({ detail: 'Design system not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot edit UI/UX designs' });
    return;
  }
  if (ds.status !== 'draft') {
    res.status(409).json({ detail: 'Only draft design systems can be edited' });
    return;
  }
  const tokenId = param(req, 'tokenId');
  const before = ds.specification.tokens.length;
  ds.specification.tokens = ds.specification.tokens.filter((t) => str(t.id) !== tokenId);
  if (ds.specification.tokens.length === before) {
    res.status(404).json({ detail: 'Design token not found' });
    return;
  }
  ds.version += 1;
  ds.updated_at = nowIso();
  appendDesignSystemVersion(ds, req.currentUser!.id);
  res.status(204).end();
});

// User Flow routes
api.post('/projects/:projectId/flows', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot edit user flows' });
    return;
  }
  const spec = isObj(req.body?.specification) ? (req.body.specification as UserFlowRecord['specification']) : { nodes: [], edges: [], source_requirement_ids: [], assumptions: [] };
  const now = nowIso();
  const flow: UserFlowRecord = {
    id: uuid(),
    project_id: access.project.id,
    name: str(req.body?.name) || 'Untitled Flow',
    description: typeof req.body?.description === 'string' ? req.body.description : null,
    specification: spec,
    version: 1,
    status: 'draft',
    created_by: req.currentUser!.id,
    reviewed_by: null,
    review_comments: null,
    approved_at: null,
    rejected_at: null,
    created_at: now,
    updated_at: now,
  };
  store.flows.set(flow.id, flow);
  appendFlowVersion(flow, req.currentUser!.id);
  res.status(201).json(flow);
});

api.get('/projects/:projectId/flows', requireAuth, (req: AuthedRequest, res) => {
  const access = getProjectAccess(param(req, 'projectId'), req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return;
  }
  const list = [...store.flows.values()]
    .filter((f) => f.project_id === access.project.id)
    .sort((a, b) => b.updated_at.localeCompare(a.updated_at));
  res.json(list);
});

api.get('/flows/:flowId', requireAuth, (req: AuthedRequest, res) => {
  const flow = store.flows.get(param(req, 'flowId'));
  if (!flow || !getProjectAccess(flow.project_id, req.currentUser!.id)) {
    res.status(404).json({ detail: 'User flow not found' });
    return;
  }
  res.json(flow);
});

api.patch('/flows/:flowId', requireAuth, (req: AuthedRequest, res) => {
  const flow = store.flows.get(param(req, 'flowId'));
  const access = flow ? getProjectAccess(flow.project_id, req.currentUser!.id) : null;
  if (!flow || !access) {
    res.status(404).json({ detail: 'User flow not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot edit user flows' });
    return;
  }
  if (flow.status !== 'draft') {
    res.status(409).json({ detail: 'Only draft user flows can be edited' });
    return;
  }
  if (typeof req.body?.name === 'string') flow.name = req.body.name;
  if (req.body?.description !== undefined) flow.description = typeof req.body.description === 'string' ? req.body.description : null;
  if (isObj(req.body?.specification)) flow.specification = req.body.specification as UserFlowRecord['specification'];
  flow.version += 1;
  flow.updated_at = nowIso();
  appendFlowVersion(flow, req.currentUser!.id);
  res.json(flow);
});

api.delete('/flows/:flowId', requireAuth, (req: AuthedRequest, res) => {
  const flow = store.flows.get(param(req, 'flowId'));
  const access = flow ? getProjectAccess(flow.project_id, req.currentUser!.id) : null;
  if (!flow || !access) {
    res.status(404).json({ detail: 'User flow not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot edit user flows' });
    return;
  }
  if (flow.status !== 'draft') {
    res.status(409).json({ detail: 'Only draft user flows can be deleted' });
    return;
  }
  store.flows.delete(flow.id);
  store.flowVersions.delete(flow.id);
  res.status(204).end();
});

api.post('/flows/:flowId/review', requireAuth, (req: AuthedRequest, res) => {
  const flow = store.flows.get(param(req, 'flowId'));
  const access = flow ? getProjectAccess(flow.project_id, req.currentUser!.id) : null;
  if (!flow || !access) {
    res.status(404).json({ detail: 'User flow not found' });
    return;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: 'Viewers cannot edit user flows' });
    return;
  }
  const result = applyReviewTransition(
    flow,
    str(req.body?.status) as DesignStatus,
    typeof req.body?.review_comments === 'string' ? req.body.review_comments : null,
    req.currentUser!.id,
  );
  if (!result.ok) {
    res.status(409).json({ detail: result.message });
    return;
  }
  flow.updated_at = nowIso();
  res.json(flow);
});

api.get('/flows/:flowId/versions', requireAuth, (req: AuthedRequest, res) => {
  const flow = store.flows.get(param(req, 'flowId'));
  if (!flow || !getProjectAccess(flow.project_id, req.currentUser!.id)) {
    res.status(404).json({ detail: 'User flow not found' });
    return;
  }
  const versions = [...(store.flowVersions.get(flow.id) ?? [])].sort((a, b) => b.version - a.version);
  res.json(versions);
});

api.post('/flows/:flowId/validate', requireAuth, (req: AuthedRequest, res) => {
  const flow = store.flows.get(param(req, 'flowId'));
  if (!flow || !getProjectAccess(flow.project_id, req.currentUser!.id)) {
    res.status(404).json({ detail: 'User flow not found' });
    return;
  }
  const candidate = isObj(req.body?.specification)
    ? (req.body.specification as UserFlowRecord['specification'])
    : flow.specification;
  res.json(validateFlowSpec(flow.project_id, candidate));
});

// AI generation endpoints (server-side only; fail cleanly with 503 when OPENAI_API_KEY is unset)
function ensureAiConfigured(req: AuthedRequest, res: Response, roleError: string): boolean {
  const projectId = str(req.body?.project_id);
  const access = getProjectAccess(projectId, req.currentUser!.id);
  if (!access) {
    res.status(404).json({ detail: 'Project not found' });
    return false;
  }
  if (!EDIT_ROLES.has(access.member.role)) {
    res.status(403).json({ detail: roleError });
    return false;
  }
  if (!process.env.OPENAI_API_KEY) {
    res.status(503).json({ detail: 'AI generation is not configured' });
    return false;
  }
  return true;
}

api.post('/ai/requirements/generate', requireAuth, (req: AuthedRequest, res) => {
  if (!ensureAiConfigured(req, res, 'Viewers cannot generate requirements')) return;
  res.status(503).json({ detail: 'AI generation is not yet migrated to the Node.js runtime' });
});
api.post('/ai/architectures/generate', requireAuth, (req: AuthedRequest, res) => {
  if (!ensureAiConfigured(req, res, 'Viewers cannot generate architectures')) return;
  res.status(503).json({ detail: 'AI generation is not yet migrated to the Node.js runtime' });
});
api.post('/ai/diagrams/generate', requireAuth, (req: AuthedRequest, res) => {
  if (!ensureAiConfigured(req, res, 'Viewers cannot generate diagrams')) return;
  res.status(503).json({ detail: 'AI generation is not yet migrated to the Node.js runtime' });
});
api.post('/ai/uiux/generate', requireAuth, (req: AuthedRequest, res) => {
  if (!ensureAiConfigured(req, res, 'Viewers cannot generate UI/UX designs')) return;
  res.status(503).json({ detail: 'AI generation is not yet migrated to the Node.js runtime' });
});

app.use(API_PREFIX, api);

async function start() {
  const distDir = path.resolve(__dirname, 'frontend', 'dist');
  const isProd = process.env.NODE_ENV === 'production';

  if (isProd && fs.existsSync(distDir)) {
    app.use(express.static(distDir));
    app.use((req, res) => {
      if (req.path.startsWith(API_PREFIX)) {
        res.status(404).json({ detail: 'Not found' });
        return;
      }
      res.sendFile(path.join(distDir, 'index.html'));
    });
  } else {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      configFile: path.resolve(__dirname, 'frontend', 'vite.config.ts'),
      server: {
        middlewareMode: true,
        hmr: false,
      },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  }

  app.listen(PORT, HOST, () => {
    console.log(`Zral AI running on http://${HOST}:${PORT}`);
  });
}

start().catch((err) => {
  console.error('Failed to start server:', err);
  process.exit(1);
});
