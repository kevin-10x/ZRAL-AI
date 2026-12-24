from __future__ import annotations

import ast
import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from app.codex.foundation import (
    ArtefactKind,
    ArtefactStatus,
    CodegenInput,
    InspectedArtefact,
)
from app.codex.foundation.inspector import ArtefactInspector
from app.phase5.state_machines import State, StateMachine, Transition
from app.schemas.uiux import ScreenDesignSpecification
from app.schemas.verification import FormalVerificationResponse, FormalVerificationSpec


@dataclass(frozen=True)
class CodegenFile:
    path: str
    content: str
    source_artefacts: tuple[str, ...]


@dataclass(frozen=True)
class CodegenWarning:
    code: str
    message: str
    artefact_id: str | None = None


@dataclass(frozen=True)
class CodegenReport:
    files: tuple[CodegenFile, ...]
    warnings: tuple[CodegenWarning, ...]
    generation_status: str
    verification_status: str
    human_approval_required: bool


class CodegenGenerationError(ValueError):
    pass


class CodegenEngine:
    """Generate deterministic TypeScript scaffolds from inspected artefacts."""

    def generate(self, codegen_input: CodegenInput) -> CodegenReport:
        if not isinstance(codegen_input, CodegenInput) or not codegen_input.is_inspected_input():
            raise ValueError("Codegen requires CodegenInput created by ArtefactInspector")

        warnings: list[CodegenWarning] = []
        files: list[CodegenFile] = []
        parsed: list[tuple[InspectedArtefact, Any]] = []

        for inspected in codegen_input.artefacts:
            artefact = inspected.artefact
            actual_hash = hashlib.sha256(inspected.raw_content).hexdigest()
            if actual_hash != artefact.contentHash:
                warnings.append(
                    CodegenWarning(
                        code="artefact_hash_mismatch",
                        artefact_id=artefact.id,
                        message="The inspected artefact content no longer matches its content hash; it was skipped.",
                    )
                )
                continue
            try:
                raw_data = json.loads(inspected.raw_content)
                content, _ = ArtefactInspector._unwrap_envelope(raw_data)
                validated = ArtefactInspector._validate_content(artefact.kind, content)
            except (json.JSONDecodeError, ValidationError, ValueError) as error:
                warnings.append(
                    CodegenWarning(
                        code="artefact_revalidation_failed",
                        artefact_id=artefact.id,
                        message=f"Artefact could not be revalidated and was skipped: {self._safe_error(error)}",
                    )
                )
                continue
            parsed.append((inspected, validated))
            if artefact.status is not ArtefactStatus.APPROVED:
                warnings.append(
                    CodegenWarning(
                        code="artefact_not_approved",
                        artefact_id=artefact.id,
                        message=(
                            f"{artefact.kind.value} artefact '{artefact.id}' is "
                            f"{artefact.status.value}; generated output remains unapproved."
                        ),
                    )
                )

        for issue in codegen_input.missing:
            warnings.append(
                CodegenWarning(
                    code="artefact_missing",
                    artefact_id=issue.id,
                    message=f"{issue.kind.value if issue.kind else 'Artefact'}: {issue.message}",
                )
            )
        for issue in codegen_input.invalid:
            warnings.append(
                CodegenWarning(
                    code="artefact_invalid",
                    artefact_id=issue.id,
                    message=f"{issue.kind.value if issue.kind else 'Artefact'}: {issue.message}",
                )
            )

        formal_items = [
            (item, content)
            for item, content in parsed
            if item.artefact.kind is ArtefactKind.FORMAL
            and isinstance(content, FormalVerificationSpec)
        ]
        verification_items = [
            (item, content)
            for item, content in parsed
            if item.artefact.kind is ArtefactKind.VERIFICATION
            and isinstance(content, FormalVerificationResponse)
        ]
        approved_verifications = [
            (item, content)
            for item, content in verification_items
            if item.artefact.status is ArtefactStatus.APPROVED
        ]
        formal_by_id = {
            item.artefact.id: item.artefact.contentHash
            for item, _ in formal_items
        }
        linked_verifications: dict[
            str,
            list[tuple[InspectedArtefact, FormalVerificationResponse]],
        ] = {}
        for item, result in approved_verifications:
            source_id = item.source_artefact_id
            source_hash = item.source_content_hash
            if source_id is None or source_hash is None or formal_by_id.get(source_id) != source_hash:
                warnings.append(
                    CodegenWarning(
                        code="approved_verification_unlinked",
                        artefact_id=item.artefact.id,
                        message=(
                            "The approved verification report does not identify a matching "
                            "formal artefact ID and content hash; it is not treated as evidence "
                            "for generated code."
                        ),
                    )
                )
                continue
            linked_verifications.setdefault(source_id, []).append((item, result))

        if not linked_verifications:
            warnings.append(
                CodegenWarning(
                    code="formal_verification_not_approved",
                    artefact_id=None,
                    message=(
                        "No approved Phase 5 verification report was found. "
                        "Formal assertions and state-machine scaffolds are generated "
                        "when valid formal input exists, but are not verified."
                    ),
                )
            )
        for item, result in approved_verifications:
            if item.artefact.id not in {
                linked_item.artefact.id
                for linked_items in linked_verifications.values()
                for linked_item, _ in linked_items
            }:
                continue
            if result.status != "passed" or any(
                finding.status != "passed" for finding in result.findings
            ):
                warnings.append(
                    CodegenWarning(
                        code="approved_verification_has_failures",
                        artefact_id=item.artefact.id,
                        message=(
                            "An approved verification artefact contains failed or "
                            "inconclusive findings; generated output is not marked verified."
                        ),
                    )
                )

        for item, formal_spec in formal_items:
            formal_sources = self._format_sources([(item, formal_spec)])
            formal_verifications = linked_verifications.get(item.artefact.id, [])
            verification_sources = self._format_sources(formal_verifications)
            if not formal_verifications:
                warnings.append(
                    CodegenWarning(
                        code="formal_spec_not_verified",
                        artefact_id=item.artefact.id,
                        message=(
                            "No approved verification report is linked to this exact formal "
                            "artefact version. Assertions and state-machine code are generated "
                            "as unverified scaffolds."
                        ),
                    )
                )
            sources = (*formal_sources, *verification_sources)
            if formal_spec.invariants:
                try:
                    files.append(
                        CodegenFile(
                            path=f"src/generated/formal-invariants-{self._slug(item.artefact.id)}.ts",
                            content=self._generate_invariants(formal_spec, sources),
                            source_artefacts=sources,
                        )
                    )
                except CodegenGenerationError as error:
                    warnings.append(
                        CodegenWarning(
                            code="formal_invariant_codegen_skipped",
                            artefact_id=item.artefact.id,
                            message=str(error),
                        )
                    )
            if formal_spec.states:
                try:
                    files.append(
                        CodegenFile(
                            path=f"src/generated/state-machine-{self._slug(item.artefact.id)}.ts",
                            content=self._generate_state_machine(formal_spec, sources),
                            source_artefacts=sources,
                        )
                    )
                except CodegenGenerationError as error:
                    warnings.append(
                        CodegenWarning(
                            code="state_machine_codegen_skipped",
                            artefact_id=item.artefact.id,
                            message=str(error),
                        )
                    )

        uux_items = [
            (item, content)
            for item, content in parsed
            if item.artefact.kind is ArtefactKind.UUX
        ]
        if uux_items:
            sources = self._format_sources(uux_items)
            try:
                files.append(
                    CodegenFile(
                        path="src/generated/uiux-components.tsx",
                        content=self._generate_uiux(uux_items, sources),
                        source_artefacts=sources,
                    )
                )
            except CodegenGenerationError as error:
                warnings.append(
                    CodegenWarning(
                        code="uux_codegen_skipped",
                        artefact_id=None,
                        message=str(error),
                    )
                )

        supported_kinds = {ArtefactKind.FORMAL, ArtefactKind.UUX, ArtefactKind.VERIFICATION}
        for item, _ in parsed:
            if item.artefact.kind not in supported_kinds:
                warnings.append(
                    CodegenWarning(
                        code="artefact_kind_not_yet_generated",
                        artefact_id=item.artefact.id,
                        message=(
                            f"No code generator is implemented for "
                            f"'{item.artefact.kind.value}' artefacts yet."
                        ),
                    )
                )

        return CodegenReport(
            files=tuple(files),
            warnings=tuple(warnings),
            generation_status="generated_unverified",
            verification_status="not_run",
            human_approval_required=True,
        )

    @classmethod
    def _generate_invariants(
        cls,
        spec: FormalVerificationSpec,
        sources: tuple[str, ...],
    ) -> str:
        if not spec.state_variables:
            raise CodegenGenerationError(
                "Invariant assertions were skipped because the formal spec has no state variables."
            )
        variable_names = {item.name for item in spec.state_variables}
        properties = [
            (item.name, "number" if item.type in ("int", "real") else "boolean")
            for item in spec.state_variables
        ]
        declarations = "\n".join(
            f"  {cls._ts_string(name)}: {type_name};"
            for name, type_name in properties
        )
        checks: list[str] = []
        for index, invariant in enumerate(spec.invariants, start=1):
            expression = cls._translate_invariant(invariant, variable_names)
            checks.extend(
                [
                    f"  if (!({expression})) {{",
                    f"    throw new Error({cls._ts_string(f'Invariant {index} failed: {invariant}')});",
                    "  }",
                ]
            )
        body = "\n".join(checks) or "  return;"
        return (
            f"{cls._header(sources)}\n"
            "export interface FormalState {\n"
            f"{declarations}\n"
            "}\n\n"
            "export function assertInvariants(state: FormalState): void {\n"
            f"{body}\n"
            "}\n"
        )

    @classmethod
    def _translate_invariant(cls, expression: str, variables: set[str]) -> str:
        normalized = expression.replace("&&", " and ").replace("||", " or ")
        try:
            tree = ast.parse(normalized, mode="eval")
        except SyntaxError as error:
            raise CodegenGenerationError(
                f"Invariant '{expression}' cannot be emitted: {error.msg}."
            ) from error

        def visit(node: ast.AST) -> str:
            if isinstance(node, ast.Expression):
                return visit(node.body)
            if isinstance(node, ast.Name):
                if node.id in ("True", "true"):
                    return "true"
                if node.id in ("False", "false"):
                    return "false"
                if node.id not in variables:
                    raise CodegenGenerationError(
                        f"Invariant '{expression}' references unknown state variable '{node.id}'."
                    )
                return f"state[{cls._ts_string(node.id)}]"
            if isinstance(node, ast.Constant):
                if isinstance(node.value, (bool, int, float)):
                    return cls._ts_string(node.value) if isinstance(node.value, bool) else str(node.value)
                raise CodegenGenerationError(
                    f"Invariant '{expression}' uses an unsupported literal."
                )
            if isinstance(node, ast.BoolOp):
                operator = " && " if isinstance(node.op, ast.And) else " || " if isinstance(node.op, ast.Or) else None
                if operator is None:
                    raise CodegenGenerationError(
                        f"Invariant '{expression}' uses an unsupported boolean operator."
                    )
                return "(" + operator.join(visit(value) for value in node.values) + ")"
            if isinstance(node, ast.UnaryOp):
                if isinstance(node.op, ast.Not):
                    return f"(!{visit(node.operand)})"
                if isinstance(node.op, ast.USub):
                    return f"(-{visit(node.operand)})"
                if isinstance(node.op, ast.UAdd):
                    return f"(+{visit(node.operand)})"
            if isinstance(node, ast.BinOp):
                operators = {
                    ast.Add: "+",
                    ast.Sub: "-",
                    ast.Mult: "*",
                    ast.Div: "/",
                    ast.Mod: "%",
                }
                operator = next(
                    (symbol for node_type, symbol in operators.items() if isinstance(node.op, node_type)),
                    None,
                )
                if operator:
                    return f"({visit(node.left)} {operator} {visit(node.right)})"
            if isinstance(node, ast.Compare):
                operators = {
                    ast.Eq: "===",
                    ast.NotEq: "!==",
                    ast.Gt: ">",
                    ast.GtE: ">=",
                    ast.Lt: "<",
                    ast.LtE: "<=",
                }
                if len(node.ops) != 1 or len(node.comparators) != 1:
                    raise CodegenGenerationError(
                        f"Invariant '{expression}' uses an unsupported chained comparison."
                    )
                operator = next(
                    (symbol for node_type, symbol in operators.items() if isinstance(node.ops[0], node_type)),
                    None,
                )
                if operator:
                    return f"({visit(node.left)} {operator} {visit(node.comparators[0])})"
            raise CodegenGenerationError(
                f"Invariant '{expression}' contains unsupported syntax."
            )

        return visit(tree)

    @classmethod
    def _generate_state_machine(
        cls,
        spec: FormalVerificationSpec,
        sources: tuple[str, ...],
    ) -> str:
        state_machine = StateMachine(
            states=tuple(
                State(
                    state.id,
                    parent_id=state.parent_id,
                    initial=state.initial,
                )
                for state in spec.states
            ),
            transitions=tuple(
                Transition(transition.id, transition.source, transition.target)
                for transition in spec.transitions
            ),
            initial=spec.initial,
        )
        enum_names = cls._unique_names([state.id for state in spec.states])
        children = {
            state.id: any(item.parent_id == state.id for item in spec.states)
            for state in spec.states
        }
        transition_map: dict[str, set[str]] = {
            state.id: set() for state in spec.states
        }
        for state in spec.states:
            if children[state.id]:
                continue
            active_ancestors = set(state_machine.ancestors(state.id))
            for transition in spec.transitions:
                if transition.source in active_ancestors:
                    transition_map[state.id].add(
                        state_machine.enter(transition.target)
                    )

        enum_entries = "\n".join(
            f"  {enum_names[state.id]} = {cls._ts_string(state.id)},"
            for state in spec.states
        )
        allowed_entries = "\n".join(
            f"  [StateId.{enum_names[state.id]}]: ["
            + ", ".join(
                f"StateId.{enum_names[target]}"
                for target in sorted(transition_map[state.id])
            )
            + "],"
            for state in spec.states
        )
        initial_leaf = state_machine.enter(spec.initial)
        return (
            f"{cls._header(sources)}\n"
            "export enum StateId {\n"
            f"{enum_entries}\n"
            "}\n\n"
            "export const initialState: StateId = "
            f"StateId.{enum_names[initial_leaf]};\n\n"
            "export const allowedTransitions: Readonly<Record<StateId, readonly StateId[]>> = {\n"
            f"{allowed_entries}\n"
            "};\n\n"
            "export function canTransition(from: StateId, to: StateId): boolean {\n"
            "  return allowedTransitions[from].includes(to);\n"
            "}\n\n"
            "export function transition(from: StateId, to: StateId): StateId {\n"
            "  if (!canTransition(from, to)) {\n"
            "    throw new Error(`Invalid state transition: ${from} -> ${to}`);\n"
            "  }\n"
            "  return to;\n"
            "}\n"
        )

    @classmethod
    def _generate_uiux(
        cls,
        items: list[tuple[InspectedArtefact, Any]],
        sources: tuple[str, ...],
    ) -> str:
        lines = [cls._header(sources), "import type { ReactNode } from 'react';", ""]
        used_names: set[str] = set()
        for item, content in items:
            for index, screen in enumerate(content, start=1):
                specification = screen["specification"]
                if not isinstance(specification, ScreenDesignSpecification):
                    raise CodegenGenerationError(
                        f"UI/UX artefact '{item.artefact.id}' was not validated as a screen specification."
                    )
                raw_name = str(screen.get("name") or f"Screen {index}")
                component_name = cls._component_name(raw_name)
                unique_name = component_name
                suffix = 2
                while unique_name in used_names:
                    unique_name = f"{component_name}{suffix}"
                    suffix += 1
                used_names.add(unique_name)
                lines.extend(
                    [
                        f"export function {unique_name}(): ReactNode {{",
                        "  return (",
                        f"    <main aria-label={{{cls._ts_string(raw_name)}}}>",
                        f"      <h1>{cls._jsx_text(raw_name)}</h1>",
                    ]
                )
                for component in specification.component_references:
                    component_key = component.component_key
                    label = component.properties.label or component.properties.title or component.purpose
                    lines.extend(
                        [
                            "      <section",
                            f"        data-zral-component={{{cls._ts_string(component_key)}}}",
                            f"        aria-label={{{cls._ts_string(label)}}}",
                            "      >",
                            f"        <p>{cls._jsx_text(label)}</p>",
                            "      </section>",
                        ]
                    )
                lines.extend(["    </main>", "  );", "}", ""])
        return "\n".join(lines)

    @staticmethod
    def _header(sources: tuple[str, ...]) -> str:
        lines = [
            "// Generated by Zral Codex. Status: generated_unverified; human approval required.",
            "// Source artefact versions:",
        ]
        lines.extend(f"// - {source}" for source in sources)
        lines.append("// Generated output is a scaffold; verification tools have not run.")
        return "\n".join(lines)

    @staticmethod
    def _format_sources(
        items: list[tuple[InspectedArtefact, Any]],
    ) -> tuple[str, ...]:
        return tuple(
            (
                f"{item.artefact.kind.value}:{item.artefact.id}"
                f"@{item.artefact.version or item.artefact.contentHash[:12]}"
                f" (sha256:{item.artefact.contentHash})"
            )
            for item, _ in items
        )

    @staticmethod
    def _unique_names(values: list[str]) -> dict[str, str]:
        names: dict[str, str] = {}
        used: set[str] = set()
        for value in values:
            candidate = re.sub(r"[^A-Za-z0-9_]", "_", value).upper()
            if not candidate or candidate[0].isdigit():
                candidate = f"STATE_{candidate}"
            base = candidate
            suffix = 2
            while candidate in used:
                candidate = f"{base}_{suffix}"
                suffix += 1
            used.add(candidate)
            names[value] = candidate
        return names

    @staticmethod
    def _component_name(value: str) -> str:
        words = re.findall(r"[A-Za-z0-9]+", value)
        name = "".join(word[:1].upper() + word[1:] for word in words) or "Screen"
        if name[0].isdigit():
            name = f"Screen{name}"
        return f"Generated{name}"

    @staticmethod
    def _slug(value: str) -> str:
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", value).strip("-").lower()
        return slug or hashlib.sha256(value.encode()).hexdigest()[:10]

    @staticmethod
    def _ts_string(value: str | int | float | bool) -> str:
        return json.dumps(value, ensure_ascii=True)

    @classmethod
    def _jsx_text(cls, value: str) -> str:
        return "{" + cls._ts_string(value) + "}"

    @staticmethod
    def _safe_error(error: Exception) -> str:
        message = str(error).strip()
        return message[:1000] if message else error.__class__.__name__
