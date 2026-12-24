import pytest
from fastapi import HTTPException

from app.api.v1.routes.verification import verify_specification
from app.schemas.verification import FormalVerificationRequest
from app.services.formal_verification import (
    generate_markdown_report,
    verify_formal_spec,
)


pytest.importorskip("z3")


def test_verification_aggregates_contract_model_and_liveness_findings() -> None:
    request = FormalVerificationRequest.model_validate(
        {
            "spec": {
                "state_variables": [{"name": "balance", "type": "int"}],
                "operations": [
                    {
                        "name": "withdraw",
                        "parameters": {"amount": "int"},
                        "preconditions": ["amount > 0"],
                        "postconditions": ["balance_prime == balance - amount"],
                    }
                ],
                "invariants": ["balance >= 0"],
                "states": [
                    {"id": "start"},
                    {"id": "waiting"},
                    {"id": "complete"},
                ],
                "transitions": [
                    {"id": "wait", "source": "start", "target": "waiting"},
                    {"id": "repeat", "source": "waiting", "target": "waiting"},
                ],
                "initial": "start",
                "eventually_properties": [
                    {"id": "eventually_complete", "eventually_state": "complete"}
                ],
            }
        }
    )

    response = verify_formal_spec(request)
    findings = {finding.property_id: finding for finding in response.findings}

    assert response.status == "failed"
    assert findings["contract:withdraw:invariant-1"].status == "failed"
    assert findings["contract:withdraw:invariant-1"].counterexample is not None
    assert findings["reachability:complete"].status == "failed"
    liveness = findings["eventually_complete"]
    assert liveness.status == "failed"
    assert liveness.counterexample is not None
    assert [item.id for item in liveness.counterexample.transitions] == ["wait", "repeat"]
    assert liveness.counterexample.loop_start_index == 1
    assert response.human_approval_required is True
    assert "# Formal Verification Report" in response.markdown_report


def test_markdown_export_contains_finding_and_counterexample_details() -> None:
    request = FormalVerificationRequest.model_validate(
        {
            "spec": {
                "states": [{"id": "start"}, {"id": "end"}],
                "transitions": [{"id": "stop", "source": "start", "target": "start"}],
                "initial": "start",
                "eventually_properties": [
                    {"id": "eventually_end", "eventually_state": "end"}
                ],
            },
            "max_depth": 5,
            "max_states": 10,
        }
    )

    response = verify_formal_spec(request)
    report = generate_markdown_report(response)

    assert "| eventually_end | eventually | failed |" in report
    assert "Transition path" in report
    assert '"id": "stop"' in report


def test_invalid_hierarchical_spec_is_rejected_before_verification() -> None:
    request = FormalVerificationRequest.model_validate(
        {
            "spec": {
                "states": [
                    {"id": "parent"},
                    {"id": "child", "parent_id": "parent"},
                ],
                "initial": "parent",
            }
        }
    )

    with pytest.raises(ValueError, match="exactly one initial child"):
        verify_formal_spec(request)


def test_verify_endpoint_returns_validation_error_for_incompatible_types() -> None:
    request = FormalVerificationRequest.model_validate(
        {
            "spec": {
                "state_variables": [{"name": "balance", "type": "int"}],
                "operations": [
                    {
                        "name": "bad_update",
                        "postconditions": ["balance_prime == True"],
                    }
                ],
                "invariants": ["balance >= 0"],
                "states": [{"id": "start"}],
                "initial": "start",
            }
        }
    )

    with pytest.raises(HTTPException) as error:
        verify_specification(request, current_user=object())  # type: ignore[arg-type]

    assert error.value.status_code == 422
    assert "Incompatible expression types" in error.value.detail
