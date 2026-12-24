# Zral AI

Zral AI is an engineering design platform for turning software ideas into clear, professional specifications with collaborative AI agents.

## Project structure

- `frontend/` — React, TypeScript, Vite and Tailwind CSS dashboard.
- `backend/` — FastAPI service, PostgreSQL persistence, SQLAlchemy models and Alembic migrations.

## Run the frontend

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

The frontend runs at `http://localhost:5173`.

## Run the backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

The API runs at `http://localhost:8000`, with health checks at `/api/v1/health` and `/api/v1/`.

## PostgreSQL setup and migrations

Create a dedicated PostgreSQL database and user, then set `DATABASE_URL` in `backend/.env`:

```sql
CREATE USER zral_user WITH PASSWORD 'use-a-local-secret';
CREATE DATABASE zral_ai OWNER zral_user;
```

Use a URL such as `postgresql+psycopg://zral_user:use-a-local-secret@localhost:5432/zral_ai`. Set `APP_ENV` and a local `SECRET_KEY` as well. Do not commit `backend/.env`.

Run the initial migration from the backend directory:

```bash
alembic upgrade head
```

To revert the initial migration:

```bash
alembic downgrade base
```

The API health endpoint executes `SELECT 1` against PostgreSQL. It returns HTTP 200 only when the check succeeds and HTTP 503 with a non-sensitive unavailable status otherwise. No database connection is reported until PostgreSQL is actually reachable.

## Backend tests

```bash
cd backend
pytest
```

Set `TEST_DATABASE_URL` to a dedicated test database to enable the connectivity test. Never point it at production.

## Authentication and workspace management

Phase 1.3 adds bearer-token authentication and workspace membership management.

The backend hashes passwords with Argon2, stores only password hashes, and signs short-lived JWT access tokens with `SECRET_KEY`. Configure these variables in `backend/.env`:

```dotenv
SECRET_KEY=replace-with-a-long-random-secret
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
```

Register and log in with JSON requests:

```bash
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"full_name":"Ada Lovelace","email":"ada@example.com","password":"a-strong-password"}'

curl -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"ada@example.com","password":"a-strong-password"}'
```

Swagger UI and other OAuth2 clients should use the form-based token endpoint. It
uses the OAuth2 `username` field for the email address and returns the same
`access_token`, `token_type` and `expires_in` response as JSON login:

```bash
curl -X POST http://localhost:8000/api/v1/auth/token \
  -H 'Content-Type: application/x-www-form-urlencoded' \
  -d 'username=ada%40example.com&password=a-strong-password'
```

The JSON endpoint remains available for the browser client at
`POST /api/v1/auth/login`; the OAuth2 form endpoint is
`POST /api/v1/auth/token`. Both authenticate through the same service and
produce the same short-lived JWT.

Use the returned access token as a bearer token for `/api/v1/auth/me` and the workspace endpoints. Registration creates one personal workspace and makes the new user its owner. Workspace membership and role checks are enforced by the backend; owners, admins, editors and viewers receive different permissions.

For example, list and create workspaces with the token:

```bash
curl http://localhost:8000/api/v1/workspaces \
  -H "Authorization: Bearer $ACCESS_TOKEN"

curl -X POST http://localhost:8000/api/v1/workspaces \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"name":"Product Design","workspace_type":"team","description":"Engineering collaboration"}'
```

The current browser client keeps the access token in `sessionStorage` and removes it on logout. This limits persistence after the browser session ends, but JavaScript-readable bearer tokens remain exposed to an XSS attack. HttpOnly cookies with CSRF protection are a future hardening option. The logout endpoint documents client-side token disposal only; it does not claim server-side JWT revocation.

## Project management

Projects are scoped to workspaces. Every project stores its creator, project type, lifecycle status, timestamps and restrictive foreign keys. Project access is resolved by joining the project workspace to the authenticated user’s workspace membership, so guessed project IDs do not expose another workspace’s data.

Endpoints:

- `POST /api/v1/projects` — create a draft project; owners, admins and editors may create projects.
- `GET /api/v1/projects` — list accessible projects with `workspace_id`, `status`, `project_type`, `search`, `page` and `page_size` filters.
- `GET /api/v1/projects/{project_id}` — retrieve an accessible project.
- `PATCH /api/v1/projects/{project_id}` — update project details; owners, admins and editors may update.
- `DELETE /api/v1/projects/{project_id}` — owner/admin deletion only; dependent artifacts block deletion and require archiving.
- `POST /api/v1/projects/{project_id}/versions` — create an immutable snapshot; owners, admins and editors may create versions.
- `GET /api/v1/projects/{project_id}/versions` and `GET /api/v1/projects/{project_id}/versions/{version_id}` — read version history; all workspace members may read.

The lifecycle is `draft → active → completed → archived`, with `active → archived` and `archived → active` also supported. Unsupported transitions return a validation error. Each version locks its project row while selecting the next number and also relies on the database uniqueness constraint `(project_id, version_number)`. Snapshots contain current project metadata and any existing requirements, diagrams and specifications; future engineering studios are represented as empty or null fields and do not fabricate artifacts.

The project UI is available at `/projects` and `/projects/{project_id}`. It uses the real API, includes workspace/status/search filters, permission-aware backend controls, project editing, safe deletion confirmation, and immutable version history. Engineering studios on the details page are explicitly marked “Coming soon.”

Create a project and then snapshot it with the bearer token:

```bash
curl -X POST http://localhost:8000/api/v1/projects \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"workspace_id":"WORKSPACE_UUID","name":"Atlas Mobile","project_type":"web_application","description":"Logistics planning platform"}'

curl -X POST http://localhost:8000/api/v1/projects/PROJECT_UUID/versions \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"version_summary":"Initial project definition"}'
```

The project response includes `status: "draft"`; a version response includes its immutable `version_number`, `created_by`, `version_summary`, and JSON `snapshot`.

Project listing supports `workspace_id`, `status`, `search` (project name),
`project_type`, and either `limit`/`offset` or the compatible `page`/`page_size`
pagination parameters. Project creation creates an immutable initial snapshot
as version 1. Owners and admins can delete projects; deletion is rejected when
engineering artifacts exist, in which case the project should be archived.

## Validation

```bash
cd frontend && npm run build
cd backend && python -m compileall app && pytest
```

Phase 1.2 adds PostgreSQL persistence and migrations. Phase 1.3 adds authentication and workspace management. Phase 1.4 adds project management and immutable version snapshots. Phase 2.0 adds the Requirements Engineering Agent.

## Phase 2.0 — Requirements Engineering Agent

Phase 2.0 adds a backend-only OpenAI integration and a Requirements Studio at
`/projects/{project_id}/requirements`. Configure the provider in
`backend/.env` (never commit this file):

```dotenv
OPENAI_API_KEY=your_openai_api_key_here
OPENAI_MODEL=gpt-4o-mini
OPENAI_TIMEOUT_SECONDS=60
```

The API key is read only by the backend. If it is not configured, the API and
all non-AI features still start and work; generation returns a clear
configuration error.

The generation workflow is:

1. An authorized project member submits a project idea.
2. The Requirements Engineering Agent sends the idea as untrusted data to the
   configured provider.
3. The structured response is validated with Pydantic and deterministic
   engineering checks.
4. Requirements and the agent run are stored transactionally in PostgreSQL.
5. Requirements remain unapproved until a permitted human reviews them.

Phase 2 endpoints:

- `POST /api/v1/ai/requirements/generate` — generate requirements for a project.
- `GET /api/v1/projects/{project_id}/requirements` — list project requirements.
- `GET /api/v1/requirements/{requirement_id}` — retrieve one requirement.
- `PATCH /api/v1/requirements/{requirement_id}` — edit requirement content.
- `POST /api/v1/requirements/{requirement_id}/approve` — approve eligible output.
- `POST /api/v1/requirements/{requirement_id}/reject` — reject with a reason.
- `GET /api/v1/projects/{project_id}/agent-runs` — view agent execution history.

Requirement lifecycle states distinguish `ai_generated`, `validated`,
`human_review`, `needs_clarification`, `needs_revision`, `approved`, and
`rejected`. Deterministic validation reports `valid`, `warning`, `invalid`, or
`needs_clarification`; these checks identify observable issues but do not prove
formal correctness. AI output is never automatically approved, and viewers
cannot edit, approve, reject, or generate requirements.

Known limitations: provider output quality depends on the configured model;
concurrent PostgreSQL migration and integration checks require a reachable
dedicated database; formal verification and revision-request automation are
not implemented in Phase 2.0.

## Phase 3.2 — AI Architecture Generation Engine

Architecture generation consumes only requirements whose lifecycle status is
`approved`. An owner, admin, or editor submits an architecture name to
`POST /api/v1/ai/architectures/generate` with `{ "project_id": "UUID",
"architecture_name": "System Architecture" }`. The backend sends the project
context and the complete approved requirement set to the configured provider;
API keys are never sent to the frontend.

The provider response is validated by strict Pydantic models and then checked
deterministically for required fields, component uniqueness and
responsibilities, dependency/interface/data-flow references, requirement-ID
traceability, and correct assumption/risk/decision classifications. Invalid
output is rejected without saving an architecture. Successful output is saved
as a new `draft` architecture version and linked to an `AgentRun`; previously
approved architectures are never overwritten. Generation is never automatic
approval.

The related read endpoints are `GET /api/v1/projects/{project_id}/architectures`
and `GET /api/v1/architectures/{architecture_id}`. Viewers can read project
architectures but cannot generate or edit them. Provider configuration remains
backend-only:

```dotenv
OPENAI_API_KEY=your_openai_api_key_here
OPENAI_MODEL=gpt-4o-mini
OPENAI_TIMEOUT_SECONDS=60
```

Tests inject deterministic mock providers and do not call OpenAI. Known
limitations are that recommendations are advisory, stakeholder confirmation
is still required for unresolved decisions, and deterministic checks do not
formally prove architecture correctness or operational suitability. The
Architecture Studio UI is intentionally deferred to a later phase.

## Phase 3.1 — Architecture and UML foundation

Phase 3.1 adds the persistence and API foundation for the Architecture and UML
Design Studio. Architectures belong to projects and store structured
specifications, component definitions, technology recommendations, assumptions,
risks, validation results and review metadata. Diagrams belong to projects and
may reference an architecture; their structured specification is the source of
truth, with Mermaid text supported as an optional rendering source.

Design endpoints are available to authenticated workspace members:

- `POST|GET /api/v1/projects/{project_id}/architectures`
- `GET|PATCH /api/v1/architectures/{architecture_id}`
- `POST|GET /api/v1/projects/{project_id}/diagrams`
- `GET|PATCH /api/v1/diagrams/{diagram_id}`

All reads are restricted to project workspace members. Owners, admins and
editors may create or edit designs; viewers are read-only. Design records begin
in `draft`; changing a design explicitly to `approved` or `rejected` records
the reviewing user and timestamp. No AI generation or automatic approval is
implemented in Phase 3.1. Existing legacy diagram source and metadata columns
are preserved while the new migration adds structured editable fields and
restrictive foreign keys.

## Phase 3.4 — UML Diagram Generation Engine

Phase 3.4 generates renderer-independent, structured UML diagrams from a
project's approved requirements and a selected project architecture. Supported
types are use case, class, sequence, activity, component, and deployment.
Generation treats project content as untrusted data, preserves exact source
requirement and architecture IDs, records assumptions and clarification
questions, and stores every generated diagram as a `draft`.

Endpoints:

- `POST /api/v1/ai/diagrams/generate` — generate a typed UML diagram from an
  approved requirement set and architecture.
- `GET /api/v1/projects/{project_id}/diagrams` and
  `GET /api/v1/diagrams/{diagram_id}` — list and retrieve diagrams.
- `PATCH /api/v1/diagrams/{diagram_id}` — update a diagram through the existing
  draft/review workflow; cross-project architecture links are rejected.
- `POST /api/v1/diagrams/{diagram_id}/validate` — rerun deterministic checks.
- `GET /api/v1/diagrams/{diagram_id}/versions` — retrieve immutable snapshots.

Validation rejects malformed type-specific structures, duplicate identifiers,
unknown relationship endpoints, invalid activity branches, invalid component
interface references, missing or unknown requirement traceability, and
architecture mismatches. It can return `valid`, `warning`, `invalid`, or
`needs_clarification`; a passing structural result is not formal proof of
correctness. Mermaid is rendered server-side from validated structured data,
with user-controlled labels escaped. API credentials remain backend-only and
provider failures are returned without secrets or stack traces.

Diagram history is stored in the additive `0005_diagram_versions` migration.
Legacy diagram fields, including `source_code` and `metadata`, are preserved.
Phase 3.4 does not provide formal UML verification or automatic approval.

## Phase 3.6 — Architecture and UML consistency validation

The consistency engine runs deterministic, rule-based checks over the project's
current requirements, saved architectures and diagrams. It complements the
existing architecture and UML validators and does not use an LLM to decide
whether artifacts are consistent.

Validation categories:

- Requirements-to-architecture coverage and traceability.
- Architecture-to-UML references and type-specific structure for use case,
  class, sequence, activity, component and deployment diagrams.
- Requirements-to-UML traceability.
- Component identifiers, dependencies, responsibilities, orphan records and
  dependency cycles (cycles are flagged for review, not automatically rejected).
- Interface and data-flow endpoint and requirement references.
- Security and non-functional requirement representation, using keyword-based
  signals to identify areas that need stakeholder clarification.

The maintainable rule registry is `backend/app/services/consistency_validation.py`
(`VALIDATION_RULES`). Each entry declares an ID, name, description, category,
severity, applicable artifact types and an independently callable evaluator.
Findings use strict typed schemas in `backend/app/schemas/consistency.py` and
report `critical`, `error`, `warning` or `info` severity, with `passed`,
`failed`, `warning` or `needs_clarification` status.

Endpoints:

- `POST /api/v1/projects/{project_id}/consistency/validate` — run and persist a
  report; owners, admins and editors only. An optional `architecture_id`
  selects a saved architecture; otherwise the latest saved version is used.
- `GET /api/v1/projects/{project_id}/consistency/reports` — list report
  summaries for project members.
- `GET /api/v1/consistency/reports/{report_id}` — retrieve a full report after
  project membership authorization.
- `POST /api/v1/projects/{project_id}/consistency/impact` — analyze explicit
  impacts for a requirement or component; project members may run this
  read-only analysis.

Reports are persisted in the additive `0006_consistency_validation_runs`
migration. A report contains its run, project, architecture and initiator IDs,
timestamp, status, artifact versions, category results, findings and coverage
report. A snapshot of requirement statuses/approval timestamps, architecture
versions/statuses and diagram versions/statuses/links is retained. Retrieval
compares the snapshot with the current project artifacts and marks the report
stale when they differ; historical findings are not rewritten.

Coverage counts only requirements currently in the approved state. An
approved requirement is fully represented when its traceability resolves to at
least one existing architecture component with a recorded responsibility. A
mapping with unresolved targets or missing component responsibility is partial;
no mapping is uncovered. The displayed percentage is the number of fully
represented approved requirements divided by the total approved requirements.
It is `null` when no requirements are approved. Neither a link nor this
percentage proves that a requirement is satisfied.

Initial change-impact analysis follows explicit requirement/component links,
diagram component references, and interface/data-flow endpoints. Declared
one-hop dependencies are shown as potential impacts; transitive effects are
not computed, and no downstream artifact is changed automatically.

Known limitations: deployment architectures currently store an approach and
technologies rather than structured deployment nodes, so node-level deployment
consistency cannot be verified. Security and non-functional checks use
keyword-based heuristics and report missing/ambiguous representation for human
review; they do not measure design adequacy, perform penetration testing,
certify security, or formally verify system behavior. Passing validation is
not a correctness guarantee.

## Phase 4.1 — UI/UX data foundation

Phase 4.1 provides persistent, project-scoped UI/UX design data. It does not
include a visual screen editor or an AI UI/UX generation engine. A
`ScreenDesign` stores one screen's name, platform and strict structured
specification. The specification includes viewport and screen metadata, layout
regions, component references, content and interactions, project-local
navigation references, responsive behavior, accessibility considerations,
source requirement IDs, an optional source architecture ID, and assumptions.
The backend verifies that requirement, architecture and navigation references
belong to the same project and that internal specification references resolve.

Each project may have one `DesignSystem`. Its JSON specification is validated
as structured color (including optional dark values), typography, spacing,
border-radius, shadow and breakpoint tokens, component conventions, and
accessibility constraints. Tokens are embedded in that specification rather
than stored in a separate table. Arbitrary additional fields and executable
content are rejected.

Both artifact types begin in `draft`. Content and token mutations are limited
to drafts. Owners, admins and editors may create/edit drafts and record human
review decisions; a reviewer can move a draft into review, approve or reject
it, and rejected designs can be returned to draft for revision. Approved
designs cannot be reviewed again through these routes. All workspace project
members, including viewers, may read accessible designs. Creator/reviewer
fields follow the existing design workflow. No automatic approval or AI
generation is provided.

Every creation and accepted update writes an immutable, artifact-local version
snapshot with its version number, creator and timestamp. The additive
`0007_uiux_foundation` migration creates screen, design-system and version
tables without altering prior migrations. The design system has a unique
project constraint. Screens may reference an architecture through a
restrictive foreign key; source requirement IDs and screen navigation
references are validated at service boundaries and retained in the structured
specification.

Endpoints (all prefixed by `/api/v1`):

- `POST|GET /projects/{project_id}/screens` — create/list project screens.
- `GET|PATCH /screens/{screen_id}` — retrieve/update a draft screen.
- `POST /screens/{screen_id}/review` — submit for review, approve or reject
  with an authenticated human reviewer.
- `GET /screens/{screen_id}/versions` — list immutable screen snapshots.
- `POST|GET /projects/{project_id}/design-system` — create/retrieve the
  project's design system (creation conflicts if one already exists).
- `PATCH /design-systems/{design_system_id}` — update a draft design system.
- `POST /design-systems/{design_system_id}/review` — submit for review, approve
  or reject with an authenticated human reviewer.
- `GET /design-systems/{design_system_id}/versions` — list immutable snapshots.
- `PUT|DELETE /design-systems/{design_system_id}/tokens/{token_id}` — add or
  replace a validated token, or delete an existing token from a draft system.

The frontend API client exposes typed requests and responses for these routes;
the existing project UI is otherwise unchanged. Known limitations: project
authorization follows the existing workspace membership model; version
history is read-only and there is no restore, delete, approval UI, design
token cross-reference system, visual editing, or optimistic concurrency token
in this phase. A cross-project identifier is reported as a missing reference
without disclosing whether that foreign artifact exists.
New project-version snapshots include the current screen designs and design
system, and project deletion remains blocked while either artifact exists.

## Phase 4.2 — AI UI/UX generation

`backend/app/agents/uiux_agent.py` uses the existing `AIProvider` protocol and
OpenAI provider configuration. Generation accepts a project, optional
same-project architecture and design-system IDs, target platform (`web`,
`mobile` or `both`), design preferences, and optional instructions. The
service loads only requirements whose status is `approved`; no unapproved
requirement is supplied as functional input. Project descriptions, requirement
content, architecture, design preferences and instructions are framed as
untrusted JSON data. Credentials stay in the backend provider configuration.

The strict output schema extends the Phase 4.1 screen specification with
screen purpose and role goals, typed component properties, app states,
validation behavior, navigation conditions/role restrictions, and temporary
screen keys. The service maps generated navigation keys to persisted screen
UUIDs and stores the existing canonical screen specification; it does not
replace Phase 4.1 models. The component vocabulary includes navigation bars,
sidebars, headers, cards, tables, forms, inputs, buttons, dialogs, modals,
tabs, charts, pagination, search, filters, alerts, notifications,
breadcrumbs, empty states and loading indicators. Unsupported names and
component/property combinations produce deterministic warnings rather than
being silently accepted as supported.

An existing project design system is included in the agent context (or a
requested design-system ID is checked against the project). Its tokens and
component conventions are passed through, and referenced token IDs are
validated. Generation never creates or overwrites a design system. Without
one, the generated specs and report identify styling values as recommendations
that require confirmation.

`backend/app/services/uiux_validation.py` performs deterministic checks for
screen and navigation identifiers, requirement and architecture references,
component vocabulary/properties, layout references, interaction coverage,
application states, responsive target coverage, accessibility guidance,
design-token references and disconnected journeys. Results are `valid`,
`warning`, `invalid` or `needs_clarification`. Missing architecture context,
uncovered approved requirements and incomplete cross-platform coverage are
reported as clarification needs. Passing these checks is not proof of
usability, accessibility compliance or correctness.

Endpoint:

- `POST /api/v1/ai/uiux/generate` — generate screen drafts and a structured
  validation report. A clarification response contains questions and no
  screens; it does not fabricate a fallback. Generated screens are saved as
  `draft`, linked to their `AgentRun`, source requirement IDs and optional
  architecture, and recorded with immutable version 1 snapshots. Existing
  screen list/detail/version routes provide retrieval.

Owners, admins and editors may initiate generation; viewers receive `403`.
Cross-project architecture/design-system identifiers return `404`. Requests
without approved requirements return `409`; malformed provider output and
deterministic structural failures return safe `502`/`422` errors as
appropriate. Missing provider configuration, authentication failure, rate
limits/quota exhaustion, timeout and provider unavailability are mapped to
safe `503`/`502`/`429`/`504` responses. Failed runs store safe error names,
not provider credentials or raw exception messages.

Generation writes all screen drafts and their version snapshots in one
database transaction after validation; failed generation/persistence does not
leave a partially saved screen set. AgentRun records retain the initiator,
approved requirement IDs, selected context, status, timestamps and generated
screen references. No database migration was needed because Phase 4.1 already
stores the specifications, provenance and version snapshots as JSONB-backed
records. The frontend change is limited to typed API request/response support;
there is no UI/UX Studio or visual editor in this phase.

Known limitations: automated tests mock the provider, so they do not establish
live-provider availability or output quality. Architecture alignment is
limited to the selected architecture reference and supplied component
context; screen-level architecture component mapping is not represented by the
Phase 4.1 canonical schema. Accessibility and usability checks are
recommendations, not a WCAG evaluation. Unsupported component names are
reported as warnings and may remain in a draft for human review.

## Phase 4.3 — UI/UX Studio

The authenticated frontend route `/projects/{project_id}/uiux` provides a
project-scoped design workspace. It uses the existing API client and session
authentication, and loads the project, screens, requirements, architectures,
agent runs, and optional project design system. Read access follows backend
project authorization; generation controls are limited to owners, admins, and
editors in the UI, with the backend remaining authoritative.

The Studio includes an overview with server-derived screen/status/platform
counts and recent activity; a searchable and filterable screen gallery; and a
structured screen inspector for metadata, purpose, roles, regions, component
properties, interactions, navigation, application states, responsive and
accessibility notes, source requirements, architecture references, assumptions,
and available generation validation. Content is rendered as escaped React text;
the inspector is explicitly not a rendered screen preview. Stored navigation
references are shown as a read-only flow table, including unresolved target IDs
without inventing transitions.

The generation form calls the existing `POST /api/v1/ai/uiux/generate` route,
checks the loaded approved-requirement count before enabling generation, allows
optional architecture/design-system context, and refreshes project data after a
successful response. Backend validation and provider errors are surfaced;
generated designs remain drafts. Requests use the existing Bearer-token API
client and are aborted when the Studio unmounts. No API credentials are
available to the browser.

The read-only design-system view displays stored color, typography, spacing,
radius, shadow, and breakpoint tokens, component conventions, and accessibility
constraints. Color swatches are rendered only for hexadecimal colors matching
the backend schema. Version history reads screen or design-system snapshots and
does not provide restore operations.

Verified UI/UX endpoints used by the Studio:

- `GET /api/v1/projects/{project_id}` — project context and workspace role.
- `GET /api/v1/projects/{project_id}/screens` — complete screen specifications.
- `GET /api/v1/projects/{project_id}/requirements` — approved requirement count
  and screen traceability labels.
- `GET /api/v1/projects/{project_id}/architectures` — architecture choices.
- `GET /api/v1/projects/{project_id}/agent-runs` — latest generation activity
  and stored validation report where available.
- `GET /api/v1/projects/{project_id}/design-system` — project tokens; `404`
  represents the supported no-design-system state.
- `GET /api/v1/screens/{screen_id}/versions` and
  `GET /api/v1/design-systems/{design_system_id}/versions` — immutable history.
- `POST /api/v1/ai/uiux/generate` — structured screen draft generation.

Known limitations: the visual editor edits draft screens but the design-system
panel remains read-only. It does not restore versions or evaluate WCAG
conformance. The backend does not expose a screen-specific validation endpoint;
persisted AgentRun validation and browser-side deterministic checks are shown
when available.

## UI/UX roadmap coverage

The UI/UX Studio now exposes the remaining project workspace surfaces from the
product roadmap:

- **Discovery** — project-scoped personas and research-synthesis notes.
- **Design system** — existing project token, convention and accessibility
  specification view.
- **AI generation** — structured approved-requirement-driven screen drafts.
- **Design Studio** — visual canvas, component palette, responsive previews,
  drag-and-drop regions/components, undo/redo and draft editing.
- **User journey and flow designer** — linked flow nodes, transitions, imports
  from screens, validation, review metadata and version history.
- **Continuous validation** — deterministic accessibility and usability
  findings derived from stored screen specifications and design-system constraints.
- **Collaboration** — project screen comment threads with resolution state.
- **Handoff** — JSON handoff, CSS design-token export and Markdown implementation
  briefs.

Discovery personas and collaboration comments are currently stored in
browser-local project-scoped storage; server-backed collaboration and
cross-user presence remain future work. Validation findings are review aids,
not formal WCAG or usability certifications.

## Roadmap specifications

- [Phase 5: Formal Methods and Engineering Verification](docs/phase-5-formal-methods.md)
- [Phase 6: Codex Foundation and Code Generation](docs/phase-6-codex.md)
