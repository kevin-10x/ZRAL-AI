from __future__ import annotations

import ast
import hashlib
import itertools
import json
import math
import re
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import ValidationError

from app.codex.foundation import (
    ArtefactKind,
    ArtefactReport,
    ArtefactStatus,
    CodegenInput,
    InspectedArtefact,
)
from app.codex.foundation.inspector import ArtefactInspector
from app.codex.testing.models import (
    ApiTestBinding,
    GeneratedTestFile,
    TestGenerationReport,
    TestGenerationWarning,
)
from app.phase5.state_machines import State, StateMachine, Transition
from app.schemas.requirements import GeneratedRequirements, RequirementCandidate
from app.schemas.verification import (
    FormalVerificationResponse,
    FormalVerificationSpec,
)

_MAX_BOUNDARY_CASES = 32
_MAX_BOUNDARY_COMBINATIONS = 4096
_ALLOWED_HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}


class TestGenerationError(ValueError):
    pass


@dataclass(frozen=True)
class _RequirementRecord:
    source_id: str
    code: str
    title: str
    description: str
    acceptance_criteria: tuple[str, ...]


class TestingEngine:
    """Generate reviewable pytest files from approved formal and requirement artefacts."""

    def generate(
        self,
        artefact_report: ArtefactReport,
        api_bindings: tuple[ApiTestBinding, ...] = (),
    ) -> TestGenerationReport:
        CodegenInput.from_report(artefact_report)
        warnings: list[TestGenerationWarning] = []
        files: list[GeneratedTestFile] = []
        parsed: list[tuple[InspectedArtefact, Any]] = []

        for item in artefact_report.present:
            artefact = item.artefact
            actual_hash = hashlib.sha256(item.raw_content).hexdigest()
            if actual_hash != artefact.contentHash:
                warnings.append(
                    TestGenerationWarning(
                        "artefact_hash_mismatch",
                        "Inspected bytes do not match the recorded hash; the artefact was skipped.",
                        artefact.id,
                    )
                )
                continue
            try:
                raw_data = json.loads(item.raw_content)
                content, _ = ArtefactInspector._unwrap_envelope(raw_data)
                validated = ArtefactInspector._validate_content(
                    artefact.kind,
                    content,
                )
            except (json.JSONDecodeError, ValidationError, ValueError) as error:
                warnings.append(
                    TestGenerationWarning(
                        "artefact_revalidation_failed",
                        f"Artefact could not be revalidated and was skipped: {self._safe_error(error)}",
                        artefact.id,
                    )
                )
                continue
            parsed.append((item, validated))

        formal_items = [
            (item, content)
            for item, content in parsed
            if item.artefact.kind is ArtefactKind.FORMAL
        ]
        for item, spec in formal_items:
            if item.artefact.status is not ArtefactStatus.APPROVED:
                warnings.append(
                    TestGenerationWarning(
                        "formal_spec_not_approved",
                        "Formal tests were not generated from this artefact because it is not approved.",
                        item.artefact.id,
                    )
                )
                continue
            self._warn_if_unverified(item, formal_items, parsed, warnings)
            if not spec.operations and not spec.invariants:
                warnings.append(
                    TestGenerationWarning(
                        "formal_contracts_empty",
                        "The approved formal artefact has no operations or invariants to cover.",
                        item.artefact.id,
                    )
                )
            else:
                try:
                    files.append(self._generate_contract_tests(item, spec))
                except TestGenerationError as error:
                    warnings.append(
                        TestGenerationWarning(
                            "formal_test_generation_failed",
                            str(error),
                            item.artefact.id,
                        )
                    )
            if spec.states:
                try:
                    files.append(
                        self._generate_state_machine_tests(item, spec, warnings)
                    )
                except (TestGenerationError, ValueError) as error:
                    warnings.append(
                        TestGenerationWarning(
                            "state_machine_test_generation_failed",
                            str(error),
                            item.artefact.id,
                        )
                    )

        requirement_items = [
            (item, content)
            for item, content in parsed
            if item.artefact.kind is ArtefactKind.REQUIREMENT
        ]
        approved_requirements: list[_RequirementRecord] = []
        for item, content in requirement_items:
            if item.artefact.status is not ArtefactStatus.APPROVED:
                warnings.append(
                    TestGenerationWarning(
                        "requirements_not_approved",
                        "API tests were not generated from this artefact because it is not approved.",
                        item.artefact.id,
                    )
                )
                continue
            approved_requirements.extend(
                self._requirement_records(item.artefact.id, content, warnings)
            )
        if approved_requirements:
            try:
                files.append(
                    self._generate_api_tests(
                        approved_requirements,
                        api_bindings,
                        tuple(item for item, _ in requirement_items if item.artefact.status is ArtefactStatus.APPROVED),
                        warnings,
                    )
                )
            except TestGenerationError as error:
                warnings.append(
                    TestGenerationWarning(
                        "api_test_generation_failed",
                        str(error),
                    )
                )
        elif not requirement_items:
            warnings.append(
                TestGenerationWarning(
                    "requirements_missing",
                    "No valid requirement artefact was available for API test generation.",
                )
            )

        for issue in artefact_report.missing:
            warnings.append(
                TestGenerationWarning(
                    "input_missing",
                    f"{issue.kind.value if issue.kind else 'Input'}: {issue.message}",
                    issue.id,
                )
            )
        for issue in artefact_report.invalid:
            warnings.append(
                TestGenerationWarning(
                    "input_invalid",
                    f"{issue.kind.value if issue.kind else 'Input'}: {issue.message}",
                    issue.id,
                )
            )
        for error in artefact_report.inspection_errors:
            warnings.append(
                TestGenerationWarning("inspection_error", error)
            )

        return TestGenerationReport(
            files=tuple(files),
            missing_inputs=artefact_report.missing,
            invalid_inputs=artefact_report.invalid,
            warnings=tuple(warnings),
        )

    @staticmethod
    def _warn_if_unverified(
        formal_item: InspectedArtefact,
        formal_items: list[tuple[InspectedArtefact, FormalVerificationSpec]],
        parsed: list[tuple[InspectedArtefact, Any]],
        warnings: list[TestGenerationWarning],
    ) -> None:
        approved_formal_hashes = {
            item.artefact.id: item.artefact.contentHash
            for item, _ in formal_items
            if item.artefact.status is ArtefactStatus.APPROVED
        }
        has_passing_linked_run = False
        for item, content in parsed:
            if (
                item.artefact.kind is ArtefactKind.VERIFICATION
                and item.artefact.status is ArtefactStatus.APPROVED
                and item.source_artefact_id == formal_item.artefact.id
                and item.source_content_hash
                == approved_formal_hashes.get(formal_item.artefact.id)
                and isinstance(content, FormalVerificationResponse)
                and content.status == "passed"
                and all(finding.status == "passed" for finding in content.findings)
            ):
                has_passing_linked_run = True
                break
        if not has_passing_linked_run:
            warnings.append(
                TestGenerationWarning(
                    "formal_spec_not_verified",
                    "Tests are generated from the approved specification, but no approved passing verification report is linked to this exact version.",
                    formal_item.artefact.id,
                )
            )

    def _generate_contract_tests(
        self,
        item: InspectedArtefact,
        spec: FormalVerificationSpec,
    ) -> GeneratedTestFile:
        state_types = {variable.name: variable.type for variable in spec.state_variables}
        if len(state_types) != len(spec.state_variables):
            raise TestGenerationError("Formal state variable names must be unique.")
        ambiguous_state_names = [
            name
            for name in state_types
            if name.endswith("_prime")
            and name.removesuffix("_prime") in state_types
        ]
        if ambiguous_state_names:
            raise TestGenerationError(
                "State variable names conflict with post-state notation: "
                + ", ".join(sorted(ambiguous_state_names))
            )
        operation_names = [operation.name for operation in spec.operations]
        if len(operation_names) != len(set(operation_names)):
            raise TestGenerationError("Formal operation names must be unique.")
        source = self._format_source(item)
        invariant_expressions: list[tuple[str, str]] = []
        invariant_generation_errors: list[str] = []
        for invariant in spec.invariants:
            try:
                tree = self._parse_contract_expression(
                    invariant,
                    state_types,
                    {},
                    mode="invariant",
                )
                invariant_expressions.append(
                    (
                        invariant,
                        self._render_expression(
                            tree,
                            state_types,
                            {},
                            mode="invariant",
                        ),
                    )
                )
            except TestGenerationError as error:
                invariant_generation_errors.append(f"{invariant}: {error}")

        lines = [
            *self._header(source),
            "from collections.abc import Mapping",
            "import pytest",
            "",
        ]
        if invariant_generation_errors:
            lines.extend(
                [
                    "def test_formal_invariants_are_executable():",
                    f"    pytest.fail({self._py_literal('Formal invariant test generation failed: ' + '; '.join(invariant_generation_errors))})",
                    "",
                ]
            )
        if invariant_expressions:
            lines.extend(
                [
                    "def _assert_formal_invariants(state, operation):",
                ]
            )
            for index, (source_expression, expression) in enumerate(
                invariant_expressions,
                start=1,
            ):
                message = (
                    f"FORMAL INVARIANT VIOLATION [{index}: {source_expression}] "
                    "after operation {operation}; state={state!r}"
                )
                lines.append(
                    f"    assert ({expression}), {self._py_literal(message)}.format(operation=operation, state=state)"
                )
            lines.append("")

        if not spec.operations and invariant_expressions:
            lines.extend(
                [
                    "def test_initial_state_satisfies_formal_invariants(codex_contract_target):",
                    "    state = codex_contract_target.initial_state()",
                    "    assert isinstance(state, Mapping), 'initial_state() must return a mapping'",
                    "    _assert_formal_invariants(state, 'initial state')",
                    "",
                ]
            )

        for operation in spec.operations:
            test_name = f"test_{self._slug(operation.name)}_contract_boundaries"
            parameter_types = dict(operation.parameters)
            if set(state_types) & set(parameter_types):
                lines.extend(
                    [
                        f"def {test_name}():",
                        f"    pytest.fail({self._py_literal(f'Operation {operation.name} reuses a state-variable name as a parameter.')})",
                        "",
                    ]
                )
                continue
            try:
                precondition_trees = [
                    self._parse_contract_expression(
                        expression,
                        state_types,
                        parameter_types,
                        mode="precondition",
                    )
                    for expression in operation.preconditions
                ]
                postcondition_trees = [
                    (
                        expression,
                        self._parse_contract_expression(
                            expression,
                            state_types,
                            parameter_types,
                            mode="postcondition",
                        ),
                    )
                    for expression in operation.postconditions
                ]
                invariant_before_trees = [
                    self._parse_contract_expression(
                        expression,
                        state_types,
                        {},
                        mode="invariant",
                    )
                    for expression in spec.invariants
                ]
                cases, truncated = self._boundary_cases(
                    state_types,
                    parameter_types,
                    precondition_trees,
                    invariant_before_trees,
                    [
                        tree
                        for _, tree in postcondition_trees
                    ],
                )
                precondition_code = [
                    self._render_expression(
                        tree,
                        state_types,
                        parameter_types,
                        mode="precondition",
                    )
                    for tree in precondition_trees
                ]
                postcondition_code = [
                    (
                        expression,
                        self._render_expression(
                            tree,
                            state_types,
                            parameter_types,
                            mode="postcondition",
                        ),
                    )
                    for expression, tree in postcondition_trees
                ]
                modified_state_variables = {
                    node.id.removesuffix("_prime")
                    for _, tree in postcondition_trees
                    for node in ast.walk(tree)
                    if isinstance(node, ast.Name)
                    and node.id.endswith("_prime")
                    and node.id.removesuffix("_prime") in state_types
                }
            except TestGenerationError as error:
                lines.extend(
                    [
                        f"def {test_name}():",
                        f"    pytest.fail({self._py_literal(f'Cannot safely generate contract test for {operation.name}: {error}')})",
                        "",
                    ]
                )
                continue

            if truncated:
                lines.extend(
                    [
                        f"def test_{self._slug(operation.name)}_boundary_cases_are_complete():",
                        f"    pytest.fail({self._py_literal(f'Boundary case search for {operation.name} exceeded the deterministic case limit; review and add cases manually.')})",
                        "",
                    ]
                )
            if not cases:
                lines.extend(
                    [
                        f"def {test_name}():",
                        f"    pytest.fail({self._py_literal(f'No valid boundary input could be derived for operation {operation.name}; add an explicit test binding.')})",
                        "",
                    ]
                )
                continue

            lines.extend(
                [
                    f"def {test_name}(codex_contract_target):",
                    f"    cases = {self._py_literal(cases)}",
                    "    for case in cases:",
                    "        before = dict(case['before'])",
                    "        parameters = dict(case['parameters'])",
                ]
            )
            for expression, code in zip(
                operation.preconditions,
                precondition_code,
                strict=True,
            ):
                lines.append(
                    f"        assert ({code}), {self._py_literal(f'Generated test input violates precondition: {expression}')}"
                )
            for expression, tree in zip(
                spec.invariants,
                invariant_before_trees,
                strict=True,
            ):
                code = self._render_expression(
                    tree,
                    state_types,
                    {},
                    mode="precondition",
                )
                lines.append(
                    f"        assert ({code}), {self._py_literal(f'Generated test input violates initial invariant: {expression}')}"
                )
            lines.extend(
                [
                    f"        after = codex_contract_target.invoke({self._py_literal(operation.name)}, before, parameters)",
                    "        assert isinstance(after, Mapping), 'invoke() must return the post-state mapping'",
                ]
            )
            for variable_name in sorted(
                set(state_types) - modified_state_variables
            ):
                lines.extend(
                    [
                        f"        assert {self._py_literal(variable_name)} in after, "
                        f"{self._py_literal(f'FRAME CONDITION VIOLATION: missing unchanged state variable {variable_name}')}",
                        f"        assert after[{self._py_literal(variable_name)}] == before[{self._py_literal(variable_name)}], "
                        f"{self._py_literal(f'FRAME CONDITION VIOLATION: operation {operation.name} changed {variable_name}')}",
                    ]
                )
            if invariant_expressions:
                lines.append("        _assert_formal_invariants(after, " + self._py_literal(operation.name) + ")")
            for expression, code in postcondition_code:
                message = f"POSTCONDITION VIOLATION [{expression}] for operation {operation.name}"
                lines.append(
                    f"        assert ({code}), {self._py_literal(message)}"
                )
            lines.append("")
            if truncated:
                lines.append(
                    f"# More valid boundary combinations exist for {operation.name}; generation was capped."
                )
        return GeneratedTestFile(
            path=f"tests/generated/test_formal_contracts_{self._slug(item.artefact.id)}.py",
            content="\n".join(lines),
            source_artefacts=(source,),
        )

    def _generate_state_machine_tests(
        self,
        item: InspectedArtefact,
        spec: FormalVerificationSpec,
        warnings: list[TestGenerationWarning],
    ) -> GeneratedTestFile:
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
        initial_leaf = machine.enter(spec.initial)
        queue: list[tuple[str, tuple[tuple[str, str], ...]]] = [(initial_leaf, ())]
        visited = {initial_leaf}
        covered_transitions: set[str] = set()
        paths: list[tuple[tuple[tuple[str, str], ...], str]] = []
        cursor = 0
        while cursor < len(queue):
            current_state, current_path = queue[cursor]
            cursor += 1
            active_states = set(machine.ancestors(current_state))
            for transition in spec.transitions:
                if transition.source not in active_states:
                    continue
                next_state = machine.enter(transition.target)
                next_path = (*current_path, (transition.id, next_state))
                if transition.id not in covered_transitions:
                    paths.append((next_path, next_state))
                    covered_transitions.add(transition.id)
                if next_state not in visited:
                    visited.add(next_state)
                    queue.append((next_state, next_path))

        unreachable = [
            transition.id
            for transition in spec.transitions
            if transition.id not in covered_transitions
        ]
        if unreachable:
            warnings.append(
                TestGenerationWarning(
                    "unreachable_transitions",
                    f"State-machine transitions are not reachable from the initial state: {', '.join(unreachable)}.",
                    item.artefact.id,
                )
            )
        lines = [
            *self._header(self._format_source(item)),
            "import pytest",
            "",
        ]
        if paths:
            path_cases = [
                {
                    "steps": [
                        {
                            "transition_id": transition_id,
                            "expected_state": expected_state,
                        }
                        for transition_id, expected_state in path
                    ],
                    "final_state": final_state,
                }
                for path, final_state in paths[:500]
            ]
            lines.extend(
                [
                    f"TRANSITION_PATHS = {self._py_literal(path_cases)}",
                    "",
                    "@pytest.mark.parametrize(",
                    '    "case",',
                    "    TRANSITION_PATHS,",
                    '    ids=lambda case: case["steps"][-1]["transition_id"],',
                    ")",
                    "def test_reachable_transition_path_is_implemented(codex_state_machine, case):",
                    "    state = codex_state_machine.initial_state()",
                    "    for step in case['steps']:",
                    "        state = codex_state_machine.transition(state, step['transition_id'])",
                    "        assert state == step['expected_state'], (",
                    '            f"STATE MACHINE TRANSITION VIOLATION [{step[\'transition_id\']}]: "',
                    '            f"expected {step[\'expected_state\']!r}, got {state!r}"',
                    "        )",
                    "    assert state == case['final_state']",
                    "",
                ]
            )
        else:
            lines.extend(
                [
                    "def test_initial_state_is_implemented(codex_state_machine):",
                    "    state = codex_state_machine.initial_state()",
                    f"    assert state == {self._py_literal(initial_leaf)}, "
                    f"'STATE MACHINE INITIAL-STATE VIOLATION: expected {initial_leaf!r}, got {{state!r}}'",
                    "",
                ]
            )
        if len(paths) > 500:
            lines.extend(
                [
                    "def test_transition_path_generation_limit_is_not_exceeded():",
                    f"    pytest.fail({self._py_literal(f'{len(paths)} transition paths exceed the 500-case cap; split and review the generated suite.')})",
                    "",
                ]
            )
        return GeneratedTestFile(
            path=f"tests/generated/test_state_machine_{self._slug(item.artefact.id)}.py",
            content="\n".join(lines),
            source_artefacts=(self._format_source(item),),
        )

    def _generate_api_tests(
        self,
        requirements: list[_RequirementRecord],
        bindings: tuple[ApiTestBinding, ...],
        sources: tuple[InspectedArtefact, ...],
        warnings: list[TestGenerationWarning],
    ) -> GeneratedTestFile:
        by_code: dict[str, list[ApiTestBinding]] = {}
        for binding in bindings:
            self._validate_api_binding(binding)
            by_code.setdefault(binding.requirement_code, []).append(binding)

        cases: list[dict[str, Any]] = []
        unmapped: list[str] = []
        approved_codes = {requirement.code for requirement in requirements}
        for binding_code in by_code:
            if binding_code not in approved_codes:
                warnings.append(
                    TestGenerationWarning(
                        "api_binding_unknown_requirement",
                        f"API test binding references unknown or unapproved requirement '{binding_code}'.",
                    )
                )
        for index, requirement in enumerate(requirements, start=1):
            requirement_key = requirement.code or f"{requirement.source_id}:item-{index}"
            matching_bindings = by_code.get(requirement.code, [])
            if not requirement.code or not matching_bindings:
                unmapped.append(requirement_key)
                continue
            for binding_index, binding in enumerate(matching_bindings, start=1):
                cases.append(
                    {
                        "test_id": (
                            f"{requirement.source_id}-{requirement.code}-"
                            f"{index}-{binding.case_name or binding_index}"
                        ),
                        "requirement_code": requirement.code,
                        "title": requirement.title,
                        "description": requirement.description,
                        "acceptance_criteria": list(requirement.acceptance_criteria),
                        "method": binding.method.upper(),
                        "path": binding.path,
                        "expected_statuses": list(binding.expected_statuses),
                        "request_json": binding.request_json,
                        "query_params": binding.query_params,
                        "expected_json": binding.expected_json,
                    }
                )

        lines = [
            "# Generated by Zral Codex Testing. Status: generated_unverified.",
            "# Human review is required; generated tests are not proof of correctness.",
            *[self._format_source(item) for item in sources],
            "import pytest",
            "",
        ]
        if cases:
            lines.extend(
                [
                    f"API_REQUIREMENT_CASES = {self._py_literal(cases)}",
                    "",
                    "def _assert_json_subset(actual, expected, requirement_code):",
                    "    assert isinstance(actual, dict), (",
                    '        f"API REQUIREMENT VIOLATION [{requirement_code}]: response is not a JSON object"',
                    "    )",
                    "    for key, expected_value in expected.items():",
                    "        assert key in actual, (",
                    '            f"API REQUIREMENT VIOLATION [{requirement_code}]: missing JSON field {key!r}"',
                    "        )",
                    "        actual_value = actual[key]",
                    "        if isinstance(expected_value, dict):",
                    "            _assert_json_subset(actual_value, expected_value, requirement_code)",
                    "        else:",
                    "            assert actual_value == expected_value, (",
                    '                f"API REQUIREMENT VIOLATION [{requirement_code}]: "',
                    '                f"field {key!r}: expected {expected_value!r}, got {actual_value!r}"',
                    "            )",
                    "",
                    "@pytest.mark.parametrize(",
                    '    "case",',
                    "    API_REQUIREMENT_CASES,",
                    '    ids=lambda case: case["test_id"],',
                    ")",
                    "def test_api_requirement(case, api_client):",
                    "    response = api_client.request(",
                    '        case["method"],',
                    '        case["path"],',
                    '        params=case["query_params"],',
                    '        json=case["request_json"],',
                    "    )",
                    "    assert response.status_code in case['expected_statuses'], (",
                    '        f"API REQUIREMENT VIOLATION [{case[\'requirement_code\']}]: "',
                    '        f"expected status in {case[\'expected_statuses\']}, got {response.status_code}"',
                    "    )",
                    "    if case['expected_json'] is not None:",
                    "        _assert_json_subset(",
                    "            response.json(),",
                    "            case['expected_json'],",
                    "            case['requirement_code'],",
                    "        )",
                    "",
                ]
            )
        if unmapped:
            lines.extend(
                [
                    "def test_all_approved_requirements_have_api_test_bindings():",
                    f"    missing = {self._py_literal(unmapped)}",
                    "    assert not missing, (",
                    '        "API TEST COVERAGE GAP: add reviewed ApiTestBinding values for: "',
                    '        + ", ".join(missing)',
                    "    )",
                    "",
                ]
            )
            warnings.append(
                TestGenerationWarning(
                    "api_bindings_missing",
                    f"{len(unmapped)} approved requirement(s) have no API test binding.",
                )
            )
        return GeneratedTestFile(
            path="tests/generated/test_api_requirements.py",
            content="\n".join(lines),
            source_artefacts=tuple(
                self._format_source(item) for item in sources
            ),
        )

    @staticmethod
    def _validate_api_binding(binding: ApiTestBinding) -> None:
        if not isinstance(binding.method, str):
            raise TestGenerationError("API test binding method must be a string.")
        method = binding.method.upper()
        if method not in _ALLOWED_HTTP_METHODS:
            raise TestGenerationError(
                f"Unsupported API test method '{binding.method}'."
            )
        if (
            not isinstance(binding.requirement_code, str)
            or not binding.requirement_code
            or not isinstance(binding.path, str)
            or not binding.path.startswith("/")
            or binding.path.startswith("//")
            or "\\" in binding.path
            or "?" in binding.path
            or "#" in binding.path
            or any(ord(character) < 32 for character in binding.path)
            or any(part == ".." for part in binding.path.split("/"))
        ):
            raise TestGenerationError(
                "API test bindings require a requirement code and a safe relative URL path."
            )
        if not isinstance(binding.expected_statuses, tuple) or not binding.expected_statuses or any(
            not isinstance(status, int)
            or isinstance(status, bool)
            or status < 100
            or status > 599
            for status in binding.expected_statuses
        ):
            raise TestGenerationError(
                f"API test binding for '{binding.requirement_code}' needs valid expected status codes."
            )
        if binding.query_params is not None and not isinstance(binding.query_params, dict):
            raise TestGenerationError("API test query parameters must be a JSON object.")
        if binding.expected_json is not None and not isinstance(binding.expected_json, dict):
            raise TestGenerationError("API test expected JSON must be a JSON object.")
        try:
            json.dumps(
                {
                    "request_json": binding.request_json,
                    "query_params": binding.query_params,
                    "expected_json": binding.expected_json,
                },
                allow_nan=False,
            )
        except (TypeError, ValueError) as error:
            raise TestGenerationError(
                f"API test binding for '{binding.requirement_code}' must use JSON-compatible values."
            ) from error

    @staticmethod
    def _requirement_records(
        source_id: str,
        content: GeneratedRequirements | list[RequirementCandidate],
        warnings: list[TestGenerationWarning],
    ) -> list[_RequirementRecord]:
        candidates = (
            [*content.functional_requirements, *content.non_functional_requirements]
            if isinstance(content, GeneratedRequirements)
            else content
        )
        records: list[_RequirementRecord] = []
        for index, requirement in enumerate(candidates, start=1):
            if not requirement.requirement_code:
                warnings.append(
                    TestGenerationWarning(
                        "requirement_code_missing",
                        f"Approved requirement #{index} in artefact '{source_id}' has no stable requirement code.",
                        source_id,
                    )
                )
            records.append(
                _RequirementRecord(
                    source_id=source_id,
                    code=requirement.requirement_code,
                    title=requirement.title,
                    description=requirement.description,
                    acceptance_criteria=tuple(requirement.acceptance_criteria),
                )
            )
        return records

    @classmethod
    def _boundary_cases(
        cls,
        state_types: dict[str, str],
        parameter_types: dict[str, str],
        preconditions: list[ast.Expression],
        invariants: list[ast.Expression],
        postconditions: list[ast.Expression],
    ) -> tuple[list[dict[str, Any]], bool]:
        variables = {**state_types, **parameter_types}
        domains = {
            name: cls._default_domain(variable_type)
            for name, variable_type in variables.items()
        }
        for tree in (*preconditions, *invariants, *postconditions):
            try:
                cls._add_boundary_values(tree, variables, domains)
            except (OverflowError, ValueError) as error:
                raise TestGenerationError(
                    "A numeric boundary cannot be represented safely."
                ) from error

        names = tuple(variables)
        def is_valid(values: dict[str, Any]) -> bool:
            try:
                return all(
                    bool(cls._evaluate(tree.body, values))
                    for tree in (*preconditions, *invariants)
                )
            except (ArithmeticError, KeyError, TypeError, ValueError):
                return False

        combinations = math.prod(len(domains[name]) for name in names)
        if combinations > _MAX_BOUNDARY_COMBINATIONS:
            return [], True
        valid_values: list[dict[str, Any]] = []
        products = itertools.product(*(domains[name] for name in names))
        for values in products:
            candidate = dict(zip(names, values, strict=True))
            if is_valid(candidate):
                valid_values.append(candidate)

        unique: dict[str, dict[str, Any]] = {}
        for values in valid_values:
            key = json.dumps(values, sort_keys=True, separators=(",", ":"))
            unique[key] = values
        all_cases = list(unique.values())
        truncated = len(all_cases) > _MAX_BOUNDARY_CASES
        chosen = all_cases[:_MAX_BOUNDARY_CASES]
        cases: list[dict[str, Any]] = []
        for values in chosen:
            cases.append(
                {
                    "before": {name: values[name] for name in state_types},
                    "parameters": {name: values[name] for name in parameter_types},
                }
            )
        return cases, truncated

    @staticmethod
    def _default_domain(variable_type: str) -> list[int | float | bool]:
        if variable_type == "bool":
            return [False, True]
        if variable_type == "real":
            return [-1.0, 0.0, 1.0]
        return [-1, 0, 1]

    @classmethod
    def _add_boundary_values(
        cls,
        tree: ast.Expression,
        variables: dict[str, str],
        domains: dict[str, list[int | float | bool]],
    ) -> None:
        for node in ast.walk(tree):
            if not isinstance(node, ast.Compare) or len(node.ops) != 1:
                continue
            pairs = ((node.left, node.comparators[0]), (node.comparators[0], node.left))
            for name_node, constant_node in pairs:
                if not isinstance(name_node, ast.Name) or not isinstance(
                    constant_node,
                    ast.Constant,
                ):
                    continue
                variable_name = (
                    name_node.id
                    if name_node.id in variables
                    else name_node.id.removesuffix("_prime")
                )
                if variable_name not in variables:
                    continue
                constant = constant_node.value
                if not isinstance(constant, (bool, int, float)):
                    continue
                variable_type = variables[variable_name]
                if variable_type == "bool":
                    candidates: list[int | float | bool] = [False, True]
                elif variable_type == "real":
                    number = float(constant)
                    candidates = [number - 1.0, number, number + 1.0]
                else:
                    number = float(constant)
                    candidates = sorted(
                        {
                            math.floor(number) - 1,
                            math.floor(number),
                            math.ceil(number),
                            math.ceil(number) + 1,
                        }
                    )
                for candidate in candidates:
                    if not any(
                        type(candidate) is type(existing) and candidate == existing
                        for existing in domains[variable_name]
                    ):
                        domains[variable_name].append(candidate)

    @classmethod
    def _parse_contract_expression(
        cls,
        expression: str,
        state_types: dict[str, str],
        parameter_types: dict[str, str],
        *,
        mode: Literal["precondition", "postcondition", "invariant"],
    ) -> ast.Expression:
        normalized = expression.replace("&&", " and ").replace("||", " or ")
        normalized = normalized.replace("'", "_prime")
        try:
            tree = ast.parse(normalized, mode="eval")
        except SyntaxError as error:
            raise TestGenerationError(
                f"Invalid expression syntax: {error.msg}."
            ) from error
        valid_names = set(state_types) | set(parameter_types)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Name):
                continue
            name = node.id
            if name in {"true", "false"}:
                if name in state_types or name in parameter_types:
                    raise TestGenerationError(
                        f"Identifier '{name}' is reserved as a boolean literal."
                    )
                continue
            if name in parameter_types:
                if (
                    name.endswith("_prime")
                    and name.removesuffix("_prime") in state_types
                ):
                    raise TestGenerationError(
                        f"Parameter '{name}' conflicts with post-state notation."
                    )
                continue
            if name.endswith("_prime"):
                base_name = name.removesuffix("_prime")
                if base_name in state_types:
                    if mode == "precondition":
                        raise TestGenerationError(
                            f"Primed identifier '{name}' is not valid in a precondition."
                        )
                    continue
                if name in state_types:
                    continue
                raise TestGenerationError(f"Unknown identifier '{name}'.")
            elif name not in valid_names:
                raise TestGenerationError(f"Unknown identifier '{name}'.")
        cls._validate_expression_nodes(tree)
        return tree

    @staticmethod
    def _validate_expression_nodes(tree: ast.Expression) -> None:
        for node in ast.walk(tree):
            if isinstance(node, (ast.Expression, ast.Load, ast.Name)):
                continue
            if isinstance(node, ast.Constant):
                if isinstance(node.value, (bool, int, float)):
                    if isinstance(node.value, float) and not math.isfinite(node.value):
                        raise TestGenerationError(
                            "Non-finite numeric literals are not supported."
                        )
                    continue
                raise TestGenerationError("Only numeric and boolean literals are supported.")
            if isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
                continue
            if isinstance(node, ast.UnaryOp) and isinstance(
                node.op,
                (ast.Not, ast.USub, ast.UAdd),
            ):
                continue
            if isinstance(node, ast.BinOp) and isinstance(
                node.op,
                (ast.Add, ast.Sub, ast.Mult, ast.Div),
            ):
                continue
            if isinstance(node, ast.Compare):
                if len(node.ops) == 1 and isinstance(
                    node.ops[0],
                    (ast.Eq, ast.NotEq, ast.Gt, ast.GtE, ast.Lt, ast.LtE),
                ):
                    continue
                raise TestGenerationError("Only single supported comparisons are accepted.")
            if isinstance(node, ast.IfExp):
                continue
            if isinstance(
                node,
                (
                    ast.And,
                    ast.Or,
                    ast.Not,
                    ast.USub,
                    ast.UAdd,
                    ast.Add,
                    ast.Sub,
                    ast.Mult,
                    ast.Div,
                    ast.Eq,
                    ast.NotEq,
                    ast.Gt,
                    ast.GtE,
                    ast.Lt,
                    ast.LtE,
                ),
            ):
                continue
            raise TestGenerationError(
                f"Unsupported expression element '{node.__class__.__name__}'."
            )

    @classmethod
    def _render_expression(
        cls,
        tree: ast.Expression,
        state_types: dict[str, str],
        parameter_types: dict[str, str],
        *,
        mode: Literal["precondition", "postcondition", "invariant"],
    ) -> str:
        def render(node: ast.AST) -> str:
            if isinstance(node, ast.Expression):
                return render(node.body)
            if isinstance(node, ast.Constant):
                return cls._py_literal(node.value)
            if isinstance(node, ast.Name):
                if node.id == "true":
                    return "True"
                if node.id == "false":
                    return "False"
                if node.id in parameter_types:
                    return f"parameters[{cls._py_literal(node.id)}]"
                if node.id.endswith("_prime"):
                    base_name = node.id.removesuffix("_prime")
                    if base_name in state_types:
                        if mode == "invariant":
                            return f"state[{cls._py_literal(base_name)}]"
                        return f"after[{cls._py_literal(base_name)}]"
                state_name = cls._py_literal(node.id)
                state_variable = "state" if mode == "invariant" else "before"
                return f"{state_variable}[{state_name}]"
            if isinstance(node, ast.BoolOp):
                operator = " and " if isinstance(node.op, ast.And) else " or "
                return "(" + operator.join(render(value) for value in node.values) + ")"
            if isinstance(node, ast.UnaryOp):
                operator = (
                    "not "
                    if isinstance(node.op, ast.Not)
                    else "-"
                    if isinstance(node.op, ast.USub)
                    else "+"
                )
                return f"({operator}{render(node.operand)})"
            if isinstance(node, ast.BinOp):
                operators = {
                    ast.Add: "+",
                    ast.Sub: "-",
                    ast.Mult: "*",
                    ast.Div: "/",
                }
                operator = next(
                    symbol
                    for node_type, symbol in operators.items()
                    if isinstance(node.op, node_type)
                )
                return f"({render(node.left)} {operator} {render(node.right)})"
            if isinstance(node, ast.Compare):
                operators = {
                    ast.Eq: "==",
                    ast.NotEq: "!=",
                    ast.Gt: ">",
                    ast.GtE: ">=",
                    ast.Lt: "<",
                    ast.LtE: "<=",
                }
                operator = next(
                    symbol
                    for node_type, symbol in operators.items()
                    if isinstance(node.ops[0], node_type)
                )
                return f"({render(node.left)} {operator} {render(node.comparators[0])})"
            if isinstance(node, ast.IfExp):
                return (
                    f"({render(node.body)} if {render(node.test)} "
                    f"else {render(node.orelse)})"
                )
            raise TestGenerationError(
                f"Unsupported expression element '{node.__class__.__name__}'."
            )

        return render(tree)

    @classmethod
    def _evaluate(cls, node: ast.AST, values: dict[str, Any]) -> Any:
        if isinstance(node, ast.Expression):
            return cls._evaluate(node.body, values)
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            if node.id == "true":
                return True
            if node.id == "false":
                return False
            if node.id in values:
                return values[node.id]
            if node.id.endswith("_prime"):
                base_name = node.id.removesuffix("_prime")
                if base_name in values:
                    return values[base_name]
                raise TestGenerationError(
                    "Pre-state boundary search cannot use unknown primed variables."
                )
            return values[node.id]
        if isinstance(node, ast.BoolOp):
            if isinstance(node.op, ast.And):
                return all(cls._evaluate(value, values) for value in node.values)
            return any(cls._evaluate(value, values) for value in node.values)
        if isinstance(node, ast.UnaryOp):
            value = cls._evaluate(node.operand, values)
            if isinstance(node.op, ast.Not):
                return not value
            if isinstance(node.op, ast.USub):
                return -value
            return +value
        if isinstance(node, ast.BinOp):
            left = cls._evaluate(node.left, values)
            right = cls._evaluate(node.right, values)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            return left / right
        if isinstance(node, ast.Compare):
            left = cls._evaluate(node.left, values)
            right = cls._evaluate(node.comparators[0], values)
            operator = node.ops[0]
            if isinstance(operator, ast.Eq):
                return left == right
            if isinstance(operator, ast.NotEq):
                return left != right
            if isinstance(operator, ast.Gt):
                return left > right
            if isinstance(operator, ast.GtE):
                return left >= right
            if isinstance(operator, ast.Lt):
                return left < right
            return left <= right
        if isinstance(node, ast.IfExp):
            branch = node.body if cls._evaluate(node.test, values) else node.orelse
            return cls._evaluate(branch, values)
        raise TestGenerationError(
            f"Unsupported expression element '{node.__class__.__name__}'."
        )

    @staticmethod
    def _format_source(item: InspectedArtefact) -> str:
        artifact = item.artefact
        version = artifact.version or artifact.contentHash[:12]
        return (
            f"# Source: {artifact.kind.value}:{artifact.id}@{version} "
            f"(sha256:{artifact.contentHash})"
        )

    @staticmethod
    def _header(source: str) -> list[str]:
        return [
            "# Generated by Zral Codex Testing. Status: generated_unverified.",
            "# Human review is required; generated tests are not proof of correctness.",
            source,
            "",
        ]

    @staticmethod
    def _slug(value: str) -> str:
        slug = re.sub(r"[^A-Za-z0-9_]+", "_", value).strip("_").lower()
        if not slug or slug[0].isdigit():
            slug = f"item_{slug}"
        suffix = hashlib.sha256(value.encode("utf-8")).hexdigest()[:8]
        return f"{slug}_{suffix}"

    @staticmethod
    def _py_literal(value: Any) -> str:
        return repr(value)

    @staticmethod
    def _safe_error(error: Exception) -> str:
        message = str(error).strip()
        return message[:1000] if message else error.__class__.__name__
