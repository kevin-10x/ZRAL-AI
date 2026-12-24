import re
from dataclasses import dataclass

from app.models.entities import RequirementStatus, RequirementValidationStatus, RequirementType
from app.schemas.requirements import GeneratedRequirements, RequirementCandidate


@dataclass(frozen=True)
class ValidationResult:
    status: RequirementValidationStatus
    messages: list[dict[str, str]]

    @property
    def lifecycle_status(self) -> RequirementStatus:
        return {
            RequirementValidationStatus.VALID: RequirementStatus.VALIDATED,
            RequirementValidationStatus.WARNING: RequirementStatus.HUMAN_REVIEW,
            RequirementValidationStatus.INVALID: RequirementStatus.NEEDS_REVISION,
            RequirementValidationStatus.NEEDS_CLARIFICATION: RequirementStatus.NEEDS_CLARIFICATION,
        }[self.status]


_VAGUE_TERMS = re.compile(r"\b(as needed|appropriate|easy|fast|quickly|robust|scalable|user[- ]friendly|etc\.?|and so on)\b", re.IGNORECASE)
_UNKNOWN_TERMS = re.compile(r"\b(unknown|tbd|to be determined|unspecified|somehow|later)\b", re.IGNORECASE)
_MEASUREMENT_TERMS = re.compile(r"\b(\d+|percent|%|seconds?|milliseconds?|minutes?|hours?|availability|uptime|concurrent|throughput|latency|measure|target|within|monitor)\b", re.IGNORECASE)


def validate_generated_requirements(generated: GeneratedRequirements) -> list[ValidationResult]:
    candidates = [*generated.functional_requirements, *generated.non_functional_requirements]
    results: list[ValidationResult] = []
    seen_codes: set[str] = set()
    seen_content: set[tuple[str, str]] = set()
    for candidate in candidates:
        result = _validate_candidate(candidate, seen_codes, seen_content, generated.clarification_questions)
        results.append(result)
        seen_codes.add(candidate.requirement_code.casefold())
        seen_content.add(_content_key(candidate))
    return results


def _validate_candidate(
    candidate: RequirementCandidate,
    seen_codes: set[str],
    seen_content: set[tuple[str, str]],
    clarification_questions: list[str],
) -> ValidationResult:
    messages: list[dict[str, str]] = []
    code = candidate.requirement_code.casefold()
    content_key = _content_key(candidate)
    if not code:
        messages.append(_message("missing_code", "Requirement code is missing.", "Assign a unique FR- or NFR-prefixed code."))
    if code in seen_codes:
        messages.append(_message("duplicate_code", "Requirement code is duplicated.", "Assign a unique requirement code."))
    if content_key in seen_content:
        messages.append(_message("duplicate_requirement", "This requirement duplicates an earlier requirement.", "Merge the requirements or make their scope distinct."))
    if not candidate.title.strip():
        messages.append(_message("missing_title", "Requirement title is missing.", "Add a concise, specific title."))
    if not candidate.description.strip():
        messages.append(_message("empty_description", "Requirement description is empty.", "Describe the expected system behavior or constraint."))
    if not candidate.acceptance_criteria:
        messages.append(_message("missing_acceptance_criteria", "Acceptance criteria are missing.", "Add observable conditions that demonstrate completion."))
    if _VAGUE_TERMS.search(candidate.description):
        messages.append(_message("vague_language", "The description contains vague language.", "Replace subjective terms with observable behavior or measurable constraints."))
    if _UNKNOWN_TERMS.search(candidate.description) and not clarification_questions:
        messages.append(_message("missing_clarification", "The requirement contains an unresolved unknown.", "Add a clarification question before approval."))
    if candidate.requirement_type is RequirementType.NON_FUNCTIONAL and not _MEASUREMENT_TERMS.search(candidate.description):
        messages.append(_message("unmeasurable_non_functional", "This non-functional requirement has no measurable target or verification method.", "Ask for a measurable target or explicitly mark the target as requiring clarification."))

    codes = {message["code"] for message in messages}
    if {"missing_code", "duplicate_code", "duplicate_requirement", "missing_title", "empty_description", "missing_acceptance_criteria"} & codes:
        status = RequirementValidationStatus.INVALID
    elif "missing_clarification" in codes or "unmeasurable_non_functional" in codes:
        status = RequirementValidationStatus.NEEDS_CLARIFICATION
    elif messages:
        status = RequirementValidationStatus.WARNING
    else:
        status = RequirementValidationStatus.VALID
    return ValidationResult(status=status, messages=messages)


def _content_key(candidate: RequirementCandidate) -> tuple[str, str]:
    return candidate.title.strip().casefold(), candidate.description.strip().casefold()


def _message(code: str, message: str, suggestion: str) -> dict[str, str]:
    return {"code": code, "message": message, "suggestion": suggestion}
