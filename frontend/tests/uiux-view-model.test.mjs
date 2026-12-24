import test from 'node:test';
import assert from 'node:assert/strict';
import { ApiError } from '../src/services/apiError.ts';
import {
  canGenerateUIUX,
  filterScreenDesigns,
  formatUIUXError,
  isSafeHexColor,
  navigationLinks,
  screenCounts,
  uiuxStudioSections,
} from '../src/features/uiux/viewModel.ts';

function screen(overrides = {}) {
  const base = {
    id: 'screen-a',
    project_id: 'project-a',
    architecture_id: null,
    name: 'Account overview',
    description: 'Review account activity',
    screen_type: 'dashboard',
    platform: 'responsive_web',
    specification: {
      metadata: { screen_type: 'dashboard', platform: 'responsive_web' },
      viewport: { width: 1440, height: 900, unit: 'px', orientation: 'any' },
      navigation_references: [],
    },
    version: 1,
    status: 'draft',
    created_by: 'user-a',
    agent_run_id: null,
    reviewed_by: null,
    review_comments: null,
    approved_at: null,
    rejected_at: null,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
  };
  return { ...base, ...overrides };
}

test('screen gallery model searches descriptions and combines status and platform filters', () => {
  const screens = [
    screen(),
    screen({
      id: 'screen-b',
      name: 'Sign in',
      description: 'Authenticate securely',
      platform: 'ios',
      status: 'approved',
      updated_at: '2026-02-01T00:00:00Z',
    }),
  ];

  assert.deepEqual(filterScreenDesigns(screens, {
    query: 'SECURE',
    status: 'approved',
    platform: 'ios',
    sort: 'recent',
  }).map((item) => item.id), ['screen-b']);
  assert.deepEqual(filterScreenDesigns(screens, {
    query: 'missing',
    status: 'all',
    platform: 'all',
    sort: 'recent',
  }), []);
});

test('screen overview counts actual statuses and platform distribution', () => {
  const counts = screenCounts([
    screen(),
    screen({ id: 'screen-b', status: 'approved', platform: 'ios' }),
    screen({ id: 'screen-c', status: 'under_review', platform: 'ios' }),
  ]);
  assert.equal(counts.total, 3);
  assert.equal(counts.drafts, 1);
  assert.equal(counts.approved, 1);
  assert.deepEqual(counts.platforms, { responsive_web: 1, ios: 2 });
});

test('flow overview retains stored transitions and labels unresolved targets explicitly', () => {
  const source = screen({
    specification: {
      metadata: { screen_type: 'dashboard', platform: 'responsive_web' },
      viewport: { width: 1440, height: 900, unit: 'px', orientation: 'any' },
      navigation_references: [{
        id: 'go-settings',
        target_screen_id: 'screen-b',
        label: 'Settings',
        trigger: 'Select settings',
        condition: null,
        allowed_user_roles: ['admin'],
      }],
    },
  });
  const knownTarget = screen({ id: 'screen-b', name: 'Settings' });
  const [known] = navigationLinks([source, knownTarget]);
  assert.equal(known.sourceName, 'Account overview');
  assert.equal(known.targetName, 'Settings');
  assert.deepEqual(known.allowedUserRoles, ['admin']);

  const [unknown] = navigationLinks([source]);
  assert.equal(unknown.targetName, 'Unknown screen (screen-b)');
});

test('studio navigation exposes the implemented workspace sections', () => {
  assert.deepEqual(uiuxStudioSections.map(({ id }) => id), [
    'overview', 'discovery', 'screens', 'designer', 'generation', 'design-system', 'flows',
    'validation', 'collaboration', 'handoff', 'versions',
  ]);
});

test('generation is enabled only for permitted roles with approved requirements and no active request', () => {
  assert.equal(canGenerateUIUX('editor', 1, false), true);
  assert.equal(canGenerateUIUX('viewer', 2, false), false);
  assert.equal(canGenerateUIUX('owner', 0, false), false);
  assert.equal(canGenerateUIUX('admin', 2, true), false);
});

test('generation failures preserve useful authorization, prerequisite, validation and provider feedback', () => {
  assert.match(formatUIUXError(new ApiError(403, 'Forbidden'), ''), /permission/);
  assert.match(formatUIUXError(new ApiError(409, 'Conflict'), ''), /approved requirement/);
  assert.equal(
    formatUIUXError(new ApiError(422, 'Invalid', { findings: [{ message: 'Unknown token reference.' }] }), ''),
    'Unknown token reference.',
  );
  assert.match(formatUIUXError(new ApiError(429, 'Rate limit'), ''), /quota/);
  assert.match(formatUIUXError(new ApiError(504, 'Provider timeout'), ''), /Provider timeout/);
  assert.match(formatUIUXError(new ApiError(500, 'Internal server error'), ''), /administrator/);
});

test('only backend-schema hexadecimal colors qualify for inline swatches', () => {
  assert.equal(isSafeHexColor('#AABBCC'), true);
  assert.equal(isSafeHexColor('#AABBCCDD'), true);
  assert.equal(isSafeHexColor('url(javascript:alert(1))'), false);
  assert.equal(isSafeHexColor('red'), false);
});
