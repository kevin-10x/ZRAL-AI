"""Deterministic Z3 invariant-preservation checks for operation contracts.

This module intentionally supports a small, auditable expression language.
It does not execute Python expressions or consult an AI service.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable

import z3


class VariableType(str, Enum):
    INT = "int"
    REAL = "real"
    BOOL = "bool"


@dataclass(frozen=True)
class StateVariable:
    name: str
    type: VariableType


@dataclass(frozen=True)
class OperationContract:
    name: str
    parameters: dict[str, VariableType] = field(default_factory=dict)
    preconditions: tuple[str, ...] = ()
    postconditions: tuple[str, ...] = ()


@dataclass(frozen=True)
class ContractSpec:
    state: tuple[StateVariable, ...]
    operations: tuple[OperationContract, ...]
    invariants: tuple[str, ...]


@dataclass(frozen=True)
class InvariantViolation:
    invariant: str
    operation: str
    counterexample: dict[str, object]
    post_state: dict[str, object]
    readable_message: str


@dataclass(frozen=True)
class ContractCheckResult:
    operation: str
    preserved: bool
    violations: tuple[InvariantViolation, ...] = ()


class ExpressionTranslationError(ValueError):
    pass


class SolverUnknownError(RuntimeError):
    pass


class Z3ContractChecker:
    """Translate approved contract text into Z3 constraints and check invariant preservation."""

    def __init__(self, spec: ContractSpec) -> None:
        self.spec = spec
        self._validate_names()

    def check_preservation(self, operation: OperationContract) -> ContractCheckResult:
        if operation not in self.spec.operations:
            raise ValueError(f"Operation '{operation.name}' is not part of this contract specification")

        before = self._state_constants(suffix="")
        after = self._state_constants(suffix="_prime")
        parameters = self._parameter_constants(operation.parameters)

        constraints: list[z3.ExprRef] = []
        constraints.extend(self._translate_all(before, after, parameters, self.spec.invariants))
        constraints.extend(
            self._translate_all(before, after, parameters, operation.preconditions)
        )
        constraints.extend(
            self._translate_all(before, after, parameters, operation.postconditions)
        )
        constraints.extend(self._frame_constraints(before, after, operation.postconditions))

        violations: list[InvariantViolation] = []
        for invariant in self.spec.invariants:
            after_invariant = self._translate(
                invariant,
                before=before,
                after=after,
                parameters=parameters,
                use_after=True,
            )
            violations_solver = z3.Solver()
            violations_solver.add(*constraints)
            violations_solver.add(z3.Not(after_invariant))

            result = violations_solver.check()
            if result == z3.sat:
                model = violations_solver.model()
                before_values = self._model_values(model, before)
                after_values = self._model_values(model, after)
                before_values.update(self._parameter_model_values(model, parameters))
                readable = self._readable_counterexample(
                    operation.name,
                    invariant,
                    before_values,
                    after_values,
                )
                violations.append(
                    InvariantViolation(
                        invariant=invariant,
                        operation=operation.name,
                        counterexample=before_values,
                        post_state=after_values,
                        readable_message=readable,
                    )
                )
            elif result == z3.unknown:
                raise SolverUnknownError(
                    f"Z3 could not determine whether invariant '{invariant}' is preserved "
                    f"by operation '{operation.name}'"
                )

        return ContractCheckResult(
            operation=operation.name,
            preserved=not violations,
            violations=tuple(violations),
        )

    def check_all_operations(self) -> tuple[ContractCheckResult, ...]:
        return tuple(
            self.check_preservation(operation)
            for operation in self.spec.operations
        )

    def _validate_names(self) -> None:
        reserved = {"true", "false", "and", "or", "not", "if", "else"}
        state_names = [variable.name for variable in self.spec.state]
        if len(set(state_names)) != len(state_names):
            raise ValueError("State variable names must be unique")
        for variable in self.spec.state:
            self._validate_identifier(variable.name, reserved)

        for operation in self.spec.operations:
            self._validate_identifier(operation.name, reserved)
            for parameter in operation.parameters:
                self._validate_identifier(parameter, reserved)

    @staticmethod
    def _validate_identifier(name: str, reserved: set[str]) -> None:
        if not name.isidentifier():
            raise ValueError(f"Identifier '{name}' is not valid")
        if name in reserved:
            raise ValueError(f"Identifier '{name}' is reserved")

    def _state_constants(
        self,
        suffix: str,
    ) -> dict[str, z3.ExprRef]:
        constants: dict[str, z3.ExprRef] = {}
        for variable in self.spec.state:
            name = f"{variable.name}{suffix}"
            constants[variable.name if not suffix else f"{variable.name}_prime"] = (
                z3.Int(name)
                if variable.type == VariableType.INT
                else z3.Real(name)
                if variable.type == VariableType.REAL
                else z3.Bool(name)
            )
        return constants

    @staticmethod
    def _parameter_constants(
        parameters: dict[str, VariableType],
    ) -> dict[str, z3.ExprRef]:
        constants: dict[str, z3.ExprRef] = {}
        for name, variable_type in parameters.items():
            constants[name] = (
                z3.Int(name)
                if variable_type == VariableType.INT
                else z3.Real(name)
                if variable_type == VariableType.REAL
                else z3.Bool(name)
            )
        return constants

    def _translate_all(
        self,
        before: dict[str, z3.ExprRef],
        after: dict[str, z3.ExprRef],
        parameters: dict[str, z3.ExprRef],
        expressions: Iterable[str],
    ) -> list[z3.ExprRef]:
        return [
            self._translate(
                expression,
                before=before,
                after=after,
                parameters=parameters,
                use_after=False,
            )
            for expression in expressions
        ]

    def _frame_constraints(
        self,
        before: dict[str, z3.ExprRef],
        after: dict[str, z3.ExprRef],
        postconditions: tuple[str, ...],
    ) -> list[z3.ExprRef]:
        modified: set[str] = set()
        for expression in postconditions:
            normalized = expression.replace("'", "_prime")
            try:
                tree = ast.parse(normalized, mode="eval")
            except SyntaxError as error:
                raise ExpressionTranslationError(
                    f"Could not parse contract postcondition '{expression}': {error.msg}"
                ) from error
            for node in ast.walk(tree):
                if isinstance(node, ast.Name) and node.id.endswith("_prime"):
                    state_name = node.id[:-6]
                    if state_name in before:
                        modified.add(state_name)

        return [
            before[state_name] == after[f"{state_name}_prime"]
            for state_name in before
            if state_name not in modified
        ]

    def _translate(
        self,
        expression: str,
        *,
        before: dict[str, z3.ExprRef],
        after: dict[str, z3.ExprRef],
        parameters: dict[str, z3.ExprRef],
        use_after: bool,
    ) -> z3.ExprRef:
        normalized = expression.strip()
        normalized = normalized.replace("&&", " and ").replace("||", " or ")
        normalized = normalized.replace("!=", " != ")
        normalized = normalized.replace("'", "_prime")

        try:
            tree = ast.parse(normalized, mode="eval")
        except SyntaxError as error:
            raise ExpressionTranslationError(
                f"Could not parse contract expression '{expression}': {error.msg}"
            ) from error

        def visit(node: ast.AST) -> z3.ExprRef:
            if isinstance(node, ast.Expression):
                return visit(node.body)
            if isinstance(node, ast.Constant):
                if isinstance(node.value, bool):
                    return z3.BoolVal(node.value)
                if isinstance(node.value, int):
                    return z3.IntVal(node.value)
                if isinstance(node.value, float):
                    return z3.RealVal(str(node.value))
                raise ExpressionTranslationError(
                    f"Unsupported constant {node.value!r} in '{expression}'"
                )
            if isinstance(node, ast.Name):
                if node.id in ("True", "true"):
                    return z3.BoolVal(True)
                if node.id in ("False", "false"):
                    return z3.BoolVal(False)
                if node.id in parameters:
                    return parameters[node.id]
                if node.id.endswith("_prime") and node.id[:-6] in before:
                    return after[node.id]
                if node.id in before:
                    return after[f"{node.id}_prime"] if use_after else before[node.id]
                raise ExpressionTranslationError(
                    f"Unknown identifier '{node.id}' in '{expression}'"
                )
            if isinstance(node, ast.BoolOp):
                values = [visit(value) for value in node.values]
                if isinstance(node.op, ast.And):
                    return z3.And(*values)
                if isinstance(node.op, ast.Or):
                    return z3.Or(*values)
            if isinstance(node, ast.UnaryOp):
                if isinstance(node.op, ast.Not):
                    return z3.Not(visit(node.operand))
                if isinstance(node.op, ast.USub):
                    return -visit(node.operand)
                if isinstance(node.op, ast.UAdd):
                    return visit(node.operand)
            if isinstance(node, ast.Compare):
                if len(node.ops) != 1 or len(node.comparators) != 1:
                    raise ExpressionTranslationError(
                        f"Only single comparisons are supported in '{expression}'"
                    )
                left = visit(node.left)
                right = visit(node.comparators[0])
                if left.sort() != right.sort():
                    raise ExpressionTranslationError(
                        f"Incompatible expression types in '{expression}': "
                        f"{left.sort()} and {right.sort()}"
                    )
                if isinstance(node.ops[0], ast.Eq):
                    return left == right
                if isinstance(node.ops[0], ast.NotEq):
                    return left != right
                if isinstance(node.ops[0], ast.Gt):
                    return left > right
                if isinstance(node.ops[0], ast.GtE):
                    return left >= right
                if isinstance(node.ops[0], ast.Lt):
                    return left < right
                if isinstance(node.ops[0], ast.LtE):
                    return left <= right
            if isinstance(node, ast.BinOp):
                left = visit(node.left)
                right = visit(node.right)
                if isinstance(node.op, ast.Add):
                    return left + right
                if isinstance(node.op, ast.Sub):
                    return left - right
                if isinstance(node.op, ast.Mult):
                    return left * right
                if isinstance(node.op, ast.Div):
                    return left / right
            if isinstance(node, ast.IfExp):
                return z3.If(
                    visit(node.test),
                    visit(node.body),
                    visit(node.orelse),
                )
            raise ExpressionTranslationError(
                f"Unsupported expression syntax in '{expression}'"
            )

        return visit(tree)

    @staticmethod
    def _model_values(
        model: z3.ModelRef,
        constants: dict[str, z3.ExprRef],
    ) -> dict[str, object]:
        values: dict[str, object] = {}
        for key, expression in constants.items():
            value = model.eval(expression, model_completion=True)
            state_name = key[:-6] if key.endswith("_prime") else key
            values[state_name] = Z3ContractChecker._read_value(value)
        return values

    @staticmethod
    def _parameter_model_values(
        model: z3.ModelRef,
        constants: dict[str, z3.ExprRef],
    ) -> dict[str, object]:
        return {
            name: Z3ContractChecker._read_value(
                model.eval(expression, model_completion=True)
            )
            for name, expression in constants.items()
        }

    @staticmethod
    def _read_value(value: z3.ExprRef) -> object:
        if z3.is_int_value(value):
            return value.as_long()
        if z3.is_rat_value(value):
            return value.as_decimal(10).rstrip(".")
        if z3.is_true(value):
            return True
        if z3.is_false(value):
            return False
        return str(value)

    @staticmethod
    def _readable_counterexample(
        operation: str,
        invariant: str,
        before: dict[str, object],
        after: dict[str, object],
    ) -> str:
        before_text = ", ".join(
            f"{name}={value}" for name, value in sorted(before.items())
        )
        after_text = ", ".join(
            f"{name}={value}" for name, value in sorted(after.items())
        )
        return (
            f"Operation '{operation}' violated invariant '{invariant}'. "
            f"Before: {{{before_text}}}. After: {{{after_text}}}."
        )
