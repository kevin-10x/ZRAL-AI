import type {
  ComponentVisualStyle,
  DimensionUnit,
  RegionVisualStyle,
  ScreenComponentProperties,
  ScreenDesignSpecification,
  ScreenPlatform,
} from '../../services/api';

export type PreviewViewportMode = 'desktop' | 'tablet' | 'mobile';

export const VIEWPORT_PRESETS: Record<PreviewViewportMode, { label: string; width: number; height: number; unit: 'px' }> = {
  desktop: { label: 'Desktop', width: 1280, height: 800, unit: 'px' },
  tablet: { label: 'Tablet', width: 768, height: 1024, unit: 'px' },
  mobile: { label: 'Mobile', width: 390, height: 844, unit: 'px' },
};

export type RegionType = 'header' | 'navigation' | 'main' | 'sidebar' | 'footer' | 'modal' | 'custom';
export type ComponentCategory = 'Layout' | 'Content' | 'Actions & Forms' | 'Feedback & Overlays';

export type ComponentPaletteItem = {
  key: string;
  label: string;
  category: ComponentCategory;
  description: string;
  defaultPurpose: string;
  defaultProperties: Partial<ScreenComponentProperties>;
  supportedProperties: (keyof ScreenComponentProperties)[];
};

export const COMPONENT_LIBRARY: ComponentPaletteItem[] = [
  {
    key: 'navigation_bar',
    label: 'Navigation bar',
    category: 'Layout',
    description: 'Primary horizontal navigation header',
    defaultPurpose: 'Navigate between primary application sections',
    defaultProperties: { title: 'App Name', text: 'Home · Projects · Reports · Settings', variant: 'primary' },
    supportedProperties: ['label', 'title', 'text', 'variant'],
  },
  {
    key: 'sidebar',
    label: 'Sidebar',
    category: 'Layout',
    description: 'Vertical side navigation rail',
    defaultPurpose: 'Provide persistent secondary navigation',
    defaultProperties: { title: 'Workspace', text: 'Overview\nScreens\nFlows\nSettings', variant: 'secondary' },
    supportedProperties: ['label', 'title', 'text', 'variant'],
  },
  {
    key: 'header',
    label: 'Header',
    category: 'Layout',
    description: 'Section or page title banner',
    defaultPurpose: 'Introduce the current screen and primary context',
    defaultProperties: { title: 'Headline section', text: 'Concise supporting subtitle for this view.', variant: 'primary' },
    supportedProperties: ['label', 'title', 'text', 'variant'],
  },
  {
    key: 'tabs',
    label: 'Tabs',
    category: 'Layout',
    description: 'Switch between related views',
    defaultPurpose: 'Organize content into switchable tabs',
    defaultProperties: { label: 'Overview, Details, Activity' },
    supportedProperties: ['label'],
  },
  {
    key: 'breadcrumbs',
    label: 'Breadcrumbs',
    category: 'Layout',
    description: 'Hierarchical location trail',
    defaultPurpose: 'Show current page position in navigation hierarchy',
    defaultProperties: { label: 'Home / Projects / Screen' },
    supportedProperties: ['label'],
  },
  {
    key: 'text',
    label: 'Text block',
    category: 'Content',
    description: 'Heading or body copy block',
    defaultPurpose: 'Display readable instructional or marketing copy',
    defaultProperties: { title: 'Section heading', text: 'Add descriptive body copy to guide users through this screen.', variant: 'info' },
    supportedProperties: ['label', 'title', 'text', 'variant'],
  },
  {
    key: 'card',
    label: 'Card',
    category: 'Content',
    description: 'Grouped content container',
    defaultPurpose: 'Highlight a summary item, metric, or feature',
    defaultProperties: { title: 'Card title', text: 'Short supporting details or summary metric.', variant: 'outlined' },
    supportedProperties: ['title', 'text', 'variant'],
  },
  {
    key: 'image',
    label: 'Image',
    category: 'Content',
    description: 'Media placeholder frame',
    defaultPurpose: 'Reserve space for visual media or illustration',
    defaultProperties: { title: 'Visual asset', label: 'Descriptive alt text', placeholder: '16:9 media frame' },
    supportedProperties: ['label', 'title', 'text', 'placeholder'],
  },
  {
    key: 'table',
    label: 'Table',
    category: 'Content',
    description: 'Structured tabular data view',
    defaultPurpose: 'Display and interact with records in rows and columns',
    defaultProperties: { title: 'Records table', sortable: true, filterable: true, searchable: true, page_size: 10 },
    supportedProperties: ['title', 'sortable', 'filterable', 'searchable', 'page_size'],
  },
  {
    key: 'chart',
    label: 'Chart',
    category: 'Content',
    description: 'Data visualization placeholder',
    defaultPurpose: 'Visualize key trends and comparisons',
    defaultProperties: { title: 'Performance trend', chart_type: 'bar' },
    supportedProperties: ['title', 'chart_type'],
  },
  {
    key: 'empty_state',
    label: 'Empty state',
    category: 'Content',
    description: 'Guidance when no items exist',
    defaultPurpose: 'Explain why no data is shown and suggest a next step',
    defaultProperties: { title: 'No items yet', text: 'Create your first item to see it appear here.' },
    supportedProperties: ['title', 'text'],
  },
  {
    key: 'button',
    label: 'Button',
    category: 'Actions & Forms',
    description: 'Clickable call-to-action button',
    defaultPurpose: 'Trigger a primary or secondary user action',
    defaultProperties: { label: 'Get started', variant: 'primary', disabled: false },
    supportedProperties: ['label', 'text', 'variant', 'disabled'],
  },
  {
    key: 'input',
    label: 'Input',
    category: 'Actions & Forms',
    description: 'Single-line form input field',
    defaultPurpose: 'Capture structured text input from the user',
    defaultProperties: { label: 'Email address', placeholder: 'name@example.com', required: true, disabled: false, read_only: false },
    supportedProperties: ['label', 'placeholder', 'required', 'disabled', 'read_only'],
  },
  {
    key: 'form',
    label: 'Form',
    category: 'Actions & Forms',
    description: 'Grouped form container',
    defaultPurpose: 'Collect and submit related user inputs',
    defaultProperties: { title: 'Contact details' },
    supportedProperties: ['title'],
  },
  {
    key: 'search',
    label: 'Search',
    category: 'Actions & Forms',
    description: 'Search input bar',
    defaultPurpose: 'Filter visible records by keyword',
    defaultProperties: { label: 'Search', placeholder: 'Search records...', searchable: true },
    supportedProperties: ['label', 'placeholder', 'searchable'],
  },
  {
    key: 'filters',
    label: 'Filters',
    category: 'Actions & Forms',
    description: 'Filter chip or dropdown strip',
    defaultPurpose: 'Narrow displayed content by attributes',
    defaultProperties: { label: 'Status, Date, Category' },
    supportedProperties: ['label'],
  },
  {
    key: 'pagination',
    label: 'Pagination',
    category: 'Actions & Forms',
    description: 'Paged list navigation controls',
    defaultPurpose: 'Step through multi-page result sets',
    defaultProperties: { page_size: 20 },
    supportedProperties: ['page_size'],
  },
  {
    key: 'alert',
    label: 'Alert',
    category: 'Feedback & Overlays',
    description: 'Inline contextual message',
    defaultPurpose: 'Communicate important status or warnings',
    defaultProperties: { title: 'Heads up', text: 'Review changes before publishing.', variant: 'warning' },
    supportedProperties: ['title', 'text', 'variant'],
  },
  {
    key: 'notification',
    label: 'Notification',
    category: 'Feedback & Overlays',
    description: 'Toast or status banner',
    defaultPurpose: 'Confirm completed actions or updates',
    defaultProperties: { title: 'Saved', text: 'Your changes have been saved.', variant: 'success' },
    supportedProperties: ['title', 'text', 'variant'],
  },
  {
    key: 'dialog',
    label: 'Dialog',
    category: 'Feedback & Overlays',
    description: 'Focused confirmation prompt',
    defaultPurpose: 'Confirm a high-impact user decision',
    defaultProperties: { title: 'Confirm action', text: 'Are you sure you want to continue?', variant: 'outlined' },
    supportedProperties: ['title', 'text', 'variant'],
  },
  {
    key: 'modal',
    label: 'Modal',
    category: 'Feedback & Overlays',
    description: 'Overlay content panel',
    defaultPurpose: 'Present a focused task without leaving the screen',
    defaultProperties: { title: 'Edit details', text: 'Update fields and save your changes.', variant: 'filled' },
    supportedProperties: ['title', 'text', 'variant'],
  },
  {
    key: 'loading_indicator',
    label: 'Loading indicator',
    category: 'Feedback & Overlays',
    description: 'Progress spinner or status',
    defaultPurpose: 'Indicate asynchronous data loading',
    defaultProperties: { text: 'Loading content...' },
    supportedProperties: ['text'],
  },
];

export const COMPONENT_CATEGORIES: ComponentCategory[] = [
  'Layout',
  'Content',
  'Actions & Forms',
  'Feedback & Overlays',
];

export function paletteItemFor(componentKey: string): ComponentPaletteItem | undefined {
  return COMPONENT_LIBRARY.find((item) => item.key === componentKey);
}

export function isValidHexColor(value: string): boolean {
  return /^#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?$/.test(value);
}

function cloneSpec(spec: ScreenDesignSpecification): ScreenDesignSpecification {
  return {
    ...spec,
    metadata: { ...spec.metadata },
    viewport: { ...spec.viewport },
    user_roles: (spec.user_roles ?? []).map((role) => ({
      ...role,
      goals: [...role.goals],
      information_needs: [...role.information_needs],
      available_actions: [...role.available_actions],
    })),
    source_requirement_ids: [...(spec.source_requirement_ids ?? [])],
    layout_regions: (spec.layout_regions ?? []).map((region) => ({
      ...region,
      component_reference_ids: [...(region.component_reference_ids ?? [])],
      style: region.style ? { ...region.style } : undefined,
    })),
    component_references: (spec.component_references ?? []).map((component) => ({
      ...component,
      properties: {
        design_token_ids: [...(component.properties?.design_token_ids ?? [])],
        ...component.properties,
        style: component.properties?.style ? { ...component.properties.style } : undefined,
      },
    })),
    content_descriptions: (spec.content_descriptions ?? []).map((item) => ({ ...item })),
    interactions: (spec.interactions ?? []).map((item) => ({ ...item })),
    navigation_references: (spec.navigation_references ?? []).map((item) => ({
      ...item,
      allowed_user_roles: [...(item.allowed_user_roles ?? [])],
    })),
    application_states: (spec.application_states ?? []).map((state) => ({
      ...state,
      component_reference_ids: [...(state.component_reference_ids ?? [])],
    })),
    validation_behavior: (spec.validation_behavior ?? []).map((item) => ({ ...item })),
    responsive_behaviors: (spec.responsive_behaviors ?? []).map((item) => ({
      ...item,
      affected_region_ids: [...(item.affected_region_ids ?? [])],
    })),
    accessibility: {
      semantic_landmarks: [...(spec.accessibility?.semantic_landmarks ?? [])],
      keyboard_navigation: spec.accessibility?.keyboard_navigation ?? true,
      focus_order: [...(spec.accessibility?.focus_order ?? [])],
      screen_reader_notes: [...(spec.accessibility?.screen_reader_notes ?? [])],
      considerations: [...(spec.accessibility?.considerations ?? [])],
    },
    assumptions: [...(spec.assumptions ?? [])],
  };
}

export function collectElementIds(spec: ScreenDesignSpecification): Set<string> {
  const ids = new Set<string>();
  for (const list of [
    spec.layout_regions,
    spec.component_references,
    spec.content_descriptions,
    spec.interactions,
    spec.navigation_references,
    spec.application_states,
    spec.validation_behavior,
  ]) {
    for (const item of list ?? []) {
      ids.add(item.id);
    }
  }
  return ids;
}

export function makeSafeId(prefix: string, existingIds: Set<string>): string {
  const cleaned = prefix
    .replace(/[^A-Za-z0-9_.-]/g, '_')
    .replace(/^[^A-Za-z]+/, '')
    .slice(0, 40) || 'item';
  let index = 1;
  while (existingIds.has(`${cleaned}_${index}`)) {
    index += 1;
  }
  return `${cleaned}_${index}`;
}

export function normalizeSpecification(input: ScreenDesignSpecification): ScreenDesignSpecification {
  const spec = cloneSpec(input);
  const regions = [...(spec.layout_regions ?? [])].sort((a, b) => a.order - b.order);
  const componentIds = new Set((spec.component_references ?? []).map((c) => c.id));
  const placedIds = new Set<string>();

  for (const region of regions) {
    region.component_reference_ids = region.component_reference_ids.filter((id) => {
      if (!componentIds.has(id) || placedIds.has(id)) return false;
      placedIds.add(id);
      return true;
    });
  }

  const regionById = new Map(regions.map((region) => [region.id, region]));
  for (const component of spec.component_references ?? []) {
    if (component.region_id && regionById.has(component.region_id)) {
      if (!placedIds.has(component.id)) {
        regionById.get(component.region_id)!.component_reference_ids.push(component.id);
        placedIds.add(component.id);
      } else {
        const owner = regions.find((region) => region.component_reference_ids.includes(component.id));
        component.region_id = owner?.id ?? null;
      }
    } else if (placedIds.has(component.id)) {
      const owner = regions.find((region) => region.component_reference_ids.includes(component.id));
      component.region_id = owner?.id ?? null;
    } else {
      component.region_id = null;
    }
  }

  regions.forEach((region, index) => {
    region.order = index;
  });
  spec.layout_regions = regions;
  return spec;
}

export function createEmptyScreenSpecification(platform: ScreenPlatform = 'responsive_web'): ScreenDesignSpecification {
  const viewport = platform === 'ios' || platform === 'android'
    ? { width: 390, height: 844, unit: 'px' as const, orientation: 'portrait' as const }
    : platform === 'tablet'
      ? { width: 768, height: 1024, unit: 'px' as const, orientation: 'portrait' as const }
      : { width: 1280, height: 800, unit: 'px' as const, orientation: 'any' as const };
  return {
    metadata: { screen_type: 'custom', platform },
    viewport,
    purpose: 'Visually designed screen draft',
    user_roles: [],
    source_requirement_ids: [],
    source_architecture_id: null,
    layout_regions: [
      {
        id: 'region_header_1',
        name: 'Header',
        region_type: 'header',
        description: 'Top navigation and title area',
        order: 0,
        component_reference_ids: [],
        style: { direction: 'row', gap_px: 12, padding_px: 16, align_items: 'center' },
      },
      {
        id: 'region_main_1',
        name: 'Main content',
        region_type: 'main',
        description: 'Primary screen canvas content',
        order: 1,
        component_reference_ids: [],
        style: { direction: 'column', gap_px: 16, padding_px: 24, align_items: 'stretch' },
      },
    ],
    component_references: [],
    content_descriptions: [],
    interactions: [],
    navigation_references: [],
    application_states: [],
    validation_behavior: [],
    responsive_behaviors: [],
    accessibility: {
      semantic_landmarks: ['header', 'main'],
      keyboard_navigation: true,
      focus_order: [],
      screen_reader_notes: [],
      considerations: [],
    },
    assumptions: [],
  };
}

export function addRegion(
  input: ScreenDesignSpecification,
  regionType: RegionType,
  name?: string,
): { spec: ScreenDesignSpecification; regionId: string } {
  const spec = normalizeSpecification(input);
  const existing = collectElementIds(spec);
  const regionId = makeSafeId(`region_${regionType}`, existing);
  const label = name?.trim() || `${regionType.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())}`;
  const order = spec.layout_regions?.length ?? 0;
  spec.layout_regions = [
    ...(spec.layout_regions ?? []),
    {
      id: regionId,
      name: label,
      region_type: regionType,
      description: `${label} layout region`,
      order,
      component_reference_ids: [],
      style: {
        direction: regionType === 'header' || regionType === 'navigation' ? 'row' : 'column',
        gap_px: 12,
        padding_px: 16,
        align_items: regionType === 'header' || regionType === 'navigation' ? 'center' : 'stretch',
      },
    },
  ];
  return { spec, regionId };
}

export function updateRegion(
  input: ScreenDesignSpecification,
  regionId: string,
  patch: { name?: string; description?: string; region_type?: RegionType },
): ScreenDesignSpecification {
  const spec = normalizeSpecification(input);
  spec.layout_regions = (spec.layout_regions ?? []).map((region) =>
    region.id === regionId ? { ...region, ...patch } : region,
  );
  return spec;
}

export function updateRegionStyle(
  input: ScreenDesignSpecification,
  regionId: string,
  stylePatch: Partial<RegionVisualStyle>,
): ScreenDesignSpecification {
  const spec = normalizeSpecification(input);
  spec.layout_regions = (spec.layout_regions ?? []).map((region) => {
    if (region.id !== regionId) return region;
    const merged: RegionVisualStyle = { ...(region.style ?? {}), ...stylePatch };
    return { ...region, style: compactObject(merged) };
  });
  return spec;
}

export function moveRegion(
  input: ScreenDesignSpecification,
  regionId: string,
  direction: 'up' | 'down',
): ScreenDesignSpecification {
  const spec = normalizeSpecification(input);
  const regions = [...(spec.layout_regions ?? [])];
  const index = regions.findIndex((r) => r.id === regionId);
  if (index === -1) return spec;
  const nextIndex = direction === 'up' ? index - 1 : index + 1;
  if (nextIndex < 0 || nextIndex >= regions.length) return spec;
  const [moved] = regions.splice(index, 1);
  regions.splice(nextIndex, 0, moved);
  regions.forEach((region, idx) => {
    region.order = idx;
  });
  spec.layout_regions = regions;
  return spec;
}

export function removeRegion(input: ScreenDesignSpecification, regionId: string): ScreenDesignSpecification {
  const spec = normalizeSpecification(input);
  spec.layout_regions = (spec.layout_regions ?? [])
    .filter((region) => region.id !== regionId)
    .map((region, idx) => ({ ...region, order: idx }));
  spec.component_references = (spec.component_references ?? []).map((component) =>
    component.region_id === regionId ? { ...component, region_id: null } : component,
  );
  spec.responsive_behaviors = (spec.responsive_behaviors ?? []).map((behavior) => ({
    ...behavior,
    affected_region_ids: behavior.affected_region_ids.filter((id) => id !== regionId),
  }));
  return spec;
}

export function addComponent(
  input: ScreenDesignSpecification,
  componentKey: string,
  targetRegionId?: string | null,
  insertIndex?: number,
): { spec: ScreenDesignSpecification; componentId: string } {
  const spec = normalizeSpecification(input);
  const palette = paletteItemFor(componentKey);
  const existing = collectElementIds(spec);
  const componentId = makeSafeId(componentKey, existing);
  const regions = spec.layout_regions ?? [];
  const validRegionId = targetRegionId !== undefined
    ? (targetRegionId && regions.some((r) => r.id === targetRegionId) ? targetRegionId : null)
    : (regions.find((r) => r.region_type === 'main')?.id ?? regions[0]?.id ?? null);

  const component = {
    id: componentId,
    component_key: componentKey,
    purpose: palette?.defaultPurpose ?? `Display ${componentKey.replace(/_/g, ' ')} component`,
    region_id: validRegionId,
    properties: {
      design_token_ids: [],
      ...(palette?.defaultProperties ?? { label: componentKey }),
    },
  };

  spec.component_references = [...(spec.component_references ?? []), component];
  if (validRegionId) {
    const region = regions.find((r) => r.id === validRegionId);
    if (region) {
      const idx = insertIndex === undefined
        ? region.component_reference_ids.length
        : Math.max(0, Math.min(insertIndex, region.component_reference_ids.length));
      region.component_reference_ids.splice(idx, 0, componentId);
    }
  }
  return { spec, componentId };
}

export function duplicateComponent(
  input: ScreenDesignSpecification,
  componentId: string,
): { spec: ScreenDesignSpecification; componentId: string | null } {
  const spec = normalizeSpecification(input);
  const original = (spec.component_references ?? []).find((c) => c.id === componentId);
  if (!original) return { spec, componentId: null };
  const existing = collectElementIds(spec);
  const nextId = makeSafeId(original.component_key, existing);
  const clone = {
    ...original,
    id: nextId,
    properties: {
      design_token_ids: [...(original.properties?.design_token_ids ?? [])],
      ...original.properties,
      style: original.properties?.style ? { ...original.properties.style } : undefined,
    },
  };
  spec.component_references = [...(spec.component_references ?? []), clone];
  if (original.region_id) {
    const region = (spec.layout_regions ?? []).find((r) => r.id === original.region_id);
    if (region) {
      const index = region.component_reference_ids.indexOf(componentId);
      region.component_reference_ids.splice(index === -1 ? region.component_reference_ids.length : index + 1, 0, nextId);
    }
  }
  return { spec, componentId: nextId };
}

export function removeComponent(
  input: ScreenDesignSpecification,
  componentId: string,
): ScreenDesignSpecification {
  const spec = normalizeSpecification(input);
  spec.component_references = (spec.component_references ?? []).filter((c) => c.id !== componentId);
  spec.layout_regions = (spec.layout_regions ?? []).map((region) => ({
    ...region,
    component_reference_ids: region.component_reference_ids.filter((id) => id !== componentId),
  }));
  spec.application_states = (spec.application_states ?? []).map((state) => ({
    ...state,
    component_reference_ids: state.component_reference_ids.filter((id) => id !== componentId),
  }));
  spec.validation_behavior = (spec.validation_behavior ?? []).filter(
    (behavior) => behavior.component_reference_id !== componentId,
  );
  spec.content_descriptions = (spec.content_descriptions ?? []).map((item) =>
    item.component_reference_id === componentId ? { ...item, component_reference_id: null } : item,
  );
  spec.interactions = (spec.interactions ?? []).map((item) =>
    item.component_reference_id === componentId ? { ...item, component_reference_id: null } : item,
  );
  if (spec.accessibility) {
    spec.accessibility.focus_order = spec.accessibility.focus_order.filter((id) => id !== componentId);
  }
  return spec;
}

export function moveComponent(
  input: ScreenDesignSpecification,
  componentId: string,
  targetRegionId: string | null,
  targetIndex?: number,
): ScreenDesignSpecification {
  const spec = normalizeSpecification(input);
  const component = (spec.component_references ?? []).find((c) => c.id === componentId);
  if (!component) return spec;
  const regions = spec.layout_regions ?? [];
  const validTarget = targetRegionId && regions.some((r) => r.id === targetRegionId) ? targetRegionId : null;

  let adjustedIndex = targetIndex;
  for (const region of regions) {
    const oldIdx = region.component_reference_ids.indexOf(componentId);
    if (oldIdx !== -1) {
      region.component_reference_ids.splice(oldIdx, 1);
      if (region.id === validTarget && adjustedIndex !== undefined && oldIdx < adjustedIndex) {
        adjustedIndex -= 1;
      }
    }
  }

  component.region_id = validTarget;
  if (validTarget) {
    const region = regions.find((r) => r.id === validTarget)!;
    const idx = adjustedIndex === undefined
      ? region.component_reference_ids.length
      : Math.max(0, Math.min(adjustedIndex, region.component_reference_ids.length));
    region.component_reference_ids.splice(idx, 0, componentId);
  }
  return spec;
}

export function updateComponent(
  input: ScreenDesignSpecification,
  componentId: string,
  patch: {
    purpose?: string;
    region_id?: string | null;
    properties?: Partial<ScreenComponentProperties>;
  },
): ScreenDesignSpecification {
  let spec = normalizeSpecification(input);
  if ('region_id' in patch && patch.region_id !== undefined) {
    spec = moveComponent(spec, componentId, patch.region_id);
  }
  spec.component_references = (spec.component_references ?? []).map((component) => {
    if (component.id !== componentId) return component;
    const nextProps: ScreenComponentProperties = {
      design_token_ids: component.properties?.design_token_ids ?? [],
      ...component.properties,
      ...(patch.properties ?? {}),
    };
    return {
      ...component,
      purpose: patch.purpose !== undefined ? patch.purpose : component.purpose,
      properties: nextProps,
    };
  });
  return spec;
}

export function updateComponentStyle(
  input: ScreenDesignSpecification,
  componentId: string,
  stylePatch: Partial<ComponentVisualStyle>,
): ScreenDesignSpecification {
  const spec = normalizeSpecification(input);
  spec.component_references = (spec.component_references ?? []).map((component) => {
    if (component.id !== componentId) return component;
    const merged: ComponentVisualStyle = {
      ...(component.properties?.style ?? {}),
      ...stylePatch,
    };
    const compacted = compactObject(merged);
    return {
      ...component,
      properties: {
        design_token_ids: component.properties?.design_token_ids ?? [],
        ...component.properties,
        style: Object.keys(compacted).length > 0 ? compacted : undefined,
      },
    };
  });
  return spec;
}

export function stepComponentInRegion(
  input: ScreenDesignSpecification,
  componentId: string,
  direction: 'up' | 'down',
): ScreenDesignSpecification {
  const spec = normalizeSpecification(input);
  const component = (spec.component_references ?? []).find((c) => c.id === componentId);
  if (!component?.region_id) return spec;
  const region = (spec.layout_regions ?? []).find((r) => r.id === component.region_id);
  if (!region) return spec;
  const index = region.component_reference_ids.indexOf(componentId);
  if (index === -1) return spec;
  const nextIndex = direction === 'up' ? index - 1 : index + 1;
  if (nextIndex < 0 || nextIndex >= region.component_reference_ids.length) return spec;
  const [moved] = region.component_reference_ids.splice(index, 1);
  region.component_reference_ids.splice(nextIndex, 0, moved);
  return spec;
}

function compactObject<T extends Record<string, unknown>>(obj: T): T {
  const out: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(obj)) {
    if (value !== undefined && value !== null && value !== '') {
      out[key] = value;
    }
  }
  return out as T;
}

function unitSuffix(unit: DimensionUnit | null | undefined): string {
  if (unit === 'percent') return '%';
  if (unit === 'rem' || unit === 'em' || unit === 'px') return unit;
  return 'px';
}

export function toComponentInlineStyle(style?: ComponentVisualStyle | null): Record<string, string | number> {
  if (!style) return {};
  const css: Record<string, string | number> = {};
  if (style.background_color && isValidHexColor(style.background_color)) css.backgroundColor = style.background_color;
  if (style.text_color && isValidHexColor(style.text_color)) css.color = style.text_color;
  if (style.border_color && isValidHexColor(style.border_color)) css.borderColor = style.border_color;
  if (typeof style.border_width_px === 'number') {
    css.borderWidth = `${Math.max(0, Math.min(20, style.border_width_px))}px`;
    css.borderStyle = style.border_width_px > 0 ? 'solid' : 'none';
  }
  if (typeof style.border_radius_px === 'number') css.borderRadius = `${Math.max(0, Math.min(200, style.border_radius_px))}px`;
  if (typeof style.width_value === 'number' && style.width_value > 0) css.width = `${style.width_value}${unitSuffix(style.width_unit)}`;
  if (typeof style.height_value === 'number' && style.height_value > 0) css.minHeight = `${style.height_value}${unitSuffix(style.height_unit)}`;
  if (typeof style.padding_x_px === 'number') {
    css.paddingLeft = `${style.padding_x_px}px`;
    css.paddingRight = `${style.padding_x_px}px`;
  }
  if (typeof style.padding_y_px === 'number') {
    css.paddingTop = `${style.padding_y_px}px`;
    css.paddingBottom = `${style.padding_y_px}px`;
  }
  if (typeof style.margin_top_px === 'number') css.marginTop = `${style.margin_top_px}px`;
  if (typeof style.margin_bottom_px === 'number') css.marginBottom = `${style.margin_bottom_px}px`;
  if (typeof style.font_size_px === 'number') css.fontSize = `${style.font_size_px}px`;
  if (typeof style.font_weight === 'number') css.fontWeight = style.font_weight;
  if (typeof style.line_height === 'number') css.lineHeight = style.line_height;
  if (style.text_align) css.textAlign = style.text_align;
  if (style.align_self) css.alignSelf = style.align_self === 'start' ? 'flex-start' : style.align_self === 'end' ? 'flex-end' : style.align_self;
  if (typeof style.opacity === 'number') css.opacity = Math.max(0, Math.min(1, style.opacity));
  return css;
}

export function toRegionInlineStyle(style?: RegionVisualStyle | null): Record<string, string | number> {
  if (!style) return {};
  const css: Record<string, string | number> = {};
  if (style.background_color && isValidHexColor(style.background_color)) css.backgroundColor = style.background_color;
  if (style.border_color && isValidHexColor(style.border_color)) css.borderColor = style.border_color;
  if (typeof style.border_radius_px === 'number') css.borderRadius = `${Math.max(0, Math.min(200, style.border_radius_px))}px`;
  if (typeof style.padding_px === 'number') css.padding = `${Math.max(0, Math.min(200, style.padding_px))}px`;
  if (typeof style.gap_px === 'number') css.gap = `${Math.max(0, Math.min(200, style.gap_px))}px`;
  if (style.direction === 'grid') {
    css.display = 'grid';
    css.gridTemplateColumns = `repeat(${Math.max(1, Math.min(6, style.grid_columns ?? 2))}, minmax(0, 1fr))`;
  } else if (style.direction === 'row') {
    css.display = 'flex';
    css.flexDirection = 'row';
    css.flexWrap = 'wrap';
  } else if (style.direction === 'column') {
    css.display = 'flex';
    css.flexDirection = 'column';
  }
  if (style.align_items) {
    css.alignItems = style.align_items === 'start' ? 'flex-start' : style.align_items === 'end' ? 'flex-end' : style.align_items;
  }
  return css;
}

export function validateDesignerSpecification(spec: ScreenDesignSpecification): string[] {
  const errors: string[] = [];
  const allIds: string[] = [];
  for (const list of [
    spec.layout_regions,
    spec.component_references,
    spec.content_descriptions,
    spec.interactions,
    spec.navigation_references,
    spec.application_states,
    spec.validation_behavior,
  ]) {
    for (const item of list ?? []) allIds.push(item.id);
  }
  if (new Set(allIds).size !== allIds.length) {
    errors.push('Screen element IDs must be unique.');
  }
  const regionIds = new Set((spec.layout_regions ?? []).map((r) => r.id));
  const componentIds = new Set((spec.component_references ?? []).map((c) => c.id));
  for (const region of spec.layout_regions ?? []) {
    for (const id of region.component_reference_ids) {
      if (!componentIds.has(id)) errors.push(`Region "${region.name}" references unknown component "${id}".`);
    }
    if (region.style?.background_color && !isValidHexColor(region.style.background_color)) {
      errors.push(`Region "${region.name}" has an invalid background color.`);
    }
    if (region.style?.border_color && !isValidHexColor(region.style.border_color)) {
      errors.push(`Region "${region.name}" has an invalid border color.`);
    }
  }
  for (const component of spec.component_references ?? []) {
    if (!component.purpose.trim()) errors.push(`Component "${component.id}" requires a purpose.`);
    if (component.region_id && !regionIds.has(component.region_id)) {
      errors.push(`Component "${component.id}" references unknown region "${component.region_id}".`);
    }
    const style = component.properties?.style;
    if (style?.background_color && !isValidHexColor(style.background_color)) {
      errors.push(`Component "${component.id}" has an invalid background color.`);
    }
    if (style?.text_color && !isValidHexColor(style.text_color)) {
      errors.push(`Component "${component.id}" has an invalid text color.`);
    }
    if (style?.border_color && !isValidHexColor(style.border_color)) {
      errors.push(`Component "${component.id}" has an invalid border color.`);
    }
  }
  return errors;
}

export function serializeSpecificationForApi(spec: ScreenDesignSpecification): ScreenDesignSpecification {
  const normalized = normalizeSpecification(spec);
  for (const region of normalized.layout_regions ?? []) {
    if (region.style) {
      const cleaned = compactObject(region.style);
      if (Object.keys(cleaned).length > 0) region.style = cleaned;
      else delete region.style;
    }
  }
  for (const component of normalized.component_references ?? []) {
    const props = component.properties;
    if (props?.style) {
      const cleaned = compactObject(props.style);
      if (Object.keys(cleaned).length > 0) props.style = cleaned;
      else delete props.style;
    }
  }
  return normalized;
}
