import pytest

z3 = pytest.importorskip("z3")

from app.phase5.contracts import (  # noqa: E402
    ContractSpec,
    OperationContract,
    StateVariable,
    VariableType,
    Z3ContractChecker,
)


def test_account_withdraw_preserves_non_negative_balance() -> None:
    spec = ContractSpec(
        state=(StateVariable("balance", VariableType.INT),),
        operations=(
            OperationContract(
                name="withdraw",
                parameters={"amount": VariableType.INT},
                preconditions=(
                    "amount > 0",
                    "balance - amount >= 0",
                ),
                postconditions=("balance_prime == balance - amount",),
            ),
        ),
        invariants=("balance >= 0",),
    )

    result = Z3ContractChecker(spec).check_preservation(spec.operations[0])

    assert result.preserved is True
    assert result.violations == ()


def test_account_withdraw_produces_readable_violation_counterexample() -> None:
    spec = ContractSpec(
        state=(StateVariable("balance", VariableType.INT),),
        operations=(
            OperationContract(
                name="withdraw",
                parameters={"amount": VariableType.INT},
                preconditions=("amount > 0",),
                postconditions=("balance_prime == balance - amount",),
            ),
        ),
        invariants=("balance >= 0",),
    )

    result = Z3ContractChecker(spec).check_preservation(spec.operations[0])

    assert result.preserved is False
    assert len(result.violations) == 1
    violation = result.violations[0]
    assert violation.invariant == "balance >= 0"
    assert violation.operation == "withdraw"
    assert "balance" in violation.counterexample
    assert "balance" in violation.post_state
    assert "violated invariant" in violation.readable_message
    assert "Before:" in violation.readable_message
    assert "After:" in violation.readable_message


def test_unmentioned_state_is_preserved_by_the_contract_frame() -> None:
    spec = ContractSpec(
        state=(
            StateVariable("balance", VariableType.INT),
            StateVariable("open", VariableType.BOOL),
        ),
        operations=(
            OperationContract(
                name="markClosed",
                parameters={},
                preconditions=("open == True",),
                postconditions=("open_prime == False",),
            ),
        ),
        invariants=("balance >= 0",),
    )

    result = Z3ContractChecker(spec).check_all_operations()

    assert result[0].preserved is True
