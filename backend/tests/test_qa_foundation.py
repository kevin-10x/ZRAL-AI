import pytest

from app.qa.foundation import (
    ArtefactReference,
    DefectReport,
    Evidence,
    QualityReportEntry,
    TestCase,
    TestResult,
    classify_test_result,
)


def _evidence() -> Evidence:
    return Evidence(
        evidence_id="run-1-log",
        kind="run-log",
        uri="file:///artifacts/run-1.log",
        producer="pytest",
    )


def _test_case() -> TestCase:
    return TestCase(
        test_case_id="test-withdraw",
        name="withdraw respects balance invariant",
        description="A withdrawal must preserve the non-negative balance.",
        source_artefacts=(
            ArtefactReference(
                artefact_id="formal-v1",
                version="1",
                kind="formal",
                content_hash="a" * 64,
            ),
        ),
    )


def test_quality_report_entries_and_defects_require_evidence() -> None:
    with pytest.raises(ValueError, match="require attached evidence"):
        QualityReportEntry(
            entry_id="quality-1",
            summary="Coverage is sufficient.",
            evidence=(),
        )

    with pytest.raises(ValueError, match="require attached evidence"):
        DefectReport(
            entry_id="defect-1",
            summary="Invariant assertion fired.",
            evidence=(),
            severity="high",
            classification="formal_invariant_violation",
            originating_artefacts=_test_case().source_artefacts,
        )

    report_entry = QualityReportEntry(
        entry_id="quality-1",
        summary="Coverage report is available.",
        evidence=(
            Evidence(
                evidence_id="coverage-1",
                kind="coverage-report",
                uri="file:///artifacts/coverage.xml",
                producer="coverage.py",
            ),
        ),
    )
    assert report_entry.evidence[0].kind == "coverage-report"


def test_formal_invariant_failure_is_distinguished_and_traced_to_artefact() -> None:
    result = classify_test_result(
        _test_case(),
        "fail",
        duration_ms=12,
        failure_output="AssertionError: FORMAL INVARIANT VIOLATION [1: balance >= 0]",
        evidence=(_evidence(),),
    )

    assert result.status == "fail"
    assert result.failure_classification == "formal_invariant_violation"
    assert result.originating_artefacts == _test_case().source_artefacts
    assert result.originating_artefacts[0].version == "1"
    assert result.evidence == (_evidence(),)


def test_ordinary_failure_and_execution_error_have_distinct_classifications() -> None:
    ordinary_failure = classify_test_result(
        _test_case(),
        "fail",
        duration_ms=3,
        failure_output="AssertionError: expected 200, got 500",
    )
    execution_error = classify_test_result(
        _test_case(),
        "error",
        duration_ms=1,
        failure_output="ImportError: missing test dependency",
    )

    assert ordinary_failure.failure_classification == "assertion_failure"
    assert execution_error.failure_classification == "execution_error"


def test_pass_and_skip_results_keep_their_expected_classification() -> None:
    passed = classify_test_result(_test_case(), "pass", duration_ms=2)
    skipped = classify_test_result(_test_case(), "skipped", duration_ms=0)

    assert passed.failure_classification is None
    assert skipped.failure_classification == "skipped"


def test_formal_invariant_failure_without_provenance_is_rejected() -> None:
    test_case = TestCase(
        test_case_id="unlinked-test",
        name="unlinked invariant test",
        description="A test without source artefact metadata.",
    )

    with pytest.raises(ValueError, match="originating artefact references"):
        classify_test_result(
            test_case,
            "fail",
            duration_ms=1,
            failure_output="FORMAL INVARIANT VIOLATION: balance >= 0",
        )


def test_formal_invariant_defects_require_originating_artefacts() -> None:
    with pytest.raises(ValueError, match="originating artefact references"):
        DefectReport(
            entry_id="defect-1",
            summary="Invariant assertion fired.",
            evidence=(_evidence(),),
            severity="high",
            classification="formal_invariant_violation",
        )
