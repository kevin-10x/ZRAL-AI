import test from 'node:test';
import assert from 'node:assert/strict';
import {
  addFlowEdge,
  addFlowNode,
  createStarterFlowSpecification,
  importScreensIntoFlow,
  removeFlowEdge,
  removeFlowNode,
  updateFlowEdge,
  updateFlowNode,
  validateFlowClient,
} from '../src/features/uiux/flowModel.ts';

test('starter flow passes client validation with start, screen, and end nodes', () => {
  const spec = createStarterFlowSpecification();
  const result = validateFlowClient(spec);
  assert.equal(result.summary.node_count, 3);
  assert.equal(result.summary.edge_count, 2);
  assert.equal(result.errors.length, 0);
  // Unlinked screen node yields a single warning
  assert.ok(result.findings.some((f) => f.rule_id === 'screen_node_unlinked'));
});

test('node and edge CRUD keeps flow graph consistent', () => {
  let spec = createStarterFlowSpecification();
  const decision = addFlowNode(spec, 'decision', { x: 260, y: 260 });
  spec = decision.spec;
  assert.equal(spec.nodes.length, 4);

  const edge = addFlowEdge(spec, 'screen_1', decision.nodeId, { label: 'Check' });
  spec = edge.spec;
  assert.ok(edge.edgeId);
  assert.equal(spec.edges.length, 3);

  spec = updateFlowNode(spec, decision.nodeId, { label: 'Has access?' });
  assert.equal(spec.nodes.find((n) => n.id === decision.nodeId)?.label, 'Has access?');

  spec = updateFlowEdge(spec, edge.edgeId, { condition: 'role === admin' });
  assert.equal(spec.edges.find((e) => e.id === edge.edgeId)?.condition, 'role === admin');

  spec = removeFlowEdge(spec, edge.edgeId);
  assert.equal(spec.edges.length, 2);

  spec = addFlowEdge(spec, 'screen_1', decision.nodeId, { label: 'Check' }).spec;
  spec = removeFlowNode(spec, decision.nodeId);
  assert.equal(spec.nodes.length, 3);
  assert.equal(spec.edges.length, 2);
});

test('client validation detects unreachable nodes, dead ends, incomplete decisions, and cycles', () => {
  const spec = {
    persona: null,
    goal: null,
    entry_notes: null,
    nodes: [
      { id: 's', type: 'start', label: 'Start', position: { x: 0, y: 0 }, allowed_roles: [] },
      { id: 'd', type: 'decision', label: 'Branch', position: { x: 200, y: 0 }, allowed_roles: [] },
      { id: 'orphan', type: 'action', label: 'Orphan', position: { x: 400, y: 200 }, allowed_roles: [] },
    ],
    edges: [
      { id: 'e1', source_node_id: 's', target_node_id: 'd', label: 'Go', is_default: false, allowed_roles: [] },
      { id: 'e2', source_node_id: 'd', target_node_id: 's', label: '', is_default: false, allowed_roles: [] },
    ],
    source_requirement_ids: [],
    assumptions: [],
  };
  const result = validateFlowClient(spec);
  const rules = new Set(result.findings.map((f) => f.rule_id));
  assert.ok(rules.has('end_node_missing'));
  assert.ok(rules.has('unreachable_node'));
  assert.ok(rules.has('dead_end_node'));
  assert.ok(rules.has('decision_branching_incomplete'));
  assert.ok(rules.has('decision_branch_unlabeled'));
  assert.ok(rules.has('flow_cycle_detected'));
  assert.equal(result.summary.cycle_detected, true);
});

test('importScreensIntoFlow creates linked screen nodes and preserves navigation edges', () => {
  const screens = [
    {
      id: 'scr-1',
      project_id: 'p1',
      architecture_id: null,
      name: 'Login',
      description: 'Auth page',
      screen_type: 'auth',
      platform: 'responsive_web',
      specification: {
        metadata: { screen_type: 'auth', platform: 'responsive_web' },
        viewport: { width: 1280, height: 800, unit: 'px', orientation: 'any' },
        source_requirement_ids: ['req-1'],
        navigation_references: [
          { id: 'nav-1', target_screen_id: 'scr-2', label: 'Sign in', trigger: 'Submit', condition: 'valid', allowed_user_roles: ['user'] },
        ],
      },
      version: 1,
      status: 'draft',
      created_by: 'u1',
      agent_run_id: null,
      reviewed_by: null,
      review_comments: null,
      approved_at: null,
      rejected_at: null,
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
    },
    {
      id: 'scr-2',
      project_id: 'p1',
      architecture_id: null,
      name: 'Dashboard',
      description: 'Home',
      screen_type: 'dashboard',
      platform: 'responsive_web',
      specification: {
        metadata: { screen_type: 'dashboard', platform: 'responsive_web' },
        viewport: { width: 1280, height: 800, unit: 'px', orientation: 'any' },
        source_requirement_ids: ['req-2'],
        navigation_references: [],
      },
      version: 1,
      status: 'draft',
      created_by: 'u1',
      agent_run_id: null,
      reviewed_by: null,
      review_comments: null,
      approved_at: null,
      rejected_at: null,
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
    },
  ];

  const imported = importScreensIntoFlow(screens);
  assert.equal(imported.nodes.length, 3); // start + 2 screens
  assert.equal(imported.edges.length, 2); // start->login, login->dashboard
  assert.deepEqual(imported.source_requirement_ids, ['req-1', 'req-2']);
  assert.equal(imported.edges.find((e) => e.label === 'Sign in')?.condition, 'valid');
});
