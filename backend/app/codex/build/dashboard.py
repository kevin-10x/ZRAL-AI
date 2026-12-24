from dataclasses import asdict
from typing import Any

from app.codex.build.models import BuildReport


def serialize_build_report(report: BuildReport) -> dict[str, Any]:
    """Return dashboard-safe JSON data without internal authorization seals."""
    quality_report = report.quality_report
    authorization = report.authorization
    return {
        "id": report.id,
        "project_path": report.project_path,
        "verified_snapshot_hash": report.verified_snapshot_hash,
        "status": report.status,
        "quality_report": (
            {
                "project_path": report.project_path,
                "status": quality_report.status,
                "started_at": quality_report.started_at,
                "completed_at": quality_report.completed_at,
                "findings": [
                    {
                        "gate": finding.gate,
                        "status": finding.status,
                        "summary": finding.summary,
                        "diagnostics": list(finding.diagnostics),
                        "command": list(finding.command),
                        "exit_code": finding.exit_code,
                        "duration_ms": finding.duration_ms,
                    }
                    for finding in quality_report.findings
                ],
            }
            if quality_report is not None
            else None
        ),
        "authorization": (
            {
                "allowed": authorization.allowed,
                "project_path": report.project_path,
                "waived_gates": list(authorization.waived_gates),
                "reviewer_id": authorization.reviewer_id,
                "override_reason": authorization.override_reason,
            }
            if authorization is not None
            else None
        ),
        "build": asdict(report.build) if report.build is not None else None,
        "boot": asdict(report.boot) if report.boot is not None else None,
        "invariant_traces": [asdict(trace) for trace in report.invariant_traces],
        "warnings": list(report.warnings),
        "failure_reason": report.failure_reason,
        "started_at": report.started_at,
        "completed_at": report.completed_at,
        "human_approval_required": report.human_approval_required,
    }
