import test from 'node:test';
import assert from 'node:assert/strict';
import {
  addComponent,
  addRegion,
  COMPONENT_LIBRARY,
  createEmptyScreenSpecification,
  duplicateComponent,
  isValidHexColor,
  moveComponent,
  moveRegion,
  normalizeSpecification,
  removeComponent,
  removeRegion,
  serializeSpecificationForApi,
  stepComponentInRegion,
  toComponentInlineStyle,
  toRegionInlineStyle,
  updateComponent,
  updateComponentStyle,
  updateRegionStyle,
  validateDesignerSpecification,
  VIEWPORT_PRESETS,
} from '../src/features/uiux/designerModel.ts';

test('component library exposes expected core visual builder components', () => {
  const keys = new Set(COMPONENT_LIBRARY.map((item) => item.key));
  for (const required of ['button', 'card', 'input', 'table', 'navigation_bar', 'image', 'text', 'header', 'modal']) {
    assert.equal(keys.has(required), true, `Missing component key: ${required}`);
  }
});

test('responsive viewport presets define desktop, tablet, and mobile dimensions', () => {
  assert.equal(VIEWPORT_PRESETS.desktop.width, 1280);
  assert.equal(VIEWPORT_PRESETS.tablet.width, 768);
  assert.equal(VIEWPORT_PRESETS.mobile.width, 390);
});

test('adding, reordering, moving across regions, duplicating, and removing components keeps references consistent', () => {
  let spec = createEmptyScreenSpecification('responsive_web');
  const headerId = spec.layout_regions[0].id;
  const mainId = spec.layout_regions[1].id;

  const addedBtn = addComponent(spec, 'button', mainId);
  spec = addedBtn.spec;
  const addedCard = addComponent(spec, 'card', mainId);
  spec = addedCard.spec;
  const addedNav = addComponent(spec, 'navigation_bar', headerId);
  spec = addedNav.spec;

  assert.deepEqual(spec.layout_regions[1].component_reference_ids, [addedBtn.componentId, addedCard.componentId]);
  assert.deepEqual(validateDesignerSpecification(spec), []);

  // Reorder inside main region
  spec = stepComponentInRegion(spec, addedCard.componentId, 'up');
  assert.deepEqual(spec.layout_regions[1].component_reference_ids, [addedCard.componentId, addedBtn.componentId]);

  // Move button to header at index 0
  spec = moveComponent(spec, addedBtn.componentId, headerId, 0);
  assert.deepEqual(spec.layout_regions[0].component_reference_ids, [addedBtn.componentId, addedNav.componentId]);
  assert.deepEqual(spec.layout_regions[1].component_reference_ids, [addedCard.componentId]);
  assert.equal(spec.component_references.find((c) => c.id === addedBtn.componentId).region_id, headerId);

  // Duplicate card
  const dup = duplicateComponent(spec, addedCard.componentId);
  spec = dup.spec;
  assert.ok(dup.componentId);
  assert.equal(spec.layout_regions[1].component_reference_ids.length, 2);

  // Attach cross-references before removing the button
  spec.interactions = [{
    id: 'click_btn',
    trigger: 'Click',
    action: 'Submit',
    outcome: 'Done',
    component_reference_id: addedBtn.componentId,
  }];
  spec.validation_behavior = [{
    id: 'val_btn',
    component_reference_id: addedBtn.componentId,
    condition: 'Required',
    message: 'Check fields',
    prevents_action: true,
  }];
  spec.application_states = [{
    id: 'state_loading',
    state: 'loading',
    description: 'Saving',
    component_reference_ids: [addedBtn.componentId],
  }];
  spec.accessibility.focus_order = [addedBtn.componentId, addedCard.componentId];

  spec = removeComponent(spec, addedBtn.componentId);
  assert.equal(spec.component_references.some((c) => c.id === addedBtn.componentId), false);
  assert.equal(spec.interactions[0].component_reference_id, null);
  assert.equal(spec.validation_behavior.length, 0);
  assert.deepEqual(spec.application_states[0].component_reference_ids, []);
  assert.deepEqual(spec.accessibility.focus_order, [addedCard.componentId]);
  assert.deepEqual(validateDesignerSpecification(spec), []);
});

test('region creation, reordering, styling, and removal preserve component data cleanly', () => {
  let spec = createEmptyScreenSpecification('web');
  const added = addRegion(spec, 'footer', 'Footer');
  spec = added.spec;
  const footerId = added.regionId;
  const withText = addComponent(spec, 'text', footerId);
  spec = withText.spec;

  spec = moveRegion(spec, footerId, 'up');
  assert.equal(spec.layout_regions[1].id, footerId);
  assert.equal(spec.layout_regions[1].order, 1);

  spec = updateRegionStyle(spec, footerId, {
    direction: 'grid',
    grid_columns: 3,
    gap_px: 16,
    background_color: '#F1F5F9',
  });
  const regionCss = toRegionInlineStyle(spec.layout_regions[1].style);
  assert.equal(regionCss.display, 'grid');
  assert.equal(regionCss.gridTemplateColumns, 'repeat(3, minmax(0, 1fr))');
  assert.equal(regionCss.backgroundColor, '#F1F5F9');

  spec = removeRegion(spec, footerId);
  const orphan = spec.component_references.find((c) => c.id === withText.componentId);
  assert.equal(orphan.region_id, null);
  assert.deepEqual(validateDesignerSpecification(spec), []);
});

test('component property and visual style updates validate hex colors and emit safe inline CSS', () => {
  let spec = createEmptyScreenSpecification('web');
  const added = addComponent(spec, 'button', spec.layout_regions[1].id);
  spec = added.spec;
  spec = updateComponent(spec, added.componentId, {
    properties: { label: 'Launch app', variant: 'primary', disabled: false },
  });
  spec = updateComponentStyle(spec, added.componentId, {
    background_color: '#4F46E5',
    text_color: '#FFFFFF',
    border_radius_px: 10,
    width_value: 200,
    width_unit: 'px',
    padding_x_px: 20,
    padding_y_px: 12,
    font_size_px: 15,
    font_weight: 600,
    text_align: 'center',
  });

  const css = toComponentInlineStyle(spec.component_references[0].properties.style);
  assert.equal(css.backgroundColor, '#4F46E5');
  assert.equal(css.color, '#FFFFFF');
  assert.equal(css.borderRadius, '10px');
  assert.equal(css.width, '200px');
  assert.equal(css.paddingLeft, '20px');
  assert.equal(css.fontWeight, 600);
  assert.equal(css.textAlign, 'center');

  // Unsafe color must never pass validation or render inline
  assert.equal(isValidHexColor('url(javascript:alert(1))'), false);
  const badSpec = updateComponentStyle(spec, added.componentId, { background_color: 'red' });
  assert.equal(validateDesignerSpecification(badSpec).length > 0, true);
  assert.equal(toComponentInlineStyle(badSpec.component_references[0].properties.style).backgroundColor, undefined);

  // Clearing style keys compacts object cleanly before API serialization
  const cleared = updateComponentStyle(spec, added.componentId, { background_color: null });
  const serialized = serializeSpecificationForApi(cleared);
  assert.equal(serialized.component_references[0].properties.style.background_color, undefined);
});

test('normalizeSpecification repairs inconsistent region_id and component_reference_ids', () => {
  const spec = createEmptyScreenSpecification('web');
  const mainId = spec.layout_regions[1].id;
  spec.component_references = [
    { id: 'comp_1', component_key: 'button', purpose: 'Action', region_id: mainId, properties: { design_token_ids: [] } },
    { id: 'comp_2', component_key: 'card', purpose: 'Info', region_id: 'nonexistent', properties: { design_token_ids: [] } },
  ];
  spec.layout_regions[1].component_reference_ids = ['ghost_id'];

  const normalized = normalizeSpecification(spec);
  assert.deepEqual(normalized.layout_regions[1].component_reference_ids, ['comp_1']);
  assert.equal(normalized.component_references[1].region_id, null);
  assert.deepEqual(validateDesignerSpecification(normalized), []);
});
