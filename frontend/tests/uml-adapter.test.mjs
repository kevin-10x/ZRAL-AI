import test from 'node:test';
import assert from 'node:assert/strict';
import {
  addElement,
  addNestedItem,
  createRelationship,
  metadataWithPositions,
  positionsFromMetadata,
  removeElement,
  removeRelationship,
  toMermaid,
  toVisualModel,
  updateElement,
  updateNestedItem,
  validateLocally,
} from '../src/features/uml/diagramAdapter.ts';
import { createHistory, recordChange, redoChange, undoChange } from '../src/features/uml/diagramHistory.ts';

const fixtures = {
  use_case: { diagram_type: 'use_case', title: 'Use cases', description: 'Flows', actors: [{ id: 'ActorA', name: 'Customer' }], nodes: [{ id: 'UseA', label: 'Sign in', node_type: 'use_case' }], relationships: [], source_requirement_ids: ['req-1'], source_architecture_id: 'arch-1', vendor_metadata: { retained: true } },
  class: { diagram_type: 'class', title: 'Classes', description: 'Model', classes: [{ id: 'User', name: 'User', attributes: [{ name: 'email', type: 'string' }], methods: [] }], relationships: [], source_requirement_ids: ['req-1'], source_architecture_id: 'arch-1', vendor_metadata: { retained: true } },
  sequence: { diagram_type: 'sequence', title: 'Sequence', description: 'Calls', nodes: [{ id: 'Client', label: 'Client', node_type: 'participant' }, { id: 'API', label: 'API', node_type: 'participant' }], messages: [{ id: 'Call1', sequence: 1, source_id: 'Client', target_id: 'API', message: 'request' }], source_requirement_ids: ['req-1'], source_architecture_id: 'arch-1', vendor_metadata: { retained: true } },
  activity: { diagram_type: 'activity', title: 'Activity', description: 'Steps', activities: [{ id: 'Start', name: 'Begin', kind: 'start', next_ids: ['Do'] }, { id: 'Do', name: 'Work', kind: 'action', next_ids: [] }], decision_branches: [], source_requirement_ids: ['req-1'], source_architecture_id: 'arch-1', vendor_metadata: { retained: true } },
  component: { diagram_type: 'component', title: 'Components', description: 'Parts', components: [{ id: 'Web', name: 'Web', responsibility: 'UI', interface_ids: ['IWeb'] }], interfaces: [{ id: 'IWeb', name: 'Web API', operations: ['get()'] }], connections: [], source_requirement_ids: ['req-1'], source_architecture_id: 'arch-1', vendor_metadata: { retained: true } },
  deployment: { diagram_type: 'deployment', title: 'Deployment', description: 'Nodes', deployment_nodes: [{ id: 'Host', name: 'Host', node_type: 'device' }, { id: 'DB', name: 'Database', node_type: 'device' }], connections: [{ id: 'Link1', source_id: 'Host', target_id: 'DB', protocol: 'TLS', label: 'connects' }], source_requirement_ids: ['req-1'], source_architecture_id: 'arch-1', vendor_metadata: { retained: true } },
};

test('canonical UML records convert to type-specific visual models and Mermaid', () => {
  for (const [type, spec] of Object.entries(fixtures)) {
    const model = toVisualModel(type, spec);
    assert.ok(model.elements.length > 0, `${type} has visual elements`);
    assert.ok(toMermaid(type, spec), `${type} has Mermaid source`);
    assert.equal(spec.vendor_metadata.retained, true);
  }
  assert.equal(toVisualModel('sequence', fixtures.sequence).edges[0].y, 150);
});

test('positions persist separately while canonical data and unknown metadata remain intact', () => {
  const original = { vendor_metadata: { source: 'import' } };
  const updated = metadataWithPositions(original, { User: { x: 240, y: 120 } });
  assert.deepEqual(positionsFromMetadata(updated), { User: { x: 240, y: 120 } });
  assert.deepEqual(updated.vendor_metadata, original.vendor_metadata);
  assert.deepEqual(original, { vendor_metadata: { source: 'import' } });
});

test('supported nodes can be created, renamed, and removed without dropping unknown fields', () => {
  const added = addElement('use_case', fixtures.use_case, 'actor');
  const newActor = added.actors.at(-1);
  assert.equal(newActor.id, 'actor_1');
  const renamed = updateElement(added, newActor.id, 'name', 'Administrator');
  assert.equal(renamed.actors.at(-1).name, 'Administrator');
  assert.deepEqual(renamed.vendor_metadata, fixtures.use_case.vendor_metadata);
  assert.equal(removeElement('use_case', renamed, newActor.id).actors.length, 1);
});

test('supported relationships can be created and removed for all six diagram types', () => {
  const cases = [
    ['use_case', fixtures.use_case, 'ActorA', 'UseA'],
    ['class', { ...fixtures.class, classes: [{ id: 'ClassA', name: 'A', attributes: [], methods: [] }, { id: 'ClassB', name: 'B', attributes: [], methods: [] }] }, 'ClassA', 'ClassB'],
    ['sequence', fixtures.sequence, 'Client', 'API'],
    ['activity', fixtures.activity, 'Start', 'Do'],
    ['component', { ...fixtures.component, components: [{ ...fixtures.component.components[0], interface_ids: [] }] }, 'Web', 'IWeb'],
    ['deployment', fixtures.deployment, 'Host', 'DB'],
  ];
  for (const [type, spec, source, target] of cases) {
    const next = createRelationship(type, spec, source, target);
    const model = toVisualModel(type, next);
    assert.ok(model.edges.some((edge) => edge.sourceId === source && edge.targetId === target), `${type} edge created`);
    const edge = model.edges.find((item) => item.sourceId === source && item.targetId === target);
    const removed = removeRelationship(type, next, edge);
    assert.equal(toVisualModel(type, removed).edges.length, model.edges.length - 1, `${type} edge deleted`);
  }
});

test('class properties and nested attributes/methods are editable', () => {
  let spec = addNestedItem({ ...fixtures.class }, 'User', 'methods');
  spec = updateNestedItem(spec, 'User', 'attributes', 0, { type: 'email' });
  spec = updateNestedItem(spec, 'User', 'methods', 0, { name: 'save' });
  assert.equal(spec.classes[0].attributes[0].type, 'email');
  assert.equal(spec.classes[0].methods[0].name, 'save');
  assert.equal(toMermaid('class', spec).includes('save()'), true);
});

test('validation reports missing elements and duplicate identifiers', () => {
  assert.ok(validateLocally('class', { classes: [{ id: 'A' }, { id: 'A' }] }).some((error) => error.includes('Duplicate')));
  assert.ok(validateLocally('sequence', { nodes: [], messages: [] }).some((error) => error.includes('at least one message')));
});

test('editor history supports undo and redo and clears redo after a new edit', () => {
  const initial = createHistory({ name: 'Initial' });
  const edited = recordChange(initial, { name: 'Edited' });
  assert.deepEqual(undoChange(edited).present, { name: 'Initial' });
  const redone = redoChange(undoChange(edited));
  assert.deepEqual(redone.present, { name: 'Edited' });
  assert.equal(recordChange(undoChange(edited), { name: 'Another edit' }).future.length, 0);
});

test('canonical structured export data stays unchanged when generating Mermaid', () => {
  const source = structuredClone(fixtures.use_case);
  const mermaid = toMermaid('use_case', source);
  assert.match(mermaid, /Customer/);
  assert.deepEqual(source, fixtures.use_case);
  assert.equal(toMermaid('class', { classes: [{ id: 'Bad id', name: 'X' }] }), null);
  assert.match(toMermaid('component', fixtures.component), /IWeb/);
  assert.match(toMermaid('sequence', fixtures.sequence), /participant Client as "Client"/);
});
