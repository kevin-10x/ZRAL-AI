# Phase 6 — Codex Foundation and Code Generation

The initial Codex slice provides workspace artefact inspection and deterministic
scaffold generation. Its trust boundary is: **AI may propose artefacts, the
inspector validates declared inputs, deterministic tools remain the
verification authority, and people approve generated code.** Code generation
does not claim that output is verified or approved.

## Workspace input manifest

Before generation, `ArtefactInspector` reads `codex-artefacts.json` from the
workspace root. The manifest explicitly declares each input; the inspector
does not assume that previous-phase files exist or search arbitrary locations.

```json
{
  "artefacts": [
    {
      "id": "formal-v3",
      "kind": "formal",
      "uri": "phase5/formal-spec.json",
      "version": "3"
    },
    {
      "id": "verification-v3",
      "kind": "verification",
      "uri": "phase5/verification-report.json",
      "version": "3",
      "source_artefact_id": "formal-v3",
      "source_content_hash": "64-character SHA-256 of the formal file bytes"
    }
  ]
}
```

Supported `kind` values are `requirement`, `spec`, `uux`, `formal`, and
`verification`. URIs must resolve to files inside the workspace; absolute
paths, traversal outside the workspace, invalid JSON, schema-invalid content,
and files over 5 MiB are reported rather than consumed. A missing manifest is
reported as missing inputs. Artefact files may wrap their validated payload
using `{"artefact_status":"approved","content":{...}}`. Only explicitly
approved artefacts receive the `approved` status.

Formal inputs use the Phase 5 `FormalVerificationSpec` shape, including
`state_variables`, `invariants`, `states`, `transitions`, and `initial`.
Verification inputs use `FormalVerificationResponse`. To associate an approved
verification report with a formal artefact, both source-reference fields are
required, and the hash must match the SHA-256 of the formal artefact's exact
file bytes. A report without this exact link is not treated as evidence for
that formal version.

`CodegenInput` can only be constructed from an inspector-created report. The
engine rechecks the inspected bytes' hash and revalidates the parsed content
before using it. Missing, invalid, unapproved, or unlinked inputs are preserved
as explicit warnings in the result.

## Generated output

`CodegenEngine.generate()` returns a `CodegenReport` in memory; it does not
write files into the inspected workspace. Current generators produce:

- `src/generated/formal-invariants-<id>.ts` — runtime assertion helpers for
  supported invariant expressions.
- `src/generated/state-machine-<id>.ts` — TypeScript state identifiers,
  initial state, allowed transitions, and a transition guard.
- `src/generated/uiux-components.tsx` — React screen/component skeletons from
  validated UI/UX screen specifications.

Each generated file contains source IDs, versions (or a hash-derived version),
and source content hashes. Requirement and architecture artefacts are
inspected, but do not yet have code generators. An invariant that uses
unsupported syntax is skipped with a warning; independent state-machine
generation can still proceed.

Every report has `generation_status: "generated_unverified"`,
`verification_status: "not_run"`, and `human_approval_required: true`.
No solver, type checker, test runner, linter, SAST tool, or build is invoked by
this slice. Those deterministic verification and approval workflows remain
subsequent Codex work.

## Phase 6.3 — Project scaffolding

`ScaffoldingEngine.create_project(artefact_report, template_name, output_dir)`
requires the sealed report returned by `ArtefactInspector`; a manually
constructed report is rejected before any output is written. The available
templates are `web-app` (React/Vite), `api-service` (Node.js HTTP API using
built-in modules), and `fullstack` (React/Vite plus the Node.js API). The
default is `fullstack`.

By default, the project is written to `codex-project/` inside the inspected
workspace. A caller may provide a different relative or absolute output path,
but it must resolve inside that workspace. Existing destinations are not
overwritten. Files are staged in a temporary sibling directory before the
generated directory is published.

The `ScaffoldReport` returns the selected template, generated relative file
paths, destination, missing and invalid input records, pinned direct
dependencies, assumptions, and blocking errors. When inputs are absent or
invalid, scaffolding may still proceed using generic template defaults; no
requirements or implementation details are inferred from absent artefacts.
The report explicitly records this gap.

`DependencyResolver` merges exact direct dependency pins and rejects
conflicting versions. It does not query npm, resolve transitive dependencies,
install packages, or produce a lockfile. The initial template versions are
fixed registry values, and the resulting project remains unverified until
downstream deterministic checks and human review have taken place.

## Phase 6.5 — AI coding agent

`CodingAgent.propose(task, artefact_report)` requires an inspector-sealed report
and an explicit target-file allowlist. It snapshots those UTF-8 files, passes
approved artefacts as context, and asks the injected `DiffProposalProvider` for
a Git-style unified diff only. The agent rejects prose, code fences, binary
patches, renames, out-of-scope paths, malformed patches, and diffs that do not
apply to the inspected snapshot. Git applies accepted diffs only in a temporary
directory so the live workspace is never modified during proposal or checks.

The injected `AnalysisFastCheckModule` must return both `type_check` and `lint`
results against the proposed file overlay. Any failed, missing, or unavailable
check rejects the proposal with reasons. Phase 6.7 now provides a project-level
quality-gate engine, but the default agent adapter still reports its fast checks
unavailable and fails closed until an `AnalysisFastCheckModule` adapter is
explicitly injected. The proposal path validates a temporary file overlay, so
the project-level gate runner is not silently run against the unchanged source
workspace.

Proposals that pass both checks enter `pending_review`. Reviewers can explicitly
approve or reject them. Approval records the reviewer but does not apply the
diff; the current proposal registry is in-memory, and durable storage/API and
an explicit apply workflow remain future work. Approval also rechecks source
hashes so edits made after validation make a proposal stale.

## Phase 6.6 — Test generation

`TestingEngine.generate(artefact_report, api_bindings)` consumes only an
inspector-sealed report, then rechecks each artefact's content hash and schema.
It generates files in memory; it does not write or execute them. Only approved
formal specifications and approved requirements are used. Missing, invalid,
unapproved, or unverified inputs remain visible as warnings, and generated
files are marked `generated_unverified` with `human_approval_required: true`.

The contract generator translates the Phase 5 expression subset into Python
assertions and derives boundary candidates from preconditions, postconditions,
and invariants. It checks generated inputs against preconditions and
pre-operation invariants, then asserts postconditions and invariants on the
returned post-state. State variables not primed in a postcondition are also
checked against the Phase 5 frame condition. An invariant violation fails with
a `FORMAL INVARIANT VIOLATION` message. Expressions outside the supported safe AST subset produce a failing test or an
explicit generation warning rather than executable arbitrary code. Boundary
enumeration is capped; exceeding its cap emits a failing coverage test so a
partial suite is not mistaken for complete coverage.

For state machines, the generator validates hierarchical states through the
Phase 5 state-machine model and emits shortest reachable paths that exercise
each reachable transition. It reports unreachable transitions. If path
generation exceeds the 500-case limit, the output includes a failing
generation-limit test.

Requirement prose does not define HTTP routes or payloads. Each API test
therefore requires an explicit `ApiTestBinding` containing the requirement
code, HTTP method, relative URL path, expected status codes, and optional
request/query/response JSON. The generator does not infer endpoints from
natural language. Approved requirements without a binding produce a failing
coverage-gate test and a report warning.

Generated tests expect these project fixtures:

- `codex_contract_target.initial_state()` returns the initial state mapping;
  `codex_contract_target.invoke(operation, before, parameters)` returns the
  post-state mapping.
- `codex_state_machine.initial_state()` returns the initial leaf state;
  `codex_state_machine.transition(state, transition_id)` applies that
  transition and returns the resulting leaf state.
- `api_client.request(method, path, params=..., json=...)` returns an object
  with `status_code` and `json()`.

These are executable regression tests, not proofs: passing them does not
replace Phase 5 deterministic verification, static analysis, or human
approval. No test runner is invoked by `TestingEngine`.

## Phase 6.7 — Quality and security gates

`run_quality_gates(project_path)` returns a `QualityGateReport` with a result
for ESLint, TypeScript, and Semgrep, including status, command, exit code,
duration, and bounded diagnostics. It scans JavaScript and TypeScript source
files and TypeScript project configurations while excluding generated output,
dependency, VCS, and virtual-environment directories. Projects with no
supported source files are blocked rather than treated as clean.

The runner invokes trusted host-installed executables directly with argument
arrays; it does not use a shell, `npm exec`, project scripts, or network-fetched
Semgrep rules. ESLint runs a small fixed baseline against JavaScript files (dynamic
evaluation, dynamic `Function`, and `debugger` checks); `tsc --noEmit` checks
discovered TypeScript configurations. Semgrep uses local rules for dynamic
evaluation, dynamic `Function` construction, and disabled TLS verification.
This is a baseline, not a comprehensive security audit. Missing tools, tool errors,
timeouts, type errors, lint errors, or Semgrep findings make the report
`blocked`. An unavailable gate is not a pass. Tool installations and versions
must be managed by the trusted host environment; the analysis module does not
install dependencies.

Before any Phase 6.8 build executor starts work, it must call
`require_build_authorized(report)`. This fails closed for blocked reports.
`HumanQualityOverride(reviewer_id, reason)` is the only waiver path; the
returned `BuildAuthorization` records which gates were waived and the reviewer
and reason. A waiver does not change the original gate findings or mark them
passed. The trusted authentication layer must only create overrides after a
human reviewer has explicitly approved them.

## Phase 6.8 — Sandboxed build and execution

`BuildEngine.build_project(project_path)` validates `package.json` before it
runs quality gates, then calls the Phase 6.7 quality-gate engine and requires
`require_build_authorized()` before invoking any project script. A failed
gate blocks execution unless an explicit `HumanQualityOverride` is supplied.
Waived runs preserve the original findings and reviewer details and report
`succeeded_with_waiver`; a waiver is not represented as a passing gate.

The executor accepts only a `build` npm script and one supported startup
script, selected in this order: `start`, `start:api`, then `dev`. It never
runs those scripts on the host. It first creates a bounded temporary workspace
snapshot, then runs the quality gates against that exact snapshot and passes
the same snapshot to the build and boot containers. The report includes a
SHA-256 digest of the copied snapshot inputs (excluding explicitly ignored
files and read-only dependency mounts), tying verification evidence to the
workspace contents that were built. Docker
uses a pre-installed `node:22-bookworm-slim` image by default with image pulls
disabled, networking disabled, a read-only container root, dropped Linux
capabilities, `no-new-privileges`, a non-root container user, and configurable
CPU, memory, PID, timeout, and bounded-log limits. The service itself must run
under a non-root POSIX account. Each container is removed when its phase ends.
The workspace snapshot excludes VCS/build/dependency directories, environment
files, known private-key/configuration files, and symlinks. Existing
`node_modules` directories are mounted read-only rather than copied and are
explicitly excluded from the snapshot digest. The build does not install
dependencies: a missing dependency tree is reported, and network access is
not enabled as a fallback.

Boot success currently means the process remained alive for the configured
observation window (five seconds by default); there is no generic HTTP
readiness probe or port publishing because projects do not yet provide a
standard health-check contract. A process that exits before that window,
times out, exceeds the log limit, or fails to start is reported as failed.
Generated invariant assertion messages such as `Invariant 1 failed: ...` are
extracted from build and boot logs with their adjacent stack frames. The
structured `BuildReport` preserves both phase logs, quality findings,
authorization/waiver data, warnings, and invariant traces. The
`serialize_build_report()` adapter emits dashboard-safe JSON and deliberately
omits the internal quality-report authorization seal.

The report remains unverified as a human decision: deterministic gates and
the isolated build provide evidence, not approval. `human_approval_required`
remains true. Build reports are currently returned in memory; durable run
history, an HTTP dashboard API, human sign-off persistence, and deployment
integration remain later work.
