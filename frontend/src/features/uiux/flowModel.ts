import type {
  FlowEdge,
  FlowNode,
  FlowNodeType,
  FlowValidationFinding,
  FlowValidationResult,
  ScreenDesign,
  UserFlowSpecification,
} from '../../services/api';

export const FLOW_NODE_TYPES: { type: FlowNodeType; label: string; description: string }[] = [
  { type: 'start', label: 'Start', description: 'Journey entry point' },
  { type: 'screen', label: 'Screen', description: 'Linked UI screen step' },
  { type: 'decision', label: 'Decision', description: 'Conditional branch point' },
  { type: 'action', label: 'Action', description: 'User or system action' },
  { type: 'external', label: 'External', description: 'Third-party service or handoff' },
  { type: 'end', label: 'End', description: 'Journey outcome / exit' },
];

export const NODE_WIDTH = 176;
export const NODE_HEIGHT = 76;

function cloneFlowSpec(spec: UserFlowSpecification): UserFlowSpecification {
  return {
    persona: spec.persona ?? null,
    goal: spec.goal ?? null,
    entry_notes: spec.entry_notes ?? null,
    nodes: (spec.nodes ?? []).map((node) => ({
      ...node,
      position: { x: node.position?.x ?? 80, y: node.position?.y ?? 120 },
      allowed_roles: [...(node.allowed_roles ?? [])],
    })),
    edges: (spec.edges ?? []).map((edge) => ({
      ...edge,
      allowed_roles: [...(edge.allowed_roles ?? [])],
    })),
    source_requirement_ids: [...(spec.source_requirement_ids ?? [])],
    assumptions: [...(spec.assumptions ?? [])],
  };
}

export function makeFlowId(prefix: string, existing: Set<string>): string {
  const cleaned = prefix
    .replace(/[^A-Za-z0-9_.-]/g, '_')
    .replace(/^[^A-Za-z]+/, '')
    .slice(0, 36) || 'node';
  let idx = 1;
  while (existing.has(`${cleaned}_${idx}`)) idx += 1;
  return `${cleaned}_${idx}`;
}

export function createStarterFlowSpecification(): UserFlowSpecification {
  return {
    persona: 'Primary user',
    goal: 'Complete a core user journey',
    entry_notes: null,
    nodes: [
      {
        id: 'start_1',
        type: 'start',
        label: 'Start journey',
        description: 'User enters the application',
        screen_id: null,
        position: { x: 60, y: 140 },
        allowed_roles: [],
      },
      {
        id: 'screen_1',
        type: 'screen',
        label: 'Main screen',
        description: 'Link this node to a screen design',
        screen_id: null,
        position: { x: 300, y: 140 },
        allowed_roles: [],
      },
      {
        id: 'end_1',
        type: 'end',
        label: 'Goal completed',
        description: 'Successful journey outcome',
        screen_id: null,
        position: { x: 540, y: 140 },
        allowed_roles: [],
      },
    ],
    edges: [
      {
        id: 'edge_1',
        source_node_id: 'start_1',
        target_node_id: 'screen_1',
        label: 'Open app',
        trigger: 'User navigates to entry URL',
        condition: null,
        is_default: true,
        allowed_roles: [],
      },
      {
        id: 'edge_2',
        source_node_id: 'screen_1',
        target_node_id: 'end_1',
        label: 'Finish',
        trigger: 'User completes primary task',
        condition: null,
        is_default: true,
        allowed_roles: [],
      },
    ],
    source_requirement_ids: [],
    assumptions: [],
  };
}

export function addFlowNode(
  input: UserFlowSpecification,
  type: FlowNodeType,
  position?: { x: number; y: number },
  overrides?: Partial<Pick<FlowNode, 'label' | 'description' | 'screen_id'>>,
): { spec: UserFlowSpecification; nodeId: string } {
  const spec = cloneFlowSpec(input);
  const existing = new Set(spec.nodes.map((node) => node.id));
  const nodeId = makeFlowId(type, existing);
  const defaultLabels: Record<FlowNodeType, string> = {
    start: 'Start',
    screen: 'New screen',
    decision: 'Condition?',
    action: 'Perform action',
    external: 'External step',
    end: 'End',
  };
  const col = spec.nodes.length % 4;
  const row = Math.floor(spec.nodes.length / 4);
  const node: FlowNode = {
    id: nodeId,
    type,
    label: overrides?.label ?? defaultLabels[type],
    description: overrides?.description ?? null,
    screen_id: overrides?.screen_id ?? null,
    position: position ?? { x: 80 + col * 220, y: 100 + row * 130 },
    allowed_roles: [],
    entry_condition: null,
    outcome: null,
    external_system: null,
  };
  spec.nodes.push(node);
  return { spec, nodeId };
}

export function updateFlowNode(
  input: UserFlowSpecification,
  nodeId: string,
  patch: Partial<Omit<FlowNode, 'id'>>,
): UserFlowSpecification {
  const spec = cloneFlowSpec(input);
  spec.nodes = spec.nodes.map((node) => {
    if (node.id !== nodeId) return node;
    return {
      ...node,
      ...patch,
      position: patch.position
        ? { x: Math.round(Math.max(-200, Math.min(4000, patch.position.x))), y: Math.round(Math.max(-200, Math.min(4000, patch.position.y))) }
        : node.position,
    };
  });
  return spec;
}

export function removeFlowNode(input: UserFlowSpecification, nodeId: string): UserFlowSpecification {
  const spec = cloneFlowSpec(input);
  spec.nodes = spec.nodes.filter((node) => node.id !== nodeId);
  spec.edges = spec.edges.filter((edge) => edge.source_node_id !== nodeId && edge.target_node_id !== nodeId);
  return spec;
}

export function addFlowEdge(
  input: UserFlowSpecification,
  sourceNodeId: string,
  targetNodeId: string,
  overrides?: Partial<Omit<FlowEdge, 'id' | 'source_node_id' | 'target_node_id'>>,
): { spec: UserFlowSpecification; edgeId: string | null } {
  const spec = cloneFlowSpec(input);
  const nodeIds = new Set(spec.nodes.map((node) => node.id));
  if (!nodeIds.has(sourceNodeId) || !nodeIds.has(targetNodeId)) {
    return { spec, edgeId: null };
  }
  const existing = new Set(spec.edges.map((edge) => edge.id));
  const edgeId = makeFlowId('edge', existing);
  spec.edges.push({
    id: edgeId,
    source_node_id: sourceNodeId,
    target_node_id: targetNodeId,
    label: overrides?.label ?? 'Next',
    trigger: overrides?.trigger ?? null,
    condition: overrides?.condition ?? null,
    is_default: overrides?.is_default ?? false,
    allowed_roles: [...(overrides?.allowed_roles ?? [])],
  });
  return { spec, edgeId };
}

export function updateFlowEdge(
  input: UserFlowSpecification,
  edgeId: string,
  patch: Partial<Omit<FlowEdge, 'id'>>,
): UserFlowSpecification {
  const spec = cloneFlowSpec(input);
  spec.edges = spec.edges.map((edge) => (edge.id === edgeId ? { ...edge, ...patch } : edge));
  return spec;
}

export function removeFlowEdge(input: UserFlowSpecification, edgeId: string): UserFlowSpecification {
  const spec = cloneFlowSpec(input);
  spec.edges = spec.edges.filter((edge) => edge.id !== edgeId);
  return spec;
}

export function importScreensIntoFlow(screens: ScreenDesign[]): UserFlowSpecification {
  const nodes: FlowNode[] = [];
  const edges: FlowEdge[] = [];
  const screenNodeById = new Map<string, string>();
  const existingNodeIds = new Set<string>();
  const existingEdgeIds = new Set<string>();

  const startId = makeFlowId('start', existingNodeIds);
  existingNodeIds.add(startId);
  nodes.push({
    id: startId,
    type: 'start',
    label: 'Start',
    description: 'Imported journey entry point',
    screen_id: null,
    position: { x: 60, y: 140 },
    allowed_roles: [],
  });

  screens.forEach((screen, idx) => {
    const nodeId = makeFlowId('screen', existingNodeIds);
    existingNodeIds.add(nodeId);
    screenNodeById.set(screen.id, nodeId);
    const col = (idx % 3) + 1;
    const row = Math.floor(idx / 3);
    nodes.push({
      id: nodeId,
      type: 'screen',
      label: screen.name,
      description: screen.description ?? null,
      screen_id: screen.id,
      position: { x: 60 + col * 240, y: 80 + row * 150 },
      allowed_roles: [],
    });
  });

  const incomingCount = new Map<string, number>();
  for (const screen of screens) {
    const sourceNodeId = screenNodeById.get(screen.id);
    if (!sourceNodeId) continue;
    for (const ref of screen.specification.navigation_references ?? []) {
      const targetNodeId = screenNodeById.get(ref.target_screen_id);
      if (!targetNodeId) continue;
      const edgeId = makeFlowId('edge', existingEdgeIds);
      existingEdgeIds.add(edgeId);
      edges.push({
        id: edgeId,
        source_node_id: sourceNodeId,
        target_node_id: targetNodeId,
        label: ref.label || 'Navigate',
        trigger: ref.trigger || null,
        condition: ref.condition ?? null,
        is_default: false,
        allowed_roles: [...(ref.allowed_user_roles ?? [])],
      });
      incomingCount.set(targetNodeId, (incomingCount.get(targetNodeId) ?? 0) + 1);
    }
  }

  // Connect start node to screen(s) with no incoming transitions (or the first screen)
  const entryTargets = screens
    .map((s) => screenNodeById.get(s.id)!)
    .filter((id) => !incomingCount.has(id));
  const initialTargets = entryTargets.length > 0 ? entryTargets.slice(0, 1) : (screens[0] ? [screenNodeById.get(screens[0].id)!] : []);
  for (const targetId of initialTargets) {
    const edgeId = makeFlowId('edge', existingEdgeIds);
    existingEdgeIds.add(edgeId);
    edges.push({
      id: edgeId,
      source_node_id: startId,
      target_node_id: targetId,
      label: 'Enter',
      trigger: null,
      condition: null,
      is_default: true,
      allowed_roles: [],
    });
  }

  const requirementIds = new Set<string>();
  for (const screen of screens) {
    for (const reqId of screen.specification.source_requirement_ids ?? []) {
      requirementIds.add(reqId);
    }
  }

  return {
    persona: 'Primary user',
    goal: 'Journey imported from screen navigation specifications',
    entry_notes: null,
    nodes,
    edges,
    source_requirement_ids: [...requirementIds],
    assumptions: ['Generated from stored screen navigation references; add decision nodes and end states as needed.'],
  };
}

export function validateFlowClient(
  spec: UserFlowSpecification,
  knownScreenIds: Iterable<string> = [],
): FlowValidationResult {
  const findings: FlowValidationFinding[] = [];
  const errors: string[] = [];
  const warnings: string[] = [];

  const push = (rule_id: string, severity: 'error' | 'warning' | 'info', message: string, node_id?: string, edge_id?: string) => {
    findings.push({ rule_id, severity, message, node_id: node_id ?? null, edge_id: edge_id ?? null });
    if (severity === 'error') errors.push(message);
    else if (severity === 'warning') warnings.push(message);
  };

  const nodes = spec.nodes ?? [];
  const edges = spec.edges ?? [];
  const outgoing = new Map<string, FlowEdge[]>();
  for (const node of nodes) outgoing.set(node.id, []);
  for (const edge of edges) {
    outgoing.get(edge.source_node_id)?.push(edge);
  }

  const starts = nodes.filter((node) => node.type === 'start');
  const ends = nodes.filter((node) => node.type === 'end');

  if (nodes.length === 0) push('empty_flow', 'error', 'Flow must contain at least one node.');
  else if (starts.length === 0) push('start_node_missing', 'error', 'Flow requires a start node.');
  else if (starts.length > 1) push('multiple_start_nodes', 'warning', `Flow has ${starts.length} start nodes.`);

  if (nodes.length > 0 && ends.length === 0) push('end_node_missing', 'warning', 'Flow has no end node.');

  const validScreens = new Set(knownScreenIds);
  for (const node of nodes) {
    if (node.type === 'screen') {
      if (!node.screen_id) push('screen_node_unlinked', 'warning', `Screen node "${node.label}" is not linked to a screen.`, node.id);
      else if (validScreens.size > 0 && !validScreens.has(node.screen_id)) {
        push('screen_node_reference_invalid', 'error', `Screen node "${node.label}" references a missing screen.`, node.id);
      }
    }
  }

  const unreachable: string[] = [];
  if (starts.length > 0) {
    const visited = new Set<string>();
    const queue = starts.map((s) => s.id);
    for (const id of queue) visited.add(id);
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
    if (node.type === 'decision') {
      for (const edge of outs) {
        if (!edge.is_default && !edge.label.trim() && !(edge.condition ?? '').trim()) {
          push('decision_branch_unlabeled', 'warning', `Branch from "${node.label}" lacks a condition or label.`, node.id, edge.id);
        }
      }
    }
  }

  const state = new Map<string, number>();
  for (const node of nodes) state.set(node.id, 0);
  const dfs = (id: string): boolean => {
    state.set(id, 1);
    for (const edge of outgoing.get(id) ?? []) {
      const nextState = state.get(edge.target_node_id) ?? 0;
      if (nextState === 1) return true;
      if (nextState === 0 && dfs(edge.target_node_id)) return true;
    }
    state.set(id, 2);
    return false;
  };
  const cycleDetected = nodes.some((node) => (state.get(node.id) ?? 0) === 0 && dfs(node.id));
  if (cycleDetected) {
    push('flow_cycle_detected', 'warning', 'Flow contains a loop/cycle; confirm an exit path exists.');
  }

  const status = errors.length > 0 ? 'invalid' : warnings.length > 0 ? 'warning' : 'valid';
  return {
    status,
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
