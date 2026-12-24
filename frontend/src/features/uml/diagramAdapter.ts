import type { DiagramType } from '../../services/api';

export type UMLType = Extract<DiagramType, 'use_case' | 'class' | 'sequence' | 'activity' | 'component' | 'deployment'>;
export type DiagramSpec = Record<string, unknown>;
export type Position = { x: number; y: number };
export type VisualElementKind = 'actor' | 'use_case' | 'class' | 'participant' | 'activity' | 'component' | 'interface' | 'deployment_node';
export type VisualElement = {
  id: string;
  kind: VisualElementKind;
  label: string;
  subtitle: string;
  x: number;
  y: number;
  width: number;
  height: number;
  record: Record<string, unknown>;
};
export type VisualEdge = {
  id: string;
  sourceId: string;
  targetId: string;
  label: string;
  kind: 'relationship' | 'message' | 'activity_flow' | 'connection' | 'interface';
  y?: number;
  record: Record<string, unknown>;
};
export type VisualModel = { elements: VisualElement[]; edges: VisualEdge[]; width: number; height: number };

const listFields = ['actors', 'nodes', 'classes', 'relationships', 'messages', 'activities', 'decision_branches', 'components', 'interfaces', 'deployment_nodes', 'connections'];

export function toVisualModel(type: UMLType, spec: DiagramSpec, storedPositions: Record<string, Position> = {}): VisualModel {
  const rawElements: { record: Record<string, unknown>; kind: VisualElementKind }[] = [];
  const append = (field: string, kind: VisualElementKind) => {
    for (const record of records(spec[field])) rawElements.push({ record, kind });
  };
  if (type === 'use_case') { append('actors', 'actor'); append('nodes', 'use_case'); }
  if (type === 'class') append('classes', 'class');
  if (type === 'sequence') append('nodes', 'participant');
  if (type === 'activity') append('activities', 'activity');
  if (type === 'component') { append('components', 'component'); append('interfaces', 'interface'); }
  if (type === 'deployment') append('deployment_nodes', 'deployment_node');

  const elements = rawElements.map(({ record, kind }, index): VisualElement => {
    const id = text(record.id);
    const column = type === 'sequence' ? index : index % Math.max(1, Math.ceil(Math.sqrt(rawElements.length)));
    const row = type === 'sequence' ? 0 : Math.floor(index / Math.max(1, Math.ceil(Math.sqrt(rawElements.length))));
    const defaultPosition = type === 'sequence' ? { x: 90 + index * 220, y: 48 } : { x: 60 + column * 220, y: 60 + row * 170 };
    const saved = storedPositions[id];
    const position = saved && Number.isFinite(saved.x) && Number.isFinite(saved.y) ? saved : defaultPosition;
    const label = text(record.name) || text(record.label) || id || 'Unnamed element';
    const subtitle = kind === 'class'
      ? `${records(record.attributes).length} attributes · ${records(record.methods).length} methods`
      : kind === 'component' ? text(record.responsibility) : kind === 'interface' ? `${stringList(record.operations).length} operations` : kind === 'activity' ? text(record.kind) : kind === 'deployment_node' ? text(record.node_type) : '';
    return { id, kind, label, subtitle, x: position.x, y: position.y, width: kind === 'class' ? 190 : kind === 'participant' ? 150 : 170, height: kind === 'class' ? 100 + records(record.attributes).length * 20 + records(record.methods).length * 20 : 74, record };
  }).filter((element) => element.id.length > 0);

  const byId = new Map(elements.map((element) => [element.id, element]));
  const edges: VisualEdge[] = [];
  const addEdges = (field: string, kind: VisualEdge['kind'], labelOf: (record: Record<string, unknown>) => string) => {
    for (const record of records(spec[field])) {
      const sourceId = text(record.source_id);
      const targetId = text(record.target_id);
      if (byId.has(sourceId) && byId.has(targetId)) edges.push({ id: text(record.id), sourceId, targetId, label: labelOf(record), kind, record });
    }
  };
  if (type === 'use_case' || type === 'class') addEdges('relationships', 'relationship', (record) => text(record.label) || text(record.relationship_type));
  if (type === 'sequence') {
    const messages = records(spec.messages).sort((a, b) => number(a.sequence) - number(b.sequence));
    messages.forEach((record, index) => {
      const sourceId = text(record.source_id);
      const targetId = text(record.target_id);
      if (byId.has(sourceId) && byId.has(targetId)) edges.push({ id: text(record.id), sourceId, targetId, label: text(record.message), kind: 'message', y: 150 + index * 68, record });
    });
  }
  if (type === 'activity') {
    const branches = records(spec.decision_branches);
    for (const record of records(spec.activities)) {
      for (const target of stringList(record.next_ids)) {
        const branch = branches.find((item) => text(item.decision_activity_id) === text(record.id) && text(item.target_activity_id) === target);
        if (byId.has(text(record.id)) && byId.has(target)) edges.push({ id: `${text(record.id)}->${target}`, sourceId: text(record.id), targetId: target, label: text(branch?.condition), kind: 'activity_flow', record: { source_id: text(record.id), target_id: target } });
      }
    }
  }
  if (type === 'component') {
    addEdges('connections', 'connection', (record) => text(record.label) || text(record.protocol));
    for (const component of records(spec.components)) {
      for (const interfaceId of stringList(component.interface_ids)) {
        if (byId.has(text(component.id)) && byId.has(interfaceId)) edges.push({ id: `${text(component.id)}::${interfaceId}`, sourceId: text(component.id), targetId: interfaceId, label: 'implements', kind: 'interface', record: { source_id: text(component.id), target_id: interfaceId } });
      }
    }
  }
  if (type === 'deployment') addEdges('connections', 'connection', (record) => text(record.label) || text(record.protocol));

  const width = Math.max(920, ...elements.map((element) => element.x + element.width + 80));
  const height = type === 'sequence'
    ? Math.max(430, ...edges.map((edge) => (edge.y || 0) + 100), ...elements.map((element) => element.y + 250))
    : Math.max(520, ...elements.map((element) => element.y + element.height + 80));
  return { elements, edges, width, height };
}

export function paletteFor(type: UMLType): { kind: string; label: string }[] {
  if (type === 'use_case') return [{ kind: 'actor', label: 'Actor' }, { kind: 'use_case', label: 'Use case' }];
  if (type === 'class') return [{ kind: 'class', label: 'Class' }];
  if (type === 'sequence') return [{ kind: 'participant', label: 'Participant' }];
  if (type === 'activity') return [{ kind: 'action', label: 'Action' }, { kind: 'decision', label: 'Decision' }, { kind: 'start', label: 'Initial node' }, { kind: 'end', label: 'Final node' }];
  if (type === 'component') return [{ kind: 'component', label: 'Component' }, { kind: 'interface', label: 'Interface' }];
  return [{ kind: 'deployment_node', label: 'Deployment node' }];
}

export function addElement(type: UMLType, spec: DiagramSpec, requestedKind: string): DiagramSpec {
  const definitions: Record<UMLType, Record<string, { field: string; value: (id: string, index: number) => Record<string, unknown> }>> = {
    use_case: {
      actor: { field: 'actors', value: (id, index) => ({ id, name: `Actor ${index}` }) },
      use_case: { field: 'nodes', value: (id, index) => ({ id, label: `Use case ${index}`, node_type: 'use_case' }) },
    },
    class: { class: { field: 'classes', value: (id, index) => ({ id, name: `Class ${index}`, attributes: [], methods: [] }) } },
    sequence: { participant: { field: 'nodes', value: (id, index) => ({ id, label: `Participant ${index}`, node_type: 'participant' }) } },
    activity: { action: { field: 'activities', value: (id, index) => ({ id, name: `Action ${index}`, kind: 'action', next_ids: [] }) }, decision: { field: 'activities', value: (id, index) => ({ id, name: `Decision ${index}`, kind: 'decision', next_ids: [] }) }, start: { field: 'activities', value: (id, index) => ({ id, name: `Start ${index}`, kind: 'start', next_ids: [] }) }, end: { field: 'activities', value: (id, index) => ({ id, name: `End ${index}`, kind: 'end', next_ids: [] }) } },
    component: { component: { field: 'components', value: (id, index) => ({ id, name: `Component ${index}`, responsibility: 'Describe this component.' , interface_ids: [] }) }, interface: { field: 'interfaces', value: (id, index) => ({ id, name: `Interface ${index}`, operations: [] }) } },
    deployment: { deployment_node: { field: 'deployment_nodes', value: (id, index) => ({ id, name: `Device ${index}`, node_type: 'device' }) } },
  };
  const definition = definitions[type][requestedKind];
  if (!definition) throw new Error(`Unsupported ${type} element: ${requestedKind}`);
  const existing = records(spec[definition.field]);
  const id = nextId(requestedKind, spec);
  const index = existing.length + 1;
  return { ...spec, [definition.field]: [...existing, definition.value(id, index)] };
}

export function removeElement(type: UMLType, spec: DiagramSpec, elementId: string): DiagramSpec {
  const fieldForType: Record<UMLType, string[]> = {
    use_case: ['actors', 'nodes'],
    class: ['classes'],
    sequence: ['nodes'],
    activity: ['activities'],
    component: ['components', 'interfaces'],
    deployment: ['deployment_nodes'],
  };
  const next = { ...spec };
  for (const field of fieldForType[type]) next[field] = records(spec[field]).filter((record) => text(record.id) !== elementId);
  if (type === 'use_case' || type === 'class') next.relationships = records(spec.relationships).filter((record) => text(record.source_id) !== elementId && text(record.target_id) !== elementId);
  if (type === 'sequence') next.messages = records(spec.messages).filter((record) => text(record.source_id) !== elementId && text(record.target_id) !== elementId);
  if (type === 'activity') {
    next.activities = records(next.activities).map((record) => ({ ...record, next_ids: stringList(record.next_ids).filter((id) => id !== elementId) }));
    next.decision_branches = records(spec.decision_branches).filter((record) => text(record.decision_activity_id) !== elementId && text(record.target_activity_id) !== elementId);
  }
  if (type === 'component') {
    next.components = records(next.components).map((record) => ({ ...record, interface_ids: stringList(record.interface_ids).filter((id) => id !== elementId) }));
    next.connections = records(spec.connections).filter((record) => text(record.source_id) !== elementId && text(record.target_id) !== elementId);
  }
  if (type === 'deployment') next.connections = records(spec.connections).filter((record) => text(record.source_id) !== elementId && text(record.target_id) !== elementId);
  return next;
}

export function updateElement(spec: DiagramSpec, elementId: string, field: string, value: unknown): DiagramSpec {
  const next = { ...spec };
  for (const key of listFields) {
    const current = records(spec[key]);
    if (current.some((record) => text(record.id) === elementId)) {
      next[key] = current.map((record) => text(record.id) === elementId ? { ...record, [field]: value } : record);
      break;
    }
  }
  return next;
}

export function updateNestedItem(spec: DiagramSpec, elementId: string, field: 'attributes' | 'methods' | 'operations', index: number, patch: Record<string, unknown> | null): DiagramSpec {
  for (const key of listFields) {
    const current = records(spec[key]);
    const target = current.find((record) => text(record.id) === elementId);
    if (!target) continue;
    if (field === 'operations') {
      const operations = Array.isArray(target.operations) ? target.operations.filter((item): item is string => typeof item === 'string') : [];
      const updatedOperations = patch === null
        ? operations.filter((_, itemIndex) => itemIndex !== index)
        : operations.map((item, itemIndex) => itemIndex === index ? `${text(patch.name).replace(/\(\)$/, '')}()` : item);
      return { ...spec, [key]: current.map((record) => text(record.id) === elementId ? { ...record, operations: updatedOperations } : record) };
    }
    const items = records(target[field]);
    const updated = patch === null ? items.filter((_, itemIndex) => itemIndex !== index) : items.map((item, itemIndex) => itemIndex === index ? { ...item, ...patch } : item);
    return { ...spec, [key]: current.map((record) => text(record.id) === elementId ? { ...record, [field]: updated } : record) };
  }
  return spec;
}

export function addNestedItem(spec: DiagramSpec, elementId: string, field: 'attributes' | 'methods' | 'operations'): DiagramSpec {
  for (const key of listFields) {
    const current = records(spec[key]);
    if (!current.some((record) => text(record.id) === elementId)) continue;
    return { ...spec, [key]: current.map((record) => text(record.id) === elementId ? { ...record, [field]: field === 'operations' ? [...stringList(record.operations), 'operation()'] : [...records(record[field]), field === 'attributes' ? { name: 'attribute', type: 'string' } : { name: 'operation', parameters: [] }] } : record) };
  }
  return spec;
}

export function createRelationship(type: UMLType, spec: DiagramSpec, sourceId: string, targetId: string): DiagramSpec {
  if (!sourceId || !targetId || sourceId === targetId) throw new Error('Choose two different elements for a relationship.');
  if (type === 'use_case' || type === 'class') {
    const field = 'relationships';
    const next = nextId('Relationship', spec);
    return { ...spec, [field]: [...records(spec[field]), { id: next, source_id: sourceId, target_id: targetId, relationship_type: 'association', label: '' }] };
  }
  if (type === 'sequence') {
    const messages = records(spec.messages);
    return { ...spec, messages: [...messages, { id: nextId('Message', spec), sequence: Math.max(0, ...messages.map((item) => number(item.sequence))) + 1, source_id: sourceId, target_id: targetId, message: 'New message' }] };
  }
  if (type === 'activity') {
    const activities = records(spec.activities);
    const source = activities.find((item) => text(item.id) === sourceId);
    const nextIds = stringList(source?.next_ids);
    const nextActivities = activities.map((item) => text(item.id) === sourceId ? { ...item, next_ids: nextIds.includes(targetId) ? nextIds : [...nextIds, targetId] } : item);
    const branches = records(spec.decision_branches);
    const next: DiagramSpec = { ...spec, activities: nextActivities };
    if (source?.kind === 'decision') next.decision_branches = [...branches, { id: nextId('Branch', spec), decision_activity_id: sourceId, condition: 'condition', target_activity_id: targetId }];
    return next;
  }
  if (type === 'component' && records(spec.interfaces).some((item) => text(item.id) === targetId)) {
    return { ...spec, components: records(spec.components).map((item) => text(item.id) === sourceId ? { ...item, interface_ids: [...stringList(item.interface_ids), targetId] } : item) };
  }
  const connections = records(spec.connections);
  return { ...spec, connections: [...connections, { id: nextId('Connection', spec), source_id: sourceId, target_id: targetId, protocol: '', label: '' }] };
}

export function removeRelationship(type: UMLType, spec: DiagramSpec, edge: VisualEdge): DiagramSpec {
  if (type === 'activity') {
    return {
      ...spec,
      activities: records(spec.activities).map((item) => text(item.id) === edge.sourceId ? { ...item, next_ids: stringList(item.next_ids).filter((id) => id !== edge.targetId) } : item),
      decision_branches: records(spec.decision_branches).filter((item) => text(item.decision_activity_id) !== edge.sourceId || text(item.target_activity_id) !== edge.targetId),
    };
  }
  if (edge.kind === 'interface') return { ...spec, components: records(spec.components).map((item) => text(item.id) === edge.sourceId ? { ...item, interface_ids: stringList(item.interface_ids).filter((id) => id !== edge.targetId) } : item) };
  const field = type === 'use_case' || type === 'class' ? 'relationships' : type === 'sequence' ? 'messages' : 'connections';
  return { ...spec, [field]: records(spec[field]).filter((record) => text(record.id) !== edge.id) };
}

export function updateRelationship(spec: DiagramSpec, edge: VisualEdge, field: string, value: unknown): DiagramSpec {
  if (edge.kind === 'activity_flow' && field === 'condition') {
    const branches = records(spec.decision_branches);
    const branch = branches.find((item) => text(item.decision_activity_id) === edge.sourceId && text(item.target_activity_id) === edge.targetId);
    if (!branch) return spec;
    return { ...spec, decision_branches: branches.map((item) => item === branch ? { ...item, condition: value } : item) };
  }
  const collection = edge.kind === 'relationship' ? 'relationships' : edge.kind === 'message' ? 'messages' : edge.kind === 'connection' ? 'connections' : '';
  if (!collection) return spec;
  return { ...spec, [collection]: records(spec[collection]).map((record) => text(record.id) === edge.id ? { ...record, [field]: value } : record) };
}

export function validateLocally(type: UMLType, spec: DiagramSpec): string[] {
  const errors: string[] = [];
  const allRecords = listFields.flatMap((field) => records(spec[field]));
  const allIds = allRecords.map((record) => text(record.id)).filter(Boolean);
  const duplicates = [...new Set(allIds.filter((id, index) => allIds.indexOf(id) !== index))];
  if (duplicates.length) errors.push(`Duplicate identifiers: ${duplicates.join(', ')}`);
  const invalidIdentifiers = [...new Set(allRecords.map((record) => text(record.id)).filter((id) => !/^[A-Za-z][A-Za-z0-9_]*$/.test(id)))];
  if (invalidIdentifiers.length) errors.push(`Invalid identifiers: ${invalidIdentifiers.join(', ')}`);
  const maximums: Record<string, number> = { actors: 100, nodes: 500, classes: 200, relationships: 500, messages: 500, activities: 500, decision_branches: 200, components: 200, interfaces: 200, deployment_nodes: 200, connections: 500 };
  for (const [field, maximum] of Object.entries(maximums)) if (records(spec[field]).length > maximum) errors.push(`${field} cannot contain more than ${maximum} items.`);
  for (const record of allRecords) if (text(record.id).length > 100) errors.push(`Identifier '${text(record.id)}' exceeds 100 characters.`);
  const checkText = (value: unknown, label: string, maximum: number, required = false) => {
    const content = text(value);
    if (required && !content.trim()) errors.push(`${label} cannot be empty.`);
    if (content.length > maximum) errors.push(`${label} cannot exceed ${maximum} characters.`);
  };
  checkText(spec.title, 'Diagram title', 200, true);
  checkText(spec.description, 'Diagram description', 10000, true);
  checkText(spec.source_architecture_id, 'Source architecture ID', 100, true);
  for (const actor of records(spec.actors)) checkText(actor.name, `Actor '${text(actor.id)}' name`, 200, true);
  for (const node of records(spec.nodes)) { checkText(node.label, `Node '${text(node.id)}' label`, 300, true); checkText(node.node_type, `Node '${text(node.id)}' type`, 100, true); }
  for (const item of records(spec.classes)) {
    checkText(item.name, `Class '${text(item.id)}' name`, 200, true);
    for (const [index, attribute] of records(item.attributes).entries()) { checkText(attribute.name, `Attribute ${index + 1} name`, 200, true); checkText(attribute.type, `Attribute ${index + 1} type`, 200, true); checkText(attribute.visibility, `Attribute ${index + 1} visibility`, 20); }
    for (const [index, method] of records(item.methods).entries()) { checkText(method.name, `Method ${index + 1} name`, 200, true); checkText(method.return_type, `Method ${index + 1} return type`, 200); checkText(method.visibility, `Method ${index + 1} visibility`, 20); if (stringList(method.parameters).length > 30) errors.push(`Method ${index + 1} cannot have more than 30 parameters.`); }
  }
  for (const relation of records(spec.relationships)) { checkText(relation.relationship_type, `Relationship '${text(relation.id)}' type`, 100, true); checkText(relation.label, `Relationship '${text(relation.id)}' label`, 300); }
  for (const message of records(spec.messages)) { checkText(message.message, `Message '${text(message.id)}'`, 1000, true); if (number(message.sequence) < 1) errors.push(`Message '${text(message.id)}' must have a sequence number of at least 1.`); }
  for (const activity of records(spec.activities)) { checkText(activity.name, `Activity '${text(activity.id)}' name`, 300, true); if (!['start', 'action', 'decision', 'end'].includes(text(activity.kind))) errors.push(`Activity '${text(activity.id)}' has an unsupported kind.`); }
  for (const component of records(spec.components)) { checkText(component.name, `Component '${text(component.id)}' name`, 200, true); checkText(component.responsibility, `Component '${text(component.id)}' responsibility`, 2000, true); if (stringList(component.interface_ids).length > 50) errors.push(`Component '${text(component.id)}' cannot have more than 50 interfaces.`); }
  for (const item of records(spec.interfaces)) { checkText(item.name, `Interface '${text(item.id)}' name`, 200, true); if (stringList(item.operations).length > 100) errors.push(`Interface '${text(item.id)}' cannot have more than 100 operations.`); }
  for (const item of records(spec.deployment_nodes)) { checkText(item.name, `Deployment node '${text(item.id)}' name`, 200, true); checkText(item.node_type, `Deployment node '${text(item.id)}' type`, 100, true); }
  for (const connection of records(spec.connections)) { checkText(connection.protocol, `Connection '${text(connection.id)}' protocol`, 200); checkText(connection.label, `Connection '${text(connection.id)}' label`, 300); }
  for (const field of ['relationships', 'messages', 'connections']) {
    for (const edge of records(spec[field])) {
      for (const endpoint of [text(edge.source_id), text(edge.target_id)]) if (!allIds.includes(endpoint)) errors.push(`${field} '${text(edge.id)}' references missing element '${endpoint}'`);
    }
    for (const activity of records(spec.activities)) {
      for (const target of stringList(activity.next_ids)) if (!allIds.includes(target)) errors.push(`activity '${text(activity.id)}' references missing element '${target}'`);
    }
    for (const branch of records(spec.decision_branches)) {
      for (const endpoint of [text(branch.decision_activity_id), text(branch.target_activity_id)]) if (!allIds.includes(endpoint)) errors.push(`decision branch '${text(branch.id)}' references missing element '${endpoint}'`);
    }
    for (const component of records(spec.components)) {
      for (const target of stringList(component.interface_ids)) if (!records(spec.interfaces).some((item) => text(item.id) === target)) errors.push(`component '${text(component.id)}' references missing interface '${target}'`);
    }
  }
  if (type === 'use_case' && (!records(spec.actors).length || !records(spec.nodes).length)) errors.push('Use case diagrams require at least one actor and one use-case node.');
  if (type === 'class' && !records(spec.classes).length) errors.push('Class diagrams require at least one class.');
  if (type === 'sequence' && !records(spec.messages).length) errors.push('Sequence diagrams require at least one message.');
  if (type === 'activity' && !records(spec.activities).length) errors.push('Activity diagrams require at least one activity.');
  if (type === 'component' && !records(spec.components).length) errors.push('Component diagrams require at least one component.');
  if (type === 'deployment' && !records(spec.deployment_nodes).length) errors.push('Deployment diagrams require at least one deployment node.');
  return errors;
}

export function toMermaid(type: UMLType, spec: DiagramSpec): string | null {
  const safeId = /^[A-Za-z][A-Za-z0-9_]*$/;
  const ids = listFields.flatMap((field) => records(spec[field]).map((record) => text(record.id)));
  if (ids.some((id) => !safeId.test(id)) || validateLocally(type, spec).some((error) => error.startsWith('Duplicate identifiers'))) return null;
  const label = (value: string) => value.replace(/[\r\n]+/g, ' ').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/\[/g, '(').replace(/\]/g, ')').replace(/\{/g, '(').replace(/\}/g, ')').replace(/\|/g, '/');
  if (type === 'use_case') return ['flowchart LR', ...records(spec.actors).map((item) => `    ${text(item.id)}((${label(text(item.name))}))`), ...records(spec.nodes).map((item) => `    ${text(item.id)}[${label(text(item.label))}]`), ...records(spec.relationships).map((item) => `    ${text(item.source_id)} -->|${label(text(item.label) || text(item.relationship_type))}| ${text(item.target_id)}`)].join('\n');
  if (type === 'class') return ['classDiagram', ...records(spec.classes).flatMap((item) => [`    class ${text(item.id)} {`, ...records(item.attributes).map((attribute) => `        ${label(text(attribute.type))} ${label(text(attribute.name))}`), ...records(item.methods).map((method) => `        ${label(text(method.name))}()`), '    }']), ...records(spec.relationships).map((item) => `    ${text(item.source_id)} --> ${text(item.target_id)}`)].join('\n');
  if (type === 'sequence') return ['sequenceDiagram', ...records(spec.nodes).map((item) => `    participant ${text(item.id)} as "${label(text(item.label) || text(item.id))}"`), ...records(spec.messages).sort((a, b) => number(a.sequence) - number(b.sequence)).map((item) => `    ${text(item.source_id)}->>${text(item.target_id)}: ${label(text(item.message))}`)].join('\n');
  if (type === 'activity') return ['flowchart TD', ...records(spec.activities).flatMap((item) => [`    ${text(item.id)}${item.kind === 'decision' ? '{' : '['}${label(text(item.name))}${item.kind === 'decision' ? '}' : ']'}`, ...stringList(item.next_ids).map((target) => {
    const branch = records(spec.decision_branches).find((candidate) => text(candidate.decision_activity_id) === text(item.id) && text(candidate.target_activity_id) === target);
    return `    ${text(item.id)} -->${branch?.condition ? `|${label(text(branch.condition))}|` : ''} ${target}`;
  })])].join('\n');
  if (type === 'component') return ['flowchart LR', ...records(spec.components).map((item) => `    ${text(item.id)}[${label(text(item.name))}]`), ...records(spec.interfaces).map((item) => `    ${text(item.id)}(("${label(text(item.name))}"))`), ...records(spec.components).flatMap((item) => stringList(item.interface_ids).map((target) => `    ${text(item.id)} --> ${target}`)), ...records(spec.connections).map((item) => `    ${text(item.source_id)} -->|${label(text(item.label) || text(item.protocol))}| ${text(item.target_id)}`)].join('\n');
  return ['flowchart LR', ...records(spec.deployment_nodes).map((item) => `    ${text(item.id)}[[${label(text(item.name))}]]`), ...records(spec.connections).map((item) => `    ${text(item.source_id)} -->|${label(text(item.label) || text(item.protocol))}| ${text(item.target_id)}`)].join('\n');
}

export function positionsFromMetadata(metadata: unknown): Record<string, Position> {
  const root = object(metadata);
  const positions = object(root.uml_editor_positions);
  const result: Record<string, Position> = {};
  for (const [id, value] of Object.entries(positions)) {
    const position = object(value);
    if (Number.isFinite(position.x) && Number.isFinite(position.y)) result[id] = { x: Number(position.x), y: Number(position.y) };
  }
  return result;
}

export function metadataWithPositions(metadata: unknown, positions: Record<string, Position>): Record<string, unknown> {
  return { ...object(metadata), uml_editor_positions: positions };
}

export function object(value: unknown): Record<string, unknown> { return value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : {}; }
export function records(value: unknown): Record<string, unknown>[] { return Array.isArray(value) ? value.filter((item): item is Record<string, unknown> => Boolean(item) && typeof item === 'object' && !Array.isArray(item)) : []; }
export function text(value: unknown): string { return typeof value === 'string' ? value : ''; }
export function number(value: unknown): number { return typeof value === 'number' && Number.isFinite(value) ? value : 0; }
export function stringList(value: unknown): string[] { return Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : []; }
export function cloneSpec(value: DiagramSpec): DiagramSpec { return structuredClone(value); }

function nextId(prefix: string, spec: DiagramSpec): string {
  const identifiers = new Set(listFields.flatMap((field) => records(spec[field]).map((record) => text(record.id))));
  for (let index = 1; index < 10000; index += 1) {
    const candidate = `${prefix.replace(/[^A-Za-z0-9_]/g, '')}_${index}`;
    if (!identifiers.has(candidate)) return candidate;
  }
  throw new Error('Unable to allocate a unique UML identifier.');
}
