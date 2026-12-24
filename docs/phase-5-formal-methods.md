# Phase 5: Formal Methods and Engineering Verification

**Status:** Specification
**Applies to:** Zral AI engineering design platform
**Prerequisite:** Phase 4 UI/UX lifecycle
**Guiding principle:** **AI proposes specifications, deterministic verification checks them, and humans approve the results.**

---

## 1. Phase Overview

### 1.1 Purpose

Phase 5 establishes whether a software design satisfies explicitly defined
behavioural requirements and engineering constraints before implementation.
Where earlier Zral phases generate and structure designs, Phase 5 introduces
mathematical or machine-checkable descriptions of system behaviour.

Formal methods matter because AI-generated designs can be syntactically
well-formed but logically inconsistent, incomplete, or unsafe. In particular,
the phase addresses:

- **Trust:** AI output becomes a traceable candidate requiring evidence rather
  than an automatically accepted answer.
- **Correctness:** Preconditions, postconditions, invariants, state transitions,
  concurrency properties and temporal requirements can be checked by tools.
- **Compliance:** Verification evidence can be linked to requirements and
  retained as an audit trail for security, safety, financial, operational or
  contractual obligations.
- **Risk reduction:** Deadlocks, unreachable states, invariant violations,
  invalid transitions and liveness failures can be found before code exists.
- **Change control:** Requirement changes can identify exactly which formal
  obligations and verification results require replay.

Verification does not prove that a specification represents real-world intent.
It proves properties of a formal model under stated assumptions. It is not
admissible to claim total correctness, runtime safety or standards compliance
from a passing model-check result alone.

### 1.2 Relationship to Phase 4

Phase 5 consumes approved or reviewable artefacts produced by Phase 4:

| Phase 4 artefact | Phase 5 use |
|---|---|
| Approved requirements | Sources for formal properties, traceability and obligation generation |
| Approved architecture | Candidate component boundaries, interfaces and system assumptions |
| Screen specifications | Observable actions, UI states, navigation conditions and role restrictions |
| User journeys and flows | Candidate state machines, input events and reachable scenarios |
| Design-system constraints | UI-level invariants such as keyboard support, contrast targets and touch targets |
| Handoff exports | External implementation and CI/CD context |
| Immutable versions | Stable evidence snapshots and regression baselines |

Phase 5 must not silently reinterpret UI or architectural data. Each property
derived from a Phase 4 artefact must retain:

- A source artefact ID and immutable version.
- A source location or generated fact.
- An explicit assumption or interpretation.
- The AI proposal/verification/approval status.
- A requirement or behavioural goal that it serves.

### 1.3 Architectural Spine: Propose, Check, Approve

The lifecycle for each formal artefact is:

```text
Human or AI proposes a specification or model
                    |
                    v
Deterministic parsing and static validation
                    |
                    v
Solver/model checker/theorem prover executes
                    |
                    v
Results are normalized, versioned and traced
                    |
                    v
Human reviewer examines evidence and approves or rejects
```

AI assistance may translate natural language, suggest properties, create
candidate state machines and explain counterexamples. AI output is always
draft until syntax, semantic checks and the applicable verification engines
pass, and human approval is recorded.

A passing verification engine does not constitute approval. A human reviewer
may approve only after seeing the formal property, model version, assumptions,
toolchain version, result status and unresolved limitations.

---

## 2. Roadmap

Phase 5 consists of eight sequentially dependent stages. Stages 5.1 and 5.2 are
foundational. 5.3 and 5.4 may proceed in parallel after the foundation is
stable. 5.5 consumes both operation contracts and state machines. 5.6 derives
from the requirement and property models. 5.7 presents all verification
results. 5.8 packages approved evidence for downstream delivery.

### 2.1 Stage 5.1 — Formal Methods Foundation

**Purpose**

Create the canonical data model and execution infrastructure required for
formal specifications, solver jobs, proof obligations and verification reports.

**Key capabilities**

- Canonical formal artefact entities for specifications, properties, operations,
  models, proof obligations and verification runs.
- Syntax-neutral structured representation for:
  - Sorts, types and constants.
  - Variables and state.
  - Preconditions and postconditions.
  - Invariants.
  - State transitions.
  - Temporal properties.
  - Assumptions and guarantees.
- Pluggable parser, solver and theorem-proving adapters.
- Baseline support for a clearly identified, machine-checkable subset:
  - **TLA+** for state-based concurrent systems.
  - **Alloy** or a bounded relational model for structural constraints.
  - **SMT-LIB** and a conforming SMT solver for quantifier-free contracts.
- Optional adapters for **Dafny, Why3 or Lean** should be additive and only
  enabled after format and proof-evidence support are implemented.
- Bounded and unbounded verification modes with explicit time, memory and
  state-budget limits.
- Immutable verification evidence containing tool name, version, configuration,
  input digests, timestamps and complete normalized output.
- Source, snapshot and environment isolation to guarantee that replay executes
  against the intended artefact versions.

**Inputs**

- Phase 4 project and requirement data.
- Architecture and screen specifications.
- User flow data.
- Human-authored or AI-authored formal source text.
- Verification configuration.

**Outputs**

- Formal specification records and immutable versions.
- Parsed canonical models.
- Verification run records.
- Proof obligations and tool results.
- Machine-readable diagnostics and evidence manifests.

**Dependencies**

- Phase 3 immutable project, requirement and architecture data.
- Phase 4 screen, design-system and user-flow versions.
- Existing workspace roles and project authorization.

**Success criteria**

- Every formal artefact is project-scoped and authorized.
- Every verification run identifies exact input artefact versions and tool
  versions.
- Unsupported or ambiguous syntax fails validation with actionable diagnostics.
- Replaying a verification run produces the same normalized result or an
  explicit environment-change record.
- Verification infrastructure is isolated from OpenAI/AI credentials.

### 2.2 Stage 5.2 — Formal Specification Editor

**Purpose**

Provide a governed authoring surface for precise mathematical and temporal
specifications.

**Key capabilities**

- Structured and source-text editing modes.
- Syntax highlighting and parser diagnostics.
- Context-aware auto-completion for variables, operations and requirement IDs.
- Natural-language-to-candidate-formal-spec translation.
- Candidate-property explanations and round-trip summaries.
- Templates for pre/postconditions, invariants, state transitions and temporal
  logic.
- Side-by-side natural-language and formal views.
- Draft, under-review, approved and rejected lifecycle states.
- Commented changes and review decisions.
- Diffing for mathematical expressions, not only source text.
- Deterministic validation independent of AI translation.
- Unsaved-change protection and optimistic concurrency handling.

**Example contract**

```text
Operation: Withdraw(accountId, amount)
Requires:
  account exists
  amount > 0
  balance - amount >= 0
Ensures:
  balance' = balance - amount
  for all other accounts, balance' = balance
Invariant:
  for all account: balance >= 0
```

**Inputs**

- Natural-language requirements.
- Phase 4 architecture interfaces and flow actions.
- Existing formal definitions and selected language.
- AI generation preferences and instructions.

**Outputs**

- Formal source files or canonical property records.
- Syntax and semantic diagnostics.
- AI proposal metadata and explanation.
- Human review status and comments.
- Formal specification versions.

**Dependencies**

- 5.1 canonical models, parser infrastructure and storage.
- 5.6 requirement links, although traceability may initially be a non-blocking
  draft integration.

**Success criteria**

- Invalid source cannot advance to verification.
- AI-generated formal text is visibly marked as proposed.
- Human edits can be distinguished from AI proposals.
- Every expression can be traced to a requirement or explicitly classified as
  an assumption.
- Removing or changing a source requirement visibly marks affected properties
  stale.

### 2.3 Stage 5.3 — Preconditions, Postconditions and Invariants

**Purpose**

Define operation contracts and system-wide rules that remain true across legal
transitions.

**Key capabilities**

- Typed operation signatures.
- Precondition, postcondition and frame-condition editing.
- Quantified and set-based expressions.
- System and component invariants.
- Invariant preservation obligations.
- Static contract compatibility checks.
- Runtime contract emission where supported.
- Mock or generated test traces for contract examples.
- Configuration for loop and quantifier bounds.
- Assumption/guarantee records at component boundaries.

**Verification categories**

| Category | Deterministic evidence |
|---|---|
| Precondition satisfiability | There exists a valid input satisfying the precondition |
| Postcondition satisfiability | The postcondition is satisfiable with the declared frame |
| Frame correctness | Unmentioned variables do not change unexpectedly |
| Invariant initiation | Initial states satisfy the invariant |
| Invariant preservation | All valid transitions preserve the invariant |
| Contract compatibility | Caller preconditions imply operation preconditions |

**Inputs**

- Formal specifications and operation signatures.
- State-machine transitions.
- Architecture component interfaces.
- Requirements and exception/permission rules.

**Outputs**

- Operation-contract records.
- Proof obligations.
- Static verification and bounded runtime checks.
- Counterexamples or witnesses.
- Assumption/guarantee manifests.

**Dependencies**

- 5.1 parser and SMT/theorem-proving adapters.
- 5.2 editor and lifecycle.
- 5.4 state machines for transition-based preservation proofs.

**Success criteria**

- Every operation has a typed signature or is reported unresolved.
- Failed invariant obligations include a concrete counterexample or a precise
  completeness limitation.
- State-changing operations document their modified variables or report an
  unknown frame.
- Runtime contracts are generated only from approved formal specifications.

### 2.4 Stage 5.4 — State Machine Modelling

**Purpose**

Model system behaviour as explicit states and transitions, including
non-determinism and composite behaviour.

**Key capabilities**

- Textual state-machine language and visual canvas.
- Deterministic and non-deterministic transitions.
- Hierarchical and composite states.
- Entry, exit and do actions.
- Guards, events, actions and transition priorities.
- Initial, final and error states.
- Import and reconciliation with Phase 4 flows.
- Read-only, draft and approval lifecycle states.
- State and transition traceability to requirements.
- Diagram-to-canonical-model conversion with a stable semantic digest.

**Inputs**

- User journey nodes and edges.
- Screen navigation references.
- Architecture events and interfaces.
- Preconditions/postconditions.
- Natural-language behaviour descriptions.

**Outputs**

- Structured state-machine models.
- Visual and textual representations.
- Model versions and source mappings.
- State/transition trace data.
- Generated counterexample traces.

**Dependencies**

- 5.1 canonical state representations.
- 5.2 editing and review workflows.
- 5.3 operation contracts for guards and actions.
- Phase 4 flow imports.

**Success criteria**

- Text and visual representations resolve to the same canonical model.
- All Phase 4 flow transitions can be imported or remain explicitly unresolved.
- Guards and events are typed and refer to defined variables.
- Hierarchical semantics are documented and deterministic.
- State-machine approval requires model review and source traceability.

### 2.5 Stage 5.5 — Automated Model Checking

**Purpose**

Explore state spaces systematically to detect property violations and
behavioural inconsistencies.

**Key capabilities**

- Exhaustive or bounded state-space exploration.
- Configurable state bounds, depth bounds and timeouts.
- Safety properties: invariants, prohibited states and reachability.
- Liveness properties: eventual completion, fairness and recurrence.
- Deadlock detection.
- Unreachable-state detection.
- Non-determinism and ambiguous transition priority checks.
- Counterexample and witness generation.
- Human-readable counterexample summaries.
- Reproducible replay and cancellation of stale/obsolete runs.
- Symmetry reduction and state hashing where supported.

**Verification result semantics**

| Status | Meaning |
|---|---|
| `passed` | The checked properties held within the declared model and proof mode |
| `violated` | A counterexample or witness was found |
| `unknown` | The engine could not decide or the model exceeded configured limits |
| `timeout` | The declared verification budget was exhausted |
| `invalid` | Source or generated model failed deterministic validation |
| `stale` | A source artefact changed since the run |

**Inputs**

- Canonical state machines.
- Contracts and invariants.
- Temporal and reachability properties.
- Fairness assumptions.
- Bounded exploration configuration.

**Outputs**

- Normalized verification report.
- Counterexamples/witness traces.
- State-space metrics.
- Engine configuration and resource use.
- Stale/obsolete status when source versions change.

**Dependencies**

- 5.3 contracts and 5.4 state machines.
- 5.1 solver/model-checker backends.

**Success criteria**

- A property result cannot be presented as proven beyond its configured bounds.
- Counterexamples link every transition to source states, events and guards.
- Unsafe AI summaries cannot replace deterministic engine findings.
- `unknown`, `timeout` and `passed` remain distinct states.
- Execution budgets prevent one job exhausting shared infrastructure.

### 2.6 Stage 5.6 — Requirements Traceability and Verification

**Purpose**

Link natural-language and structured requirements to formal properties and
produce coverage and satisfaction evidence.

**Key capabilities**

- Requirement-to-property links.
- Property-to-model/operation links.
- Source requirement versions in snapshots.
- Coverage matrix:
  - `no_property`
  - `proposed`
  - `checked`
  - `violated`
  - `approved`
  - `stale`
- Change-impact calculation.
- Ambiguity and missing-property findings.
- Requirements satisfaction summaries.
- Assumption and unresolved-decision reports.

**Inputs**

- Approved and draft requirements.
- Formal properties.
- State machines and operation contracts.
- Verification reports.
- Human review decisions.

**Outputs**

- Traceability graph.
- Satisfaction/coverage matrix.
- Requirement impact report.
- Re-verification work queue.
- Traceability export manifest.

**Dependencies**

- 5.2 formal properties.
- 5.3 contracts and 5.4 state machines.
- 5.5 verification results.
- Phase 3/4 immutable requirement and design snapshots.

**Success criteria**

- Every approval has source requirement and property versions.
- Requirement edits mark impacted properties stale and generate impact entries.
- No requirement is marked satisfied solely because a property is structurally
  valid.
- Coverage distinguishes written, checked and human-approved states.
- Cross-project requirement links are rejected.

### 2.7 Stage 5.7 — Formal Verification Dashboard

**Purpose**

Give engineering and compliance stakeholders a defensible view of verification
evidence and mandatory human decisions.

**Key capabilities**

- Project and requirement verification status.
- Proof-obligation table.
- Model/property status grouping.
- Counterexample timeline and state exploration.
- Tool and configuration evidence.
- Open assumptions and unresolved decisions.
- Human sign-off workflow.
- Signed or append-only review records.
- Stale-result indicators after source changes.
- Exportable compliance and engineering reports.

**Mandatory approval gates**

| Gate | Required reviewer |
|---|---|
| Specification approval | Human domain owner or designated reviewer |
| Contract approval | System/component owner |
| Model approval | Engineering reviewer |
| Requirement verification approval | Product and technical reviewer as required |
| Release sign-off | Authorized project owner or compliance role |

**Inputs**

- All 5.1–5.6 artefacts and reports.
- Human comments and decisions.
- Toolchain evidence manifests.

**Outputs**

- Verification dashboards.
- Approval/sign-off records.
- Review exceptions.
- Exportable reports.

**Dependencies**

- 5.5 model-checking evidence.
- 5.6 traceability.
- Existing workspace roles and review workflows.

**Success criteria**

- A failed or unknown obligation cannot be hidden as a pass.
- Approval records freeze exact source and tool evidence.
- Dashboard claims link to retrievable evidence.
- Rejecting or changing a model creates a visible new review cycle.

### 2.8 Stage 5.8 — Verification Export and Code Handoff

**Purpose**

Package formal artefacts and verification evidence for implementation, review
and CI/CD.

**Key capabilities**

- Standard and canonical export formats.
- Optional downstream code-generation manifests.
- CI/CD commands and machine-readable exit statuses.
- Evidence bundle with checksums.
- Re-verification-on-change hooks.
- SARIF, JUnit or equivalent normalized test reports where applicable.
- Reproducible container/toolchain metadata.
- Export redaction and workspace authorization.

**Supported export targets**

| Target | Proposed format |
|---|---|
| Formal source | TLA+/Alloy/SMT-LIB or configured adapter source |
| Canonical model | JSON Schema-backed Zral formal model manifest |
| State machine | State-machine JSON, TLA+ module or SVG/PlantUML where supported |
| Proof evidence | Tool-native logs plus normalized JSON result |
| Report | HTML/PDF plus JSON/SARIF/JUnit |
| Code handoff | Formal property manifest for Phase 6 code-generation engines |

**Inputs**

- Approved formal specifications.
- Verification records and evidence.
- Requirement traceability.
- Toolchain metadata.
- Export configuration.

**Outputs**

- Reusable formal source packages.
- Verification evidence bundles.
- Human-readable reports.
- CI/CD verification manifests.
- Phase 6 implementation constraints and obligations.

**Dependencies**

- 5.7 approval workflow.
- 5.6 traceability.
- 5.1 format/version manifest support.

**Success criteria**

- Exported evidence can be reproduced or explicitly identifies non-reproducible
  tool behavior.
- CI/CD rejects changed formal artefacts unless the required verification jobs
  pass or an authorized exception exists.
- No unapproved formal specification is exported as an approved contract.
- Exported proof artefacts include source and tool digests.

---

## 3. Cross-Cutting Concerns

### 3.1 Human-in-the-Loop Governance

Human approval is mandatory for:

- Natural-language-to-formal translation acceptance.
- Formal specification approval.
- Assumption and abstraction approval.
- State-machine semantic approval.
- Runtime contract exception approval.
- Requirement satisfaction approval.
- Release and compliance sign-off.

Recommended authority levels:

| Workspace role | Formal review capability |
|---|---|
| Viewer | Read approved evidence and reports |
| Editor | Create proposals, run verification, comment |
| Admin/owner | Approve, reject or request revision within project policy |
| Specialized reviewer | Approve domain, safety or compliance obligations |

Zral must prevent a reviewer from automatically approving output they were
authorized to generate, where project policy requires segregation of duties.
This rule is configurable only after the policy is designed and tested.

### 3.2 AI Role Boundaries

**AI may propose**

- Candidate formal properties.
- Natural-language explanations of formal structures.
- State machines and transitions.
- Counterexample summaries.
- Requirement coverage suggestions.
- Assumptions and clarification questions.

**AI may not decide**

- Whether a property is correct with respect to stakeholder intent.
- Whether a model's abstraction is sufficient.
- Whether a failed or unknown check is acceptable.
- Whether a requirement is satisfied.
- Whether a formal specification is approved.
- Whether implementation output conforms to the formal model.

**Deterministic systems decide**

- Syntax validity.
- Typed and semantic model validity.
- Satisfiability and proof obligations.
- State-space reachability and liveness checks.
- Traceability completeness at the model level.
- Tool result normalization and stale/evidence status.

### 3.3 Scalability and Decidability

Every verification form must declare a semantics and completeness level:

- **Decidable bounded or finite-state logic:** complete within declared finite
  bounds.
- **SMT decidability:** depends on theory and quantifier/logic combination.
- **TLA+ model checking:** bounded or finite-state exploration; infinite
  behaviours require temporal/proof reasoning.
- **Theorem proving:** may require human guidance and may not terminate.
- **Alloy-style bounded checking:** complete within the declared scope, not
  complete outside it.
- **Runtime contracts:** validate sampled executions, not all executions.

Required infrastructure controls:

- Per-job CPU, memory and wall-clock budgets.
- Queue priorities and tenant/project limits.
- State and depth limits.
- Result paging and bounded counterexample storage.
- Cancellation and stale-run suppression.
- Symmetry reduction and incremental verification where safe.

The UI must never collapse `unknown`, `timeout`, `bounded_pass`, and
`unbounded_pass` into a generic "passed" label.

### 3.4 Integration with Phase 4

Phase 5 consumes immutable Phase 4 artefacts as roots rather than duplicating
them:

- No new canonical screen or flow model replaces Phase 4 models.
- Formal properties may reference Phase 4 identifiers.
- Imported flows are reconciled to user-flow versions.
- Design-system UI constraints become formal properties only when a reviewer
  confirms that interpretation.
- Handoff exports include formal obligations when approved.

### 3.5 Integration with Future Phase 6

Phase 6 implementation should consume:

- Approved formal property manifests.
- Operation contracts and state-machine semantics.
- Traceability and verification status.
- Assumptions and generated runtime checks.
- CI verification commands.

Phase 6 must not weaken or silently alter a formal property. Generated code
must record property IDs and runtime-verification bindings.

---

## 4. Logical Progression and Dependency Analysis

### 4.1 Dependency Matrix

| Stage | 5.1 | 5.2 | 5.3 | 5.4 | 5.5 | 5.6 | 5.7 | 5.8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **5.1 Foundation** | — | Produces | Produces | Produces | Produces | Supports | Supports | Produces |
| **5.2 Specification editor** | Uses | — | Produces | Produces | — | Produces | — | — |
| **5.3 Contracts and invariants** | Uses | Uses | — | Supports | Produces | Produces | — | — |
| **5.4 State machines** | Uses | Uses | Uses | — | Produces | Produces | — | — |
| **5.5 Model checking** | Uses | — | Uses | Uses | — | Produces | — | — |
| **5.6 Traceability** | Uses | Uses | Uses | Uses | Uses | — | Produces | — |
| **5.7 Dashboard** | Uses | Uses | Uses | Uses | Uses | Uses | — | Produces |
| **5.8 Handoff** | Uses | Uses | Uses | Uses | Uses | Uses | Uses | — |

### 4.2 Ordering Correction

The stated stage order is logical with one recommendation:

- 5.3 and 5.4 can be developed in parallel after 5.1 and 5.2 are stable.
- 5.5 can begin with one supported model/checker behind a feature flag while
  5.3 and 5.4 mature.
- 5.6 is foundational to 5.7 but should receive partial integration in 5.2.
- 5.8 must wait for stable approval and evidence schemas.

No stage should allow an editor, model checker or exporter to operate on a
Phase 5 artefact without the 5.1 storage and version model.

### 4.3 Missing Lifecycle Components

The following components are critical and must be incorporated across stages:

1. **Specification and proof versioning**
   - immutable formal source snapshots;
   - semantic digests separate from textual formatting;
   - toolchain/configuration versions.

2. **Proof replay**
   - replay from source and tool digests;
   - reproducible Docker or containerized environment where available;
   - explicit "not replayable" status for external tools.

3. **Regression verification**
   - changed-source detection;
   - property and obligation delta;
   - replay of affected obligations only;
   - full verification escalation for high-risk changes.

4. **Assumption/guarantee interfaces**
   - component assumptions;
   - guarantees promised under assumptions;
   - contract compatibility checks;
   - unresolved assumptions in dashboards.

5. **Compositional reasoning**
   - interface-level obligations;
   - assume/guarantee composition;
   - component isolation from whole-system model failures;
   - explicit trust boundaries.

6. **Verification policy**
   - required properties by project type;
   - budget defaults;
   - mandatory review roles;
   - exception expiry and reapproval.

7. **Optimistic concurrency**
   - prevent stale updates and approval of changed artefacts;
   - require a rebase or re-review after source changes.

---

## 5. Deliverables per Stage

### 5.1 Formal Methods Foundation

| Category | Concrete artefacts |
|---|---|
| Data models | `FormalSpecification`, `FormalProperty`, `OperationContract`, `StateMachine`, `ProofObligation`, `VerificationRun`, `VerificationEvidence` |
| Storage | PostgreSQL JSONB plus typed source fields; immutable versions; migration 0009 or later |
| Tools | Parser registry, SMT/model-checker/theorem-prover adapter protocol, worker job queue |
| Formats | Canonical JSON; TLA+, Alloy, SMT-LIB adapters |
| APIs | CRUD and verification-run endpoints; evidence retrieval; replay endpoints |
| UI | Formal specification project view and tool/evidence status |
| Documentation | Tool adapter contract, semantics, resource limits and failure taxonomy |
| Acceptance | Cross-project isolation, exact source/tool/evidence replay, safe timeout handling |

### 5.2 Formal Specification Editor

| Category | Concrete artefacts |
|---|---|
| Tools | Source editor, language server/parser API, AI proposal adapter, diff engine |
| Formats | Language source plus canonical JSON property/contract manifest |
| APIs | Parse, diagnostics, AI propose, draft update, review and version endpoints |
| UI | Natural-language/structured/formal split view, diagnostics, proposal history |
| Documentation | Supported grammar, example library and AI-assisted authoring policy |
| Acceptance | AI proposals marked draft; no invalid syntax reaches verification |

### 5.3 Preconditions, Postconditions and Invariants

| Category | Concrete artefacts |
|---|---|
| Tools | SMT-backed contract checker, invariant obligation generator |
| Formats | Operation contract JSON and target language source |
| APIs | Contract CRUD, obligation execution and counterexample retrieval |
| UI | Contract editor, obligation table and witness/counterexample pane |
| Documentation | Contract semantics, frame rules and completeness disclaimers |
| Acceptance | Initiation and preservation obligations execute deterministically |

### 5.4 State Machine Modelling

| Category | Concrete artefacts |
|---|---|
| Tools | Visual canvas, textual editor, flow import reconciliation |
| Formats | Canonical state-machine JSON, target source export, visual SVG/Mermaid |
| APIs | Machine CRUD, import, validation, version and review endpoints |
| UI | State canvas, guard/action inspector, flow-import comparison |
| Documentation | Hierarchical state semantics and transition priority rules |
| Acceptance | Visual/text representations produce identical canonical models |

### 5.5 Automated Model Checking

| Category | Concrete artefacts |
|---|---|
| Tools | Pluggable model checker, bounded model checker, job scheduler |
| Formats | Tool-native model, normalized JSON result, counterexample trace |
| APIs | Run, cancel, retrieve, replay and compare endpoints |
| UI | State/proof status, resource metrics and counterexample timeline |
| Documentation | Supported properties, fairness assumptions and decidability limits |
| Acceptance | Deadlock, invariant, reachability and liveness fixtures are detected |

### 5.6 Requirements Traceability and Verification

| Category | Concrete artefacts |
|---|---|
| Tools | Traceability graph builder, change-impact analyzer |
| Formats | Coverage matrix JSON/CSV and traceability manifest |
| APIs | Trace CRUD, matrix retrieval and impact-analysis endpoints |
| UI | Requirement/property matrix and stale/re-verification queue |
| Documentation | Coverage semantics and satisfaction interpretation |
| Acceptance | Requirement changes mark affected obligations stale |

### 5.7 Formal Verification Dashboard

| Category | Concrete artefacts |
|---|---|
| Tools | Dashboard aggregation, review workflow and evidence viewer |
| Formats | HTML/PDF/JSON report and approval record |
| APIs | Dashboard summary, sign-off and exception endpoints |
| UI | Project verification overview, obligations, counterexamples and approvals |
| Documentation | Reviewer roles and mandatory sign-off policy |
| Acceptance | Unknown/violated/stale results never display as approved passes |

### 5.8 Verification Export and Code Handoff

| Category | Concrete artefacts |
|---|---|
| Tools | Exporter, evidence bundler, CI verifier adapter |
| Formats | Formal source, canonical JSON, SARIF/JUnit, HTML/PDF evidence bundle |
| APIs | Export, evidence manifest and CI result endpoints |
| UI | Export wizard and downstream integration status |
| Documentation | Reproduction guide, CI examples and format compatibility matrix |
| Acceptance | Bundles contain source/tool/checksums and reject unapproved release contracts |

---

## 6. Non-Goals and Explicit Limitations

Phase 5 does not claim:

- Automatic proof of stakeholder intent.
- Runtime penetration testing or full security certification.
- Complete verification of unbounded systems without sufficient proof semantics.
- Translation from formal verification to guaranteed correct implementation.
- Live access to external theorem provers unless explicitly configured.
- Automated human approval.
- A guarantee that passing bounded model checking applies outside declared
  bounds.

The exact production engine mix remains an implementation decision. TLA+,
Alloy, SMT-LIB and theorem-proving adapters are candidates, not evidence that
all formats are already supported. The specification should proceed
incrementally with 5.1 and one complete vertical slice before broadening tool
support.

### Initial implementation slice

The current Python backend exposes an authenticated `POST /api/v1/verify`
endpoint. It accepts a formal spec containing contracts, a hierarchical state
machine and optional `eventually` properties. The response includes per-finding
status, Z3 contract counterexamples, model-checking transition paths, bound
indicators, and a generated Markdown report. Invalid constraints return a
validation error. Results are computed synchronously and are not persisted;
the response marks human approval as required but does not implement approval.
The model checker supports finite structural state machines and bounded
eventuality checks; it does not yet model transition guards or data variables.
