from collections.abc import Sequence

from app.qa.foundation.models import (
    ArtefactReference,
    Evidence,
    FailureClassification,
    TestCase,
    TestResult,
    TestResultStatus,
)

_FORMAL_INVARIANT_FAILURE_MARKER = "FORMAL INVARIANT VIOLATION"


def classify_test_result(
    test_case: TestCase,
    status: TestResultStatus,
    *,
    duration_ms: int,
    failure_output: str = "",
    message: str | None = None,
    evidence: Sequence[Evidence] = (),
    environment_error: bool = False,
) -> TestResult:
    if status == "pass":
        classification: FailureClassification | None = None
    elif status == "skipped":
        classification = "skipped"
    elif _FORMAL_INVARIANT_FAILURE_MARKER in failure_output.upper():
        classification = "formal_invariant_violation"
    elif environment_error:
        classification = "environment_error"
    elif status == "fail":
        classification = "assertion_failure"
    else:
        classification = "execution_error"

    artefacts: tuple[ArtefactReference, ...] = test_case.source_artefacts
    return TestResult(
        test_case_id=test_case.test_case_id,
        status=status,
        duration_ms=duration_ms,
        failure_classification=classification,
        message=message,
        evidence=tuple(evidence),
        originating_artefacts=artefacts,
    )
