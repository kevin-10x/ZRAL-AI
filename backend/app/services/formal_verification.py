import json
from collections.abc import Iterable

from app.phase5.contracts import (
    ContractSpec,
    OperationContract,
    SolverUnknownError,
    StateVariable,
    VariableType,
    Z3ContractChecker,
)
from app.phase5.model_checker import LivenessCheckResult, StateSpaceExplorer
from app.phase5.state_machines import State, StateMachine, Transition
from app.schemas.verification import (
    FormalVerificationRequest,
    FormalVerificationResponse,
    VerificationCounterexample,
    VerificationFinding,
    VerificationTransition,
)


def verify_formal_spec(
    request: FormalVerificationRequest,
) -> FormalVerificationResponse:
    spec = request.spec
    contract_spec = ContractSpec(
        state=tuple(
            StateVariable(item.name, VariableType(item.type))
            for item in spec.state_variables
        ),
        operations=tuple(
            OperationContract(
                name=operation.name,
                parameters={
                    name: VariableType(variable_type)
                    for name, variable_type in operation.parameters.items()
                },
                preconditions=tuple(operation.preconditions),
                postconditions=tuple(operation.postconditions),
            )
            for operation in spec.operations
        ),
        invariants=tuple(spec.invariants),
    )
    machine = StateMachine(
        states=tuple(
            State(state.id, parent_id=state.parent_id, initial=state.initial)
            for state in spec.states
        ),
        transitions=tuple(
            Transition(transition.id, transition.source, transition.target)
            for transition in spec.transitions
        ),
        initial=spec.initial,
    )

    findings: list[VerificationFinding] = []
    if contract_spec.invariants:
        checker = Z3ContractChecker(contract_spec)
        for operation in contract_spec.operations:
            try:
                result = checker.check_preservation(operation)
            except SolverUnknownError as error:
                for index, invariant in enumerate(contract_spec.invariants, start=1):
                    findings.append(
                        VerificationFinding(
                            property_id=f"contract:{operation.name}:invariant-{index}",
                            kind="invariant_preservation",
                            status="inconclusive",
                            message=str(error),
                        )
                    )
                continue
            violations = {violation.invariant: violation for violation in result.violations}
            for index, invariant in enumerate(contract_spec.invariants, start=1):
                violation = violations.get(invariant)
                findings.append(
                    VerificationFinding(
                        property_id=f"contract:{operation.name}:invariant-{index}",
                        kind="invariant_preservation",
                        status="failed" if violation else "passed",
                        message=(
                            violation.readable_message
                            if violation
                            else f"Operation '{operation.name}' preserves invariant '{invariant}'."
                        ),
                        counterexample=(
                            VerificationCounterexample(
                                explanation=violation.readable_message,
                                before=violation.counterexample,
                                after=violation.post_state,
                            )
                            if violation
                            else None
                        ),
                    )
                )

    graph_result = StateSpaceExplorer().check(machine)
    reachable = set(graph_result.reachable_states)
    for state in machine.states:
        is_reachable = state.id in reachable
        findings.append(
            VerificationFinding(
                property_id=f"reachability:{state.id}",
                kind="state_reachability",
                status="passed" if is_reachable else "failed",
                message=(
                    f"State '{state.id}' is reachable from the initial state."
                    if is_reachable
                    else f"State '{state.id}' is unreachable from the initial state."
                ),
            )
        )
    for state_id in graph_result.deadlocks:
        path = graph_result.deadlock_paths[state_id]
        findings.append(
            VerificationFinding(
                property_id=f"deadlock:{state_id}",
                kind="deadlock",
                status="failed",
                message=f"State '{state_id}' has no enabled outgoing transition.",
                counterexample=VerificationCounterexample(
                    transitions=[
                        VerificationTransition(
                            id=transition.id,
                            source=transition.source,
                            target=transition.target,
                        )
                        for transition in path
                    ],
                    terminal_state=state_id,
                ),
            )
        )

    explorer = StateSpaceExplorer()
    liveness_runs = []
    for prop in spec.eventually_properties:
        result = explorer.check_eventually(
            machine,
            prop.eventually_state,
            max_depth=request.max_depth,
            max_states=request.max_states,
        )
        liveness_runs.append(result)
        counterexample = result.counterexample
        findings.append(
            VerificationFinding(
                property_id=prop.id,
                kind="eventually",
                status={
                    "satisfied": "passed",
                    "violated": "failed",
                    "inconclusive": "inconclusive",
                }[result.status],
                message=_liveness_message(prop.eventually_state, result),
                counterexample=(
                    VerificationCounterexample(
                        transitions=[
                            VerificationTransition(
                                id=transition.id,
                                source=transition.source,
                                target=transition.target,
                            )
                            for transition in counterexample.transitions
                        ],
                        terminal_state=counterexample.terminal_state,
                        loop_start_index=counterexample.loop_start_index,
                    )
                    if counterexample
                    else None
                ),
            )
        )

    statuses = {finding.status for finding in findings}
    overall_status = (
        "failed"
        if "failed" in statuses
        else "inconclusive"
        if "inconclusive" in statuses
        else "passed"
    )
    explored_configurations = max(
        [graph_result.explored_configurations]
        + [result.explored_configurations for result in liveness_runs]
    )
    state_cap_hit = any(result.state_cap_hit for result in liveness_runs)
    depth_bound_hit = any(result.depth_bound_hit for result in liveness_runs)
    response = FormalVerificationResponse(
        status=overall_status,
        findings=findings,
        explored_configurations=explored_configurations,
        max_depth=request.max_depth,
        max_states=request.max_states,
        state_cap_hit=state_cap_hit,
        depth_bound_hit=depth_bound_hit,
        markdown_report="",
    )
    response.markdown_report = generate_markdown_report(response)
    return response


def _liveness_message(target: str, result: LivenessCheckResult) -> str:
    if result.status == "satisfied":
        return f"Every explored execution eventually reaches '{target}'."
    if result.status == "violated":
        counterexample = result.counterexample
        if counterexample is None:
            raise RuntimeError("Violated liveness result is missing its counterexample")
        if counterexample.loop_start_index is not None:
            return (
                f"A cycle avoids '{target}' indefinitely; the repeating cycle starts "
                f"at transition index {counterexample.loop_start_index}."
            )
        return (
            f"Execution reaches deadlock state '{counterexample.terminal_state}' "
            f"before reaching '{target}'."
        )
    reasons = []
    if result.state_cap_hit:
        reasons.append("state cap reached")
    if result.depth_bound_hit:
        reasons.append("depth bound reached")
    return f"Could not determine whether '{target}' is eventually reached ({', '.join(reasons)})."


def generate_markdown_report(response: FormalVerificationResponse) -> str:
    lines = [
        "# Formal Verification Report",
        "",
        f"**Overall status:** {response.status.upper()}",
        f"**Explored configurations:** {response.explored_configurations}",
        f"**Bounds:** depth {response.max_depth}, states {response.max_states}",
        f"**State cap hit:** {'Yes' if response.state_cap_hit else 'No'}",
        f"**Depth bound hit:** {'Yes' if response.depth_bound_hit else 'No'}",
        "**Human approval required:** Yes",
        "",
        "## Findings",
        "",
        "| Property | Kind | Status | Result |",
        "|---|---|---|---|",
    ]
    for finding in response.findings:
        lines.append(
            "| "
            + " | ".join(
                _escape_markdown_cell(value)
                for value in (
                    finding.property_id,
                    finding.kind,
                    finding.status,
                    finding.message,
                )
            )
            + " |"
        )
    for finding in response.findings:
        if finding.counterexample is None:
            continue
        lines.extend(
            [
                "",
                f"### Counterexample: {_escape_markdown_cell(finding.property_id)}",
                "",
                finding.counterexample.explanation or finding.message,
            ]
        )
        if finding.counterexample.before is not None:
            lines.extend(
                [
                    "",
                    "**Before state:**",
                    "",
                    _fenced_json(finding.counterexample.before),
                ]
            )
        if finding.counterexample.after is not None:
            lines.extend(
                [
                    "",
                    "**After state:**",
                    "",
                    _fenced_json(finding.counterexample.after),
                ]
            )
        if finding.counterexample.transitions:
            transitions = [
                transition.model_dump(mode="json")
                for transition in finding.counterexample.transitions
            ]
            lines.extend(
                [
                    "",
                    f"**Transition path** (loop starts at index "
                    f"{finding.counterexample.loop_start_index!s}):",
                    "",
                    _fenced_json(transitions),
                ]
            )
    lines.extend(["", "---", "AI-proposed specifications are not verification authority."])
    return "\n".join(lines)


def _escape_markdown_cell(value: str) -> str:
    return value.replace("|", r"\|").replace("\r", " ").replace("\n", " ")


def _fenced_json(value: object) -> str:
    content = json.dumps(value, indent=2, ensure_ascii=False)
    longest_backticks = max(
        (len(run) for run in _backtick_runs(content)),
        default=0,
    )
    fence = "`" * max(3, longest_backticks + 1)
    return f"{fence}json\n{content}\n{fence}"


def _backtick_runs(content: str) -> Iterable[str]:
    run = ""
    for character in content:
        if character == "`":
            run += character
        elif run:
            yield run
            run = ""
    if run:
        yield run
