import { ApiError } from './apiError';
export { ApiError } from './apiError';

function resolveApiBaseUrl(): string {
  const configured = (import.meta.env.VITE_API_BASE_URL ?? '').trim();
  if (!configured) return '/api/v1';
  if (typeof window !== 'undefined' && /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/|$)/i.test(configured)) {
    try {
      const targetOrigin = new URL(configured).origin;
      if (targetOrigin !== window.location.origin) {
        return '/api/v1';
      }
    } catch {
      return '/api/v1';
    }
  }
  return configured.replace(/\/+$/, '');
}

const API_BASE_URL = resolveApiBaseUrl();
export type User = { id: string; full_name: string; email: string; is_active: boolean; created_at: string };
export type Workspace = { id: string; name: string; description: string | null; workspace_type: 'personal' | 'team'; created_at: string; updated_at: string };
export type TokenResponse = { access_token: string; token_type: string; expires_in: number };
export type ProjectStatus = 'draft' | 'active' | 'completed' | 'archived';
export type WorkspaceRole = 'owner' | 'admin' | 'editor' | 'viewer';
export type Project = { id: string; workspace_id: string; created_by: string; name: string; description: string | null; project_type: string; status: ProjectStatus; created_at: string; updated_at: string; workspace_role?: WorkspaceRole | null };
export type ProjectVersion = { id: string; project_id: string; created_by: string; version_number: number; snapshot: Record<string, unknown>; version_summary: string | null; created_at: string };
export type RequirementStatus = 'draft' | 'ai_generated' | 'validated' | 'human_review' | 'needs_clarification' | 'needs_revision' | 'approved' | 'rejected';
export type RequirementValidationStatus = 'valid' | 'warning' | 'invalid' | 'needs_clarification';
export type Requirement = { id: string; project_id: string; agent_run_id: string | null; requirement_code: string; title: string; description: string; requirement_type: 'functional' | 'non_functional'; priority: 'critical' | 'high' | 'medium' | 'low'; acceptance_criteria: string[] | null; rationale: string | null; assumptions: string[] | null; status: RequirementStatus; validation_status: RequirementValidationStatus; validation_messages: { code: string; message: string; suggestion?: string | null }[] | null; approved_by: string | null; approved_at: string | null; rejection_reason: string | null; created_at: string; updated_at: string };
export type AgentRun = { id: string; project_id: string; agent_type: string; status: 'pending' | 'running' | 'completed' | 'failed'; model: string | null; input_data: Record<string, unknown>; output_data: Record<string, unknown> | null; error_message: string | null; output_summary: string | null; started_at: string | null; completed_at: string | null; created_at: string };
export type RequirementsGenerationResponse = { agent_run: AgentRun; project_summary: string; requirements: Requirement[]; ambiguities: string[]; clarification_questions: string[]; technical_risks: string[]; recommendations: string[]; assumptions: string[] };
export type ArchitectureStatement = { statement: string; classification: 'explicit_stakeholder_requirement' | 'ai_recommendation' | 'assumption' | 'decision_required' };
export type ArchitectureComponent = { identifier?: string | null; name: string; type?: string | null; component_type?: string | null; description?: string | null; responsibility: string; inputs?: string[]; outputs?: string[]; dependencies?: string[]; related_requirement_ids?: string[]; associated_requirement_codes?: string[] };
export type ArchitectureTraceability = { requirement_id: string; requirement_code: string; architectural_elements: string[]; rationale: string };
export type ArchitectureSpecification = { architecture_name: string; summary: string; architecture_pattern: string; pattern_rationale: string; frontend: Record<string, unknown>; backend: Record<string, unknown>; database: Record<string, unknown>; system_actors: ArchitectureStatement[]; functional_requirements_analysis: ArchitectureStatement[]; non_functional_requirements_analysis: ArchitectureStatement[]; integrations: ArchitectureStatement[]; components: ArchitectureComponent[]; interfaces: Record<string, unknown>[]; data_flows: Record<string, unknown>[]; security_design: ArchitectureStatement[]; scalability_design: ArchitectureStatement[]; deployment_design: Record<string, unknown>; assumptions: ArchitectureStatement[]; technical_risks: ArchitectureStatement[]; unresolved_decisions: ArchitectureStatement[]; requirement_traceability: ArchitectureTraceability[] };
export type ArchitectureValidationResult = { status: 'valid' | 'warning' | 'invalid'; errors: string[]; warnings: string[]; checks_performed: string[]; traceability_summary: Record<string, number> };
export type ArchitectureGenerationResponse = { architecture_id: string; project_id: string; architecture_name: string; architecture_pattern: string; specification: ArchitectureSpecification; components: ArchitectureComponent[]; validation_results: ArchitectureValidationResult; requirement_traceability: ArchitectureTraceability[]; assumptions: ArchitectureStatement[]; technical_risks: ArchitectureStatement[]; unresolved_decisions: ArchitectureStatement[]; agent_run: AgentRun; status: 'draft' | 'under_review' | 'approved' | 'rejected' };

type RequestOptions = Omit<RequestInit, 'body'> & { body?: unknown };

export type ArchitectureRecord = { id: string; project_id: string; name: string; description: string | null; architecture_type: string; version: number; status: 'draft' | 'under_review' | 'approved' | 'rejected'; specification: ArchitectureSpecification | Record<string, unknown>; components: ArchitectureComponent[]; technology_recommendations: string[]; assumptions: string[]; technical_risks: string[]; validation_results: Record<string, unknown>[]; agent_run_id: string | null; created_by: string; reviewed_by: string | null; review_comments: string | null; approved_at: string | null; rejected_at: string | null; created_at: string; updated_at: string };
export type DiagramType = 'use_case' | 'class' | 'sequence' | 'activity' | 'component' | 'deployment' | 'architecture' | 'uml' | 'erd' | 'flowchart';
export type Diagram = { id: string; project_id: string; architecture_id: string | null; name: string; diagram_type: DiagramType; description: string | null; version: number; status: 'draft' | 'under_review' | 'approved' | 'rejected'; specification: Record<string, unknown>; mermaid_source: string | null; validation_results: Record<string, unknown>[]; metadata_json: Record<string, unknown> | null; agent_run_id: string | null; created_by: string; reviewed_by: string | null; review_comments: string | null; approved_at: string | null; rejected_at: string | null; created_at: string; updated_at: string };
export type DiagramVersion = { id: string; diagram_id: string; version: number; snapshot: Record<string, unknown>; created_by: string; created_at: string };
export type UMLValidationResult = { status: 'valid' | 'warning' | 'invalid' | 'needs_clarification'; errors: string[]; warnings: string[]; checks_performed: string[]; traceability_summary: Record<string, unknown> };
export type UMLDiagramGenerationResponse = { diagram_id: string; project_id: string; architecture_id: string; diagram_type: DiagramType; title: string; specification: Record<string, unknown>; mermaid_source: string; validation_results: UMLValidationResult; version: number; status: Diagram['status']; agent_run: AgentRun };
export type ConsistencyCategory = 'requirements_to_architecture' | 'architecture_to_uml' | 'requirements_to_uml' | 'component_dependencies' | 'interfaces_data_flows' | 'security_non_functional';
export type ConsistencySeverity = 'critical' | 'error' | 'warning' | 'info';
export type ConsistencyStatus = 'passed' | 'failed' | 'warning' | 'needs_clarification';
export type ConsistencyFinding = { rule_id: string; rule_name: string; category: ConsistencyCategory; severity: ConsistencySeverity; status: ConsistencyStatus; message: string; affected_artifact_ids: string[]; source_requirement_ids: string[]; suggested_resolution: string | null; evidence: string | null };
export type ConsistencyCategoryResult = { category: ConsistencyCategory; status: ConsistencyStatus; findings: ConsistencyFinding[] };
export type RequirementCoverageItem = { requirement_id: string; requirement_code: string; status: 'fully_covered' | 'partially_covered' | 'uncovered'; linked_component_ids: string[]; explanation: string };
export type RequirementCoverageReport = { total_approved_requirements: number; fully_covered_requirements: number; partially_covered_requirements: number; uncovered_requirements: number; invalid_traceability_links: number; coverage_percentage: number | null; items: RequirementCoverageItem[] };
export type ArtifactVersion = { artifact_type: 'requirement' | 'architecture' | 'diagram'; artifact_id: string; version: number | null; status: string; updated_at: string };
export type ConsistencyValidationReport = { id: string; project_id: string; architecture_id: string | null; initiated_by: string; status: ConsistencyStatus; validated_at: string; is_stale: boolean; artifact_versions: ArtifactVersion[]; categories: ConsistencyCategoryResult[]; findings: ConsistencyFinding[]; coverage: RequirementCoverageReport; summary: string };
export type ConsistencyValidationRun = { id: string; project_id: string; architecture_id: string | null; initiated_by: string; status: ConsistencyStatus; validated_at: string; is_stale: boolean; finding_count: number; summary: string };
export type ConsistencyImpactItem = { artifact_type: 'requirement' | 'component' | 'interface' | 'data_flow' | 'diagram'; artifact_id: string; name: string; relationship: string; evidence: string };
export type ConsistencyImpactReport = { project_id: string; requirement_id: string | null; architecture_id: string | null; component_id: string | null; confirmed_impacts: ConsistencyImpactItem[]; potential_impacts: ConsistencyImpactItem[]; limitation: string };
export type ScreenPlatform = 'web' | 'responsive_web' | 'ios' | 'android' | 'desktop' | 'tablet';
export type DimensionUnit = 'px' | 'rem' | 'em' | 'percent';
export type RegionVisualStyle = {
  background_color?: string | null;
  border_color?: string | null;
  border_radius_px?: number | null;
  padding_px?: number | null;
  gap_px?: number | null;
  direction?: 'column' | 'row' | 'grid' | null;
  grid_columns?: number | null;
  align_items?: 'stretch' | 'start' | 'center' | 'end' | null;
};
export type ComponentVisualStyle = {
  background_color?: string | null;
  text_color?: string | null;
  border_color?: string | null;
  border_width_px?: number | null;
  border_radius_px?: number | null;
  width_value?: number | null;
  width_unit?: DimensionUnit | null;
  height_value?: number | null;
  height_unit?: DimensionUnit | null;
  padding_x_px?: number | null;
  padding_y_px?: number | null;
  margin_top_px?: number | null;
  margin_bottom_px?: number | null;
  font_size_px?: number | null;
  font_weight?: number | null;
  line_height?: number | null;
  text_align?: 'left' | 'center' | 'right' | 'justify' | null;
  align_self?: 'stretch' | 'start' | 'center' | 'end' | null;
  opacity?: number | null;
};
export type ScreenComponentProperties = { label?: string | null; title?: string | null; text?: string | null; placeholder?: string | null; variant?: 'primary' | 'secondary' | 'tertiary' | 'danger' | 'success' | 'warning' | 'info' | 'outlined' | 'filled' | null; required?: boolean | null; disabled?: boolean | null; read_only?: boolean | null; sortable?: boolean | null; filterable?: boolean | null; searchable?: boolean | null; page_size?: number | null; chart_type?: 'bar' | 'line' | 'pie' | 'area' | 'scatter' | null; design_token_ids: string[]; style?: ComponentVisualStyle | null };
export type ScreenDesignSpecification = {
  metadata: { screen_type: string; platform: ScreenPlatform };
  viewport: { width: number; height: number; unit: 'px' | 'dp'; orientation: 'portrait' | 'landscape' | 'any' };
  screen_key?: string | null;
  purpose?: string | null;
  user_roles?: { role: string; goals: string[]; information_needs: string[]; available_actions: string[] }[];
  source_requirement_ids?: string[];
  source_architecture_id?: string | null;
  layout_regions?: { id: string; name: string; region_type: 'header' | 'navigation' | 'main' | 'sidebar' | 'footer' | 'modal' | 'custom'; description: string; order: number; component_reference_ids: string[]; style?: RegionVisualStyle | null }[];
  component_references?: { id: string; component_key: string; purpose: string; region_id?: string | null; properties?: ScreenComponentProperties }[];
  content_descriptions?: { id: string; content_type: 'heading' | 'body' | 'label' | 'helper' | 'empty_state' | 'error' | 'other'; description: string; component_reference_id?: string | null }[];
  interactions?: { id: string; trigger: string; action: string; outcome: string; component_reference_id?: string | null }[];
  navigation_references?: { id: string; target_screen_id: string; label: string; trigger: string; condition?: string | null; allowed_user_roles?: string[] }[];
  application_states?: { id: string; state: 'loading' | 'empty' | 'success' | 'error' | 'validation_failure' | 'permission_denied'; description: string; component_reference_ids: string[] }[];
  validation_behavior?: { id: string; component_reference_id: string; condition: string; message: string; prevents_action: boolean }[];
  responsive_behaviors?: { breakpoint_name: string; behavior: string; affected_region_ids: string[] }[];
  accessibility?: { semantic_landmarks: string[]; keyboard_navigation: boolean; focus_order: string[]; screen_reader_notes: string[]; considerations: string[] };
  assumptions?: string[];
};
export type ScreenDesign = { id: string; project_id: string; architecture_id: string | null; name: string; description: string | null; screen_type: string; platform: ScreenPlatform; specification: ScreenDesignSpecification; version: number; status: 'draft' | 'under_review' | 'approved' | 'rejected'; created_by: string; agent_run_id: string | null; reviewed_by: string | null; review_comments: string | null; approved_at: string | null; rejected_at: string | null; created_at: string; updated_at: string };
export type ScreenDesignVersion = { id: string; screen_design_id: string; version: number; snapshot: Record<string, unknown>; created_by: string; created_at: string };
export type DesignToken =
  | { id: string; name: string; category: 'color'; palette: string; value: { light: string; dark: string | null } }
  | { id: string; name: string; category: 'typography'; value: { font_family: string; font_size: number; font_size_unit: 'px' | 'rem' | 'em' | 'percent'; font_weight: number; line_height: number; letter_spacing: number } }
  | { id: string; name: string; category: 'spacing' | 'border_radius'; value: { value: number; unit: 'px' | 'rem' | 'em' | 'percent' } }
  | { id: string; name: string; category: 'shadow'; value: { offset_x: number; offset_y: number; blur: number; spread: number; color: string; inset: boolean } }
  | { id: string; name: string; category: 'breakpoint'; value: { width: number; unit: 'px' } };
export type DesignSystemSpecification = {
  tokens: DesignToken[];
  component_conventions: { component_key: string; purpose: string; guidance: string[] }[];
  accessibility: { minimum_contrast_ratio: number; minimum_touch_target_px: number; focus_indicator_required: boolean; keyboard_accessibility_required: boolean; reduced_motion_supported: boolean; text_scaling_supported: boolean; additional_constraints: string[] };
};
export type DesignSystem = { id: string; project_id: string; name: string; description: string | null; specification: DesignSystemSpecification; version: number; status: 'draft' | 'under_review' | 'approved' | 'rejected'; created_by: string; agent_run_id: string | null; reviewed_by: string | null; review_comments: string | null; approved_at: string | null; rejected_at: string | null; created_at: string; updated_at: string };
export type DesignSystemVersion = { id: string; design_system_id: string; version: number; snapshot: Record<string, unknown>; created_by: string; created_at: string };
export type UIUXValidationFinding = { rule_id: string; severity: 'error' | 'warning' | 'info'; status: 'invalid' | 'warning' | 'needs_clarification'; message: string; screen_id: string | null; requirement_ids: string[] };
export type UIUXValidationResult = { status: 'valid' | 'warning' | 'invalid' | 'needs_clarification'; errors: string[]; warnings: string[]; checks_performed: string[]; findings: UIUXValidationFinding[]; uncovered_requirement_ids: string[] };
export type UIUXAgentRun = { id: string; project_id: string; agent_type: string; status: 'pending' | 'running' | 'completed' | 'failed'; model: string | null; input_data: Record<string, unknown>; output_data: Record<string, unknown> | null; error_message: string | null; output_summary: string | null; started_at: string | null; completed_at: string | null; created_at: string };
export type UIUXGenerationResponse = { project_id: string; architecture_id: string | null; design_system_id: string | null; status: UIUXValidationResult['status']; screens: ScreenDesign[]; validation: UIUXValidationResult; clarification_questions: string[]; assumptions: string[]; agent_run: UIUXAgentRun };
export type FlowNodeType = 'start' | 'screen' | 'decision' | 'action' | 'external' | 'end';
export type FlowNode = { id: string; type: FlowNodeType; label: string; description?: string | null; screen_id?: string | null; position: { x: number; y: number }; allowed_roles: string[]; entry_condition?: string | null; outcome?: string | null; external_system?: string | null };
export type FlowEdge = { id: string; source_node_id: string; target_node_id: string; label: string; trigger?: string | null; condition?: string | null; is_default: boolean; allowed_roles: string[] };
export type UserFlowSpecification = { persona?: string | null; goal?: string | null; entry_notes?: string | null; nodes: FlowNode[]; edges: FlowEdge[]; source_requirement_ids: string[]; assumptions: string[] };
export type UserFlow = { id: string; project_id: string; name: string; description: string | null; specification: UserFlowSpecification; version: number; status: 'draft' | 'under_review' | 'approved' | 'rejected'; created_by: string; reviewed_by: string | null; review_comments: string | null; approved_at: string | null; rejected_at: string | null; created_at: string; updated_at: string };
export type UserFlowVersion = { id: string; user_flow_id: string; version: number; snapshot: Record<string, unknown>; created_by: string; created_at: string };
export type FlowValidationFinding = { rule_id: string; severity: 'error' | 'warning' | 'info'; message: string; node_id?: string | null; edge_id?: string | null };
export type FlowValidationSummary = { node_count: number; edge_count: number; start_count: number; end_count: number; unreachable_node_ids: string[]; dead_end_node_ids: string[]; cycle_detected: boolean };
export type FlowValidationResult = { status: 'valid' | 'warning' | 'invalid'; errors: string[]; warnings: string[]; checks_performed: string[]; findings: FlowValidationFinding[]; summary: FlowValidationSummary };

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const token = sessionStorage.getItem('zral_access_token');
  const headers = new Headers(options.headers);
  headers.set('Content-Type', 'application/json');
  if (token) headers.set('Authorization', `Bearer ${token}`);
  const response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers, body: options.body === undefined ? undefined : JSON.stringify(options.body) });
  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Request failed' }));
    const detail = error.detail ?? 'Request failed';
    throw new ApiError(response.status, typeof detail === 'string' ? detail : 'Request failed', detail);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export type BillingPayment = {
  reference: string; state: 'verified' | 'unconfirmed'; amount_minor: number; created_at: string | null;
  access_until: string | null; can_resume: boolean; request_id: string | null; channel?: 'card' | 'mobile_money';
};
export type BillingStatus = {
  enabled: boolean; mode: 'test'; currency: 'KES'; amount_minor: number; period_days: number; access_until: string | null; payments: BillingPayment[];
  backend?: 'central'; test_pass_active?: boolean; production_entitlement?: false;
  pending_channel?: 'card' | 'mobile_money' | null; pending_status?: 'awaiting-verification' | 'initialization-uncertain' | null;
  pending_owner_may_resume?: boolean; pending_popup_available?: boolean; pending_redirect_available?: boolean;
}
const billingTimeout = () => AbortSignal.timeout(12000);
export const api = {
  billing: (workspaceId: string) => request<BillingStatus>(`/workspaces/${encodeURIComponent(workspaceId)}/billing`, { signal: billingTimeout() }),
  billingCheckout: (workspaceId: string, requestId: string, channel?: 'card' | 'mobile_money') => request<{ mode: 'test'; reference: string | null; authorization_url: string | null; backend?: 'central'; pending_status?: string | null; test_pass_active?: boolean; production_entitlement?: false }>(`/workspaces/${encodeURIComponent(workspaceId)}/billing/checkout`, { method: 'POST', body: { request_id: requestId, ...(channel ? { channel } : {}) }, signal: billingTimeout() }),
  billingResume: (workspaceId: string, reference: string, flow: 'popup' | 'redirect') => request<{ mode: 'test'; backend: 'central'; production_entitlement: false; reference: string; access_code?: string; authorization_url?: string }>(`/workspaces/${encodeURIComponent(workspaceId)}/billing/resume`, { method: 'POST', body: { reference, flow }, signal: billingTimeout() }),
  billingVerify: (workspaceId: string, reference: string) => request<{ mode: 'test'; status: 'success' | 'pending'; access_until: string | null; backend?: 'central'; test_pass_active?: boolean; production_entitlement?: false }>(`/workspaces/${encodeURIComponent(workspaceId)}/billing/verify`, { method: 'POST', body: { reference }, signal: billingTimeout() }),
  register: (payload: { full_name: string; email: string; password: string }) => request<User>('/auth/register', { method: 'POST', body: payload }),
  login: (payload: { email: string; password: string }) => request<TokenResponse>('/auth/login', { method: 'POST', body: payload }),
  me: () => request<User>('/auth/me', { signal: billingTimeout() }),
  logout: () => request<{ message: string }>('/auth/logout', { method: 'POST' }),
  workspaces: () => request<Workspace[]>('/workspaces', { signal: billingTimeout() }),
  createWorkspace: (payload: { name: string; description?: string; workspace_type: 'personal' | 'team' }) => request<Workspace>('/workspaces', { method: 'POST', body: payload }),
  projects: (params: { workspace_id?: string; status?: ProjectStatus; project_type?: string; search?: string; page?: number; page_size?: number; limit?: number; offset?: number } = {}) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => { if (value !== undefined && value !== '') query.set(key, String(value)); });
    return request<Project[]>(`/projects${query.toString() ? `?${query}` : ''}`);
  },
  project: (projectId: string, signal?: AbortSignal) => request<Project>(`/projects/${projectId}`, { signal }),
  createProject: (payload: { workspace_id: string; name: string; description?: string; project_type: string }) => request<Project>('/projects', { method: 'POST', body: payload }),
  updateProject: (projectId: string, payload: { name?: string; description?: string; project_type?: string; status?: ProjectStatus }) => request<Project>(`/projects/${projectId}`, { method: 'PATCH', body: payload }),
  deleteProject: (projectId: string) => request<void>(`/projects/${projectId}`, { method: 'DELETE' }),
  projectVersions: (projectId: string) => request<ProjectVersion[]>(`/projects/${projectId}/versions`),
  createProjectVersion: (projectId: string, payload: { version_summary?: string }) => request<ProjectVersion>(`/projects/${projectId}/versions`, { method: 'POST', body: payload }),
  generateRequirements: (payload: { project_id: string; idea: string }) => request<RequirementsGenerationResponse>('/ai/requirements/generate', { method: 'POST', body: payload }),
  generateUIUX: (payload: { project_id: string; architecture_id?: string | null; target_platform?: 'web' | 'mobile' | 'both'; design_preferences?: string[]; design_system_id?: string | null; generation_instructions?: string | null }, signal?: AbortSignal) => request<UIUXGenerationResponse>('/ai/uiux/generate', { method: 'POST', body: payload, signal }),
  requirements: (projectId: string, signal?: AbortSignal) => request<Requirement[]>(`/projects/${projectId}/requirements`, { signal }),
  requirement: (requirementId: string) => request<Requirement>(`/requirements/${requirementId}`),
  updateRequirement: (requirementId: string, payload: { title?: string; description?: string; priority?: Requirement['priority']; acceptance_criteria?: string[]; rationale?: string; assumptions?: string[] }) => request<Requirement>(`/requirements/${requirementId}`, { method: 'PATCH', body: payload }),
  approveRequirement: (requirementId: string) => request<Requirement>(`/requirements/${requirementId}/approve`, { method: 'POST' }),
  rejectRequirement: (requirementId: string, reason: string) => request<Requirement>(`/requirements/${requirementId}/reject`, { method: 'POST', body: { reason } }),
  agentRuns: (projectId: string, signal?: AbortSignal) => request<AgentRun[]>(`/projects/${projectId}/agent-runs`, { signal }),
  generateArchitecture: (payload: { project_id: string; architecture_name?: string }) => request<ArchitectureGenerationResponse>('/ai/architectures/generate', { method: 'POST', body: payload }),
  architectures: (projectId: string, signal?: AbortSignal) => request<ArchitectureRecord[]>(`/projects/${projectId}/architectures`, { signal }),
  architecture: (architectureId: string) => request<ArchitectureRecord>(`/architectures/${architectureId}`),
  diagrams: (projectId: string) => request<Diagram[]>(`/projects/${projectId}/diagrams`),
  diagram: (diagramId: string) => request<Diagram>(`/diagrams/${diagramId}`),
  updateDiagram: (diagramId: string, payload: { name: string; description: string | null; specification: Record<string, unknown>; mermaid_source: string | null; metadata_json: Record<string, unknown>; validation_results: Record<string, unknown>[] }) => request<Diagram>(`/diagrams/${diagramId}`, { method: 'PATCH', body: payload }),
  generateDiagram: (payload: { project_id: string; architecture_id: string; diagram_type: Exclude<DiagramType, 'architecture' | 'uml' | 'erd' | 'flowchart'>; title: string; description?: string }) => request<UMLDiagramGenerationResponse>('/ai/diagrams/generate', { method: 'POST', body: payload }),
  validateDiagram: (diagramId: string, specification?: Record<string, unknown>) => request<{ diagram_id: string; validation_results: UMLValidationResult }>(`/diagrams/${diagramId}/validate`, { method: 'POST', ...(specification ? { body: { specification } } : {}) }),
  diagramVersions: (diagramId: string) => request<DiagramVersion[]>(`/diagrams/${diagramId}/versions`),
  validateConsistency: (projectId: string, architectureId?: string) => request<ConsistencyValidationReport>(`/projects/${projectId}/consistency/validate`, { method: 'POST', body: { architecture_id: architectureId ?? null } }),
  consistencyReports: (projectId: string) => request<ConsistencyValidationRun[]>(`/projects/${projectId}/consistency/reports`),
  consistencyReport: (reportId: string) => request<ConsistencyValidationReport>(`/consistency/reports/${reportId}`),
  consistencyImpact: (projectId: string, payload: { requirement_id?: string; architecture_id?: string; component_id?: string }) => request<ConsistencyImpactReport>(`/projects/${projectId}/consistency/impact`, { method: 'POST', body: payload }),
  screenDesigns: (projectId: string, signal?: AbortSignal) => request<ScreenDesign[]>(`/projects/${projectId}/screens`, { signal }),
  screenDesign: (screenId: string) => request<ScreenDesign>(`/screens/${screenId}`),
  createScreenDesign: (projectId: string, payload: { name: string; description?: string | null; specification: ScreenDesignSpecification }) => request<ScreenDesign>(`/projects/${projectId}/screens`, { method: 'POST', body: payload }),
  updateScreenDesign: (screenId: string, payload: { name?: string; description?: string | null; specification?: ScreenDesignSpecification }) => request<ScreenDesign>(`/screens/${screenId}`, { method: 'PATCH', body: payload }),
  reviewScreenDesign: (screenId: string, payload: { status: 'draft' | 'under_review' | 'approved' | 'rejected'; review_comments?: string | null }) => request<ScreenDesign>(`/screens/${screenId}/review`, { method: 'POST', body: payload }),
  screenDesignVersions: (screenId: string, signal?: AbortSignal) => request<ScreenDesignVersion[]>(`/screens/${screenId}/versions`, { signal }),
  designSystem: (projectId: string, signal?: AbortSignal) => request<DesignSystem>(`/projects/${projectId}/design-system`, { signal }),
  createDesignSystem: (projectId: string, payload: { name: string; description?: string | null; specification?: DesignSystemSpecification }) => request<DesignSystem>(`/projects/${projectId}/design-system`, { method: 'POST', body: payload }),
  updateDesignSystem: (designSystemId: string, payload: { name?: string; description?: string | null; specification?: DesignSystemSpecification }) => request<DesignSystem>(`/design-systems/${designSystemId}`, { method: 'PATCH', body: payload }),
  reviewDesignSystem: (designSystemId: string, payload: { status: 'draft' | 'under_review' | 'approved' | 'rejected'; review_comments?: string | null }) => request<DesignSystem>(`/design-systems/${designSystemId}/review`, { method: 'POST', body: payload }),
  designSystemVersions: (designSystemId: string, signal?: AbortSignal) => request<DesignSystemVersion[]>(`/design-systems/${designSystemId}/versions`, { signal }),
  setDesignToken: (designSystemId: string, token: DesignToken) => request<DesignSystem>(`/design-systems/${designSystemId}/tokens/${encodeURIComponent(token.id)}`, { method: 'PUT', body: token }),
  deleteDesignToken: (designSystemId: string, tokenId: string) => request<void>(`/design-systems/${designSystemId}/tokens/${encodeURIComponent(tokenId)}`, { method: 'DELETE' }),
  userFlows: (projectId: string, signal?: AbortSignal) => request<UserFlow[]>(`/projects/${projectId}/flows`, { signal }),
  userFlow: (flowId: string, signal?: AbortSignal) => request<UserFlow>(`/flows/${flowId}`, { signal }),
  createUserFlow: (projectId: string, payload: { name: string; description?: string | null; specification: UserFlowSpecification }) => request<UserFlow>(`/projects/${projectId}/flows`, { method: 'POST', body: payload }),
  updateUserFlow: (flowId: string, payload: { name?: string; description?: string | null; specification?: UserFlowSpecification }) => request<UserFlow>(`/flows/${flowId}`, { method: 'PATCH', body: payload }),
  deleteUserFlow: (flowId: string) => request<void>(`/flows/${flowId}`, { method: 'DELETE' }),
  reviewUserFlow: (flowId: string, payload: { status: 'draft' | 'under_review' | 'approved' | 'rejected'; review_comments?: string | null }) => request<UserFlow>(`/flows/${flowId}/review`, { method: 'POST', body: payload }),
  userFlowVersions: (flowId: string, signal?: AbortSignal) => request<UserFlowVersion[]>(`/flows/${flowId}/versions`, { signal }),
  reviewArchitecture: (architectureId: string, payload: { status: ArchitectureRecord['status']; review_comments?: string | null }) => request<ArchitectureRecord>(`/architectures/${architectureId}`, { method: 'PATCH', body: payload }),
  createDiagram: (projectId: string, payload: { architecture_id?: string | null; name: string; diagram_type: DiagramType; description?: string | null; specification: Record<string, unknown> }) => request<Diagram>(`/projects/${projectId}/diagrams`, { method: 'POST', body: payload }),
  exportProject: (projectId: string) => request<Record<string, unknown>>(`/projects/${projectId}/export`),
  aiStatus: () => request<{ provider: string; configured: boolean; model: string }>('/ai/status'),
  validateUserFlow: (flowId: string, specification?: UserFlowSpecification) => request<FlowValidationResult>(`/flows/${flowId}/validate`, { method: 'POST', body: specification ? { specification } : {} }),
  services: () => request<ServiceItem[]>('/services'),
  createInquiry: (payload: { service_code: string; full_name: string; email: string; company?: string; budget?: string; timeline?: string; message: string }) => request<ServiceInquiry>('/inquiries', { method: 'POST', body: payload }),
  inquiries: () => request<ServiceInquiry[]>('/inquiries'),
  updateInquiry: (inquiryId: string, status: ServiceInquiry['status']) => request<ServiceInquiry>(`/inquiries/${inquiryId}`, { method: 'PATCH', body: { status } }),
  deleteInquiry: (inquiryId: string) => request<void>(`/inquiries/${inquiryId}`, { method: 'DELETE' }),
  convertInquiry: (inquiryId: string) => request<{ inquiry: ServiceInquiry; project: Project }>(`/inquiries/${inquiryId}/convert`, { method: 'POST', body: {} }),
  formalModels: (projectId: string) => request<FormalModel[]>(`/projects/${projectId}/formal-models`),
  createFormalModel: (projectId: string, payload: { name: string; description?: string; specification: StateMachineSpec }) => request<FormalModel>(`/projects/${projectId}/formal-models`, { method: 'POST', body: payload }),
  seedFormalModel: (projectId: string) => request<FormalModel>(`/projects/${projectId}/formal-models/seed`, { method: 'POST', body: {} }),
  checkFormalModel: (modelId: string, specification?: StateMachineSpec) => request<FormalModel>(`/formal-models/${modelId}/check`, { method: 'POST', body: specification ? { specification } : {} }),
  deleteFormalModel: (modelId: string) => request<void>(`/formal-models/${modelId}`, { method: 'DELETE' }),
  databaseSchema: (projectId: string) => request<DatabaseSchemaResponse>(`/projects/${projectId}/database-schema`),
  saveDatabaseSchema: (projectId: string, tables: DbTable[]) => request<DatabaseSchemaResponse>(`/projects/${projectId}/database-schema`, { method: 'PUT', body: { tables } }),
  seedDatabaseSchema: (projectId: string) => request<DatabaseSchemaResponse>(`/projects/${projectId}/database-schema/seed`, { method: 'POST', body: {} }),
  apiSpec: (projectId: string) => request<ApiSpecResponse>(`/projects/${projectId}/api-spec`),
  saveApiSpec: (projectId: string, endpoints: ApiEndpoint[]) => request<ApiSpecResponse>(`/projects/${projectId}/api-spec`, { method: 'PUT', body: { endpoints } }),
  seedApiSpec: (projectId: string) => request<ApiSpecResponse>(`/projects/${projectId}/api-spec/seed`, { method: 'POST', body: {} }),
  testCases: (projectId: string) => request<TestCasesResponse>(`/projects/${projectId}/test-cases`),
  createTestCase: (projectId: string, payload: Partial<TestCaseRecord> & { title: string }) => request<TestCaseRecord>(`/projects/${projectId}/test-cases`, { method: 'POST', body: payload }),
  updateTestCase: (testCaseId: string, payload: Partial<Pick<TestCaseRecord, 'status' | 'title' | 'expected_result'>>) => request<TestCaseRecord>(`/test-cases/${testCaseId}`, { method: 'PATCH', body: payload }),
  deleteTestCase: (testCaseId: string) => request<void>(`/test-cases/${testCaseId}`, { method: 'DELETE' }),
  generateTestCases: (projectId: string) => request<TestCasesResponse & { created: TestCaseRecord[] }>(`/projects/${projectId}/test-cases/generate`, { method: 'POST', body: {} }),
  security: (projectId: string) => request<SecurityResponse>(`/projects/${projectId}/security`),
  scanSecurity: (projectId: string) => request<SecurityResponse>(`/projects/${projectId}/security/scan`, { method: 'POST', body: {} }),
  createSecurityFinding: (projectId: string, payload: { title: string; category: SecurityFinding['category']; severity: SecurityFinding['severity']; recommendation?: string; evidence?: string }) => request<SecurityFinding>(`/projects/${projectId}/security/findings`, { method: 'POST', body: payload }),
  updateSecurityFinding: (findingId: string, status: SecurityFinding['status']) => request<SecurityFinding>(`/security/findings/${findingId}`, { method: 'PATCH', body: { status } }),
  deleteSecurityFinding: (findingId: string) => request<void>(`/security/findings/${findingId}`, { method: 'DELETE' }),
};

export type ServiceItem = { code: string; slug: string; title: string; description: string; cta: string; deliverables: string[] };
export type ServiceInquiry = { id: string; user_id: string | null; service_code: string; service_title: string; full_name: string; email: string; company: string | null; budget: string | null; timeline: string | null; message: string; status: 'new' | 'in_review' | 'scheduled' | 'closed'; project_id: string | null; created_at: string; updated_at: string };
export type StateTransition = { from: string; event: string; to: string; guard?: string | null };
export type StateMachineSpec = { states: string[]; initial_state: string; terminal_states: string[]; forbidden_states: string[]; transitions: StateTransition[] };
export type ModelCheckResult = { status: 'passed' | 'failed' | 'warning'; reachable_states: string[]; unreachable_states: string[]; deadlock_states: string[]; violations: { type: string; state: string; message: string; trace: string[] }[]; warnings: string[]; checked_at: string };
export type FormalModel = { id: string; project_id: string; name: string; description: string | null; specification: StateMachineSpec; last_check: ModelCheckResult | null; created_at: string; updated_at: string };
export type DbColumn = { name: string; data_type: string; primary_key: boolean; nullable: boolean; unique: boolean; default_value?: string | null; references?: string | null };
export type DbTable = { name: string; description?: string | null; columns: DbColumn[] };
export type DatabaseSchemaResponse = { project_id: string; tables: DbTable[]; updated_at: string; analysis: { status: 'valid' | 'warning' | 'invalid'; errors: string[]; warnings: string[]; sql_ddl: string; mermaid_erd: string } };
export type ApiEndpoint = { id: string; method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'; path: string; summary: string; tag: string; auth_required: boolean; request_body_hint?: string | null; response_codes: number[]; linked_requirement_codes: string[] };
export type ApiSpecResponse = { project_id: string; endpoints: ApiEndpoint[]; updated_at: string; analysis: { status: 'valid' | 'warning' | 'invalid'; errors: string[]; warnings: string[]; openapi: Record<string, unknown> } };
export type TestCaseRecord = { id: string; project_id: string; code: string; title: string; level: 'unit' | 'integration' | 'e2e' | 'performance'; priority: 'critical' | 'high' | 'medium' | 'low'; preconditions: string; steps: string[]; expected_result: string; status: 'draft' | 'passed' | 'failed' | 'blocked'; linked_requirement_codes: string[]; created_at: string; updated_at: string };
export type TestCasesResponse = { cases: TestCaseRecord[]; coverage: { total_cases: number; passed: number; failed: number; blocked: number; draft: number; pass_rate: number; total_requirements: number; covered_requirements: number; requirement_coverage_pct: number; uncovered_requirement_codes: string[] } };
export type SecurityFinding = { id: string; project_id: string; title: string; category: 'authentication' | 'authorization' | 'data_protection' | 'input_validation' | 'transport' | 'operations'; severity: 'critical' | 'high' | 'medium' | 'low'; recommendation: string; evidence: string; source: 'automated' | 'manual'; status: 'open' | 'mitigated' | 'accepted'; created_at: string; updated_at: string };
export type SecurityResponse = { findings: SecurityFinding[]; summary: { total: number; open: number; mitigated: number; critical: number; high: number } };

