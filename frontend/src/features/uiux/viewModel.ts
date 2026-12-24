import type { ScreenDesign, ScreenPlatform, WorkspaceRole } from '../../services/api';

export type UIUXStudioSection =
  | 'overview'
  | 'discovery'
  | 'screens'
  | 'designer'
  | 'generation'
  | 'design-system'
  | 'flows'
  | 'validation'
  | 'collaboration'
  | 'handoff'
  | 'versions';
export type ScreenStatusFilter = 'all' | ScreenDesign['status'];
export type ScreenPlatformFilter = 'all' | ScreenPlatform;
export type ScreenSort = 'recent' | 'name' | 'version';
export const uiuxStudioSections: { id: UIUXStudioSection; label: string }[] = [
  { id: 'overview', label: 'Overview' },
  { id: 'discovery', label: 'Discovery' },
  { id: 'screens', label: 'Screens' },
  { id: 'designer', label: 'Designer' },
  { id: 'generation', label: 'AI generation' },
  { id: 'design-system', label: 'Design system' },
  { id: 'flows', label: 'User flows' },
  { id: 'validation', label: 'Validation' },
  { id: 'collaboration', label: 'Collaboration' },
  { id: 'handoff', label: 'Handoff' },
  { id: 'versions', label: 'Versions' },
];

export type ScreenFilters = {
  query: string;
  status: ScreenStatusFilter;
  platform: ScreenPlatformFilter;
  sort: ScreenSort;
};

export function filterScreenDesigns(screens: ScreenDesign[], filters: ScreenFilters): ScreenDesign[] {
  const query = filters.query.trim().toLocaleLowerCase();
  return screens
    .filter((screen) => {
      const matchesQuery = !query
        || [screen.name, screen.description ?? '', screen.screen_type].some((value) =>
          value.toLocaleLowerCase().includes(query));
      return matchesQuery
        && (filters.status === 'all' || screen.status === filters.status)
        && (filters.platform === 'all' || screen.platform === filters.platform);
    })
    .sort((left, right) => {
      if (filters.sort === 'name') return left.name.localeCompare(right.name);
      if (filters.sort === 'version') return right.version - left.version || right.updated_at.localeCompare(left.updated_at);
      return right.updated_at.localeCompare(left.updated_at);
    });
}

export function screenCounts(screens: ScreenDesign[]) {
  const platforms = screens.reduce<Partial<Record<ScreenPlatform, number>>>((counts, screen) => {
    counts[screen.platform] = (counts[screen.platform] ?? 0) + 1;
    return counts;
  }, {});
  return {
    total: screens.length,
    drafts: screens.filter((screen) => screen.status === 'draft').length,
    approved: screens.filter((screen) => screen.status === 'approved').length,
    platforms,
  };
}

export function platformLabel(platform: ScreenPlatform): string {
  return platform.replace('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function navigationLinks(screens: ScreenDesign[]) {
  const byId = new Map(screens.map((screen) => [screen.id, screen.name]));
  return screens.flatMap((screen) => (screen.specification.navigation_references ?? []).map((reference) => ({
    sourceId: screen.id,
    sourceName: screen.name,
    targetId: reference.target_screen_id,
    targetName: byId.get(reference.target_screen_id) ?? `Unknown screen (${reference.target_screen_id})`,
    label: reference.label,
    trigger: reference.trigger,
    condition: reference.condition,
    allowedUserRoles: reference.allowed_user_roles,
  })));
}

export function canGenerateUIUX(
  role: WorkspaceRole | null | undefined,
  approvedRequirementCount: number,
  generating: boolean,
): boolean {
  return !generating
    && approvedRequirementCount > 0
    && (role === 'owner' || role === 'admin' || role === 'editor');
}

export function isSafeHexColor(value: string): boolean {
  return /^#[\da-f]{6}(?:[\da-f]{2})?$/i.test(value);
}

export function formatUIUXError(error: unknown, fallback: string): string {
  if (!isApiError(error)) return error instanceof Error ? error.message : fallback;
  if (error.status === 401) return 'Your session may have expired. Sign in again to continue.';
  if (error.status === 403) return 'You do not have permission to access this project or start generation.';
  if (error.status === 404) return 'The project or requested design resource could not be found.';
  if (error.status === 409) return 'Generation requires at least one approved requirement. Review requirements and try again.';
  if (error.status === 422) {
    if (typeof error.detail === 'object' && error.detail !== null && 'findings' in error.detail) {
      const findings = error.detail.findings;
      if (Array.isArray(findings)) {
        const messages = findings.flatMap((finding) => typeof finding === 'object' && finding !== null && 'message' in finding && typeof finding.message === 'string' ? [finding.message] : []);
        if (messages.length) return messages.join(' ');
      }
    }
    return error.message || 'The generated design did not pass validation.';
  }
  if (error.status === 429) return 'The AI provider is rate limited or out of quota. Wait and try again.';
  if (error.status === 502 || error.status === 503 || error.status === 504) return error.message || 'The AI provider is temporarily unavailable. Try again later.';
  if (error.status >= 500) return 'The server could not complete the request. Try again or contact your administrator.';
  return error.message || fallback;
}

function isApiError(error: unknown): error is Error & { status: number; detail: unknown } {
  return error instanceof Error
    && 'status' in error
    && typeof error.status === 'number'
    && 'detail' in error;
}
