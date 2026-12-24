from collections.abc import Iterable
import re
from uuid import UUID

from pydantic import ValidationError

from app.models.entities import Architecture, DesignSystem, Requirement, ScreenDesign
from app.schemas.uiux import (
    ScreenDesignSpecification,
    UIUXValidationFinding,
    UIUXValidationResult,
)


SUPPORTED_COMPONENTS = {
    "navigation_bar",
    "sidebar",
    "header",
    "card",
    "table",
    "form",
    "input",
    "button",
    "dialog",
    "modal",
    "tabs",
    "chart",
    "pagination",
    "search",
    "filters",
    "alert",
    "notification",
    "breadcrumbs",
    "empty_state",
    "loading_indicator",
    "image",
    "text",
}

COMPONENT_PROPERTIES: dict[str, set[str]] = {
    "navigation_bar": {"label", "title", "text", "variant"},
    "sidebar": {"label", "title", "text", "variant"},
    "header": {"label", "title", "text", "variant"},
    "card": {"title", "text", "variant"},
    "table": {"title", "sortable", "filterable", "searchable", "page_size"},
    "form": {"title"},
    "input": {"label", "placeholder", "required", "disabled", "read_only"},
    "button": {"label", "text", "variant", "disabled"},
    "dialog": {"title", "text", "variant"},
    "modal": {"title", "text", "variant"},
    "tabs": {"label"},
    "chart": {"title", "chart_type"},
    "pagination": {"page_size"},
    "search": {"label", "placeholder", "searchable"},
    "filters": {"label"},
    "alert": {"title", "text", "variant"},
    "notification": {"title", "text", "variant"},
    "breadcrumbs": {"label"},
    "empty_state": {"title", "text"},
    "loading_indicator": {"text"},
    "image": {"label", "title", "text", "placeholder"},
    "text": {"label", "title", "text", "variant"},
}

INTERACTIVE_COMPONENTS = {"button", "form", "input", "search", "filters", "pagination"}
REQUIRED_APPLICATION_STATES = {"loading", "success", "error"}
UNSAFE_CONTENT_PATTERN = re.compile(
    r"<\s*/?\s*[a-z][^>]*>|javascript\s*:|data\s*:\s*text/html|"
    r"\bon[a-z]+\s*=|\b(?:eval|Function)\s*\(",
    re.IGNORECASE,
)

CHECKS = [
    "unique_screen_ids",
    "supported_component_vocabulary",
    "supported_component_properties",
    "layout_and_component_references",
    "navigation_references",
    "requirement_traceability",
    "architecture_reference",
    "interaction_coverage",
    "application_states",
    "responsive_behavior",
    "accessibility_considerations",
    "design_system_tokens",
    "screen_journey_connectivity",
]


def validate_uiux_screens(
    screens: Iterable[ScreenDesign],
    approved_requirements: Iterable[Requirement],
    architecture: Architecture | None,
    design_system: DesignSystem | None,
    target_platform: str,
) -> UIUXValidationResult:
    screen_list = list(screens)
    requirements = list(approved_requirements)
    approved_ids = {item.id for item in requirements}
    screen_ids = {screen.id for screen in screen_list}
    screen_keys = [screen.specification.get("screen_key") for screen in screen_list]
    errors: list[str] = []
    warnings: list[str] = []
    findings: list[UIUXValidationFinding] = []
    covered_requirement_ids: set[UUID] = set()

    def add_finding(
        rule_id: str,
        message: str,
        *,
        severity: str = "warning",
        finding_status: str = "warning",
        screen_id: UUID | None = None,
        requirement_ids: list[UUID] | None = None,
    ) -> None:
        findings.append(UIUXValidationFinding(
            rule_id=rule_id,
            severity=severity,
            status=finding_status,
            message=message,
            screen_id=screen_id,
            requirement_ids=requirement_ids or [],
        ))
        if finding_status == "invalid":
            errors.append(message)
        else:
            warnings.append(message)

    if len(screen_ids) != len(screen_list) or len(screen_keys) != len(set(screen_keys)):
        add_finding(
            "duplicate_screen_id",
            "Generated screen identifiers must be unique.",
            severity="error",
            finding_status="invalid",
        )

    available_token_ids = set()
    if design_system is not None:
        available_token_ids = {
            token["id"]
            for token in design_system.specification.get("tokens", [])
            if isinstance(token, dict) and isinstance(token.get("id"), str)
        }
    else:
        add_finding(
            "design_system_missing",
            "No project design system was supplied; generated visual recommendations need confirmation.",
        )

    outgoing: dict[UUID, set[UUID]] = {screen.id: set() for screen in screen_list}
    incoming: dict[UUID, set[UUID]] = {screen.id: set() for screen in screen_list}
    web_screen_present = False
    mobile_screen_present = False

    for screen in screen_list:
        try:
            spec = ScreenDesignSpecification.model_validate(screen.specification)
        except ValidationError as exc:
            add_finding(
                "screen_specification_invalid",
                f"Screen '{screen.name}' has an invalid structured specification: {type(exc).__name__}.",
                severity="error",
                finding_status="invalid",
                screen_id=screen.id,
            )
            continue
        if _contains_unsafe_content({
            "name": screen.name,
            "description": screen.description,
            "specification": spec.model_dump(mode="json"),
        }):
            add_finding(
                "executable_content_prohibited",
                f"Screen '{screen.name}' contains markup or executable content that cannot be stored.",
                severity="error",
                finding_status="invalid",
                screen_id=screen.id,
            )

        web_screen_present |= spec.metadata.platform in {"web", "responsive_web", "desktop", "tablet"}
        mobile_screen_present |= spec.metadata.platform in {"ios", "android", "responsive_web"}

        if not spec.purpose or not spec.user_roles:
            add_finding(
                "user_goal_context_missing",
                f"Screen '{screen.name}' needs a purpose and at least one user-role goal.",
                screen_id=screen.id,
            )

        source_ids = set(spec.source_requirement_ids)
        covered_requirement_ids.update(source_ids & approved_ids)
        invalid_requirement_ids = source_ids - approved_ids
        if invalid_requirement_ids:
            add_finding(
                "invalid_requirement_reference",
                f"Screen '{screen.name}' references requirements that are not approved in this project.",
                severity="error",
                finding_status="invalid",
                screen_id=screen.id,
                requirement_ids=sorted(invalid_requirement_ids, key=str),
            )
        if not source_ids:
            add_finding(
                "missing_requirement_traceability",
                f"Screen '{screen.name}' is not linked to an approved requirement.",
                severity="error",
                finding_status="invalid",
                screen_id=screen.id,
            )

        if architecture is None:
            add_finding(
                "architecture_context_missing",
                f"Screen '{screen.name}' has no architecture context to validate against.",
                screen_id=screen.id,
                finding_status="needs_clarification",
            )
        elif spec.source_architecture_id != architecture.id:
            add_finding(
                "architecture_reference_mismatch",
                f"Screen '{screen.name}' does not reference the selected project architecture.",
                severity="error",
                finding_status="invalid",
                screen_id=screen.id,
            )

        interactive_ids: set[str] = set()
        for component in spec.component_references:
            if component.component_key not in SUPPORTED_COMPONENTS:
                add_finding(
                    "unsupported_component_type",
                    f"Screen '{screen.name}' uses unsupported component '{component.component_key}'.",
                    screen_id=screen.id,
                )
            else:
                properties = component.properties.model_dump(exclude_none=True)
                properties.pop("design_token_ids", None)
                properties.pop("style", None)
                unsupported_properties = set(properties) - COMPONENT_PROPERTIES[component.component_key]
                if unsupported_properties:
                    add_finding(
                        "unsupported_component_properties",
                        f"Component '{component.id}' has properties not supported for '{component.component_key}': "
                        f"{', '.join(sorted(unsupported_properties))}.",
                        screen_id=screen.id,
                    )

            if component.component_key in INTERACTIVE_COMPONENTS:
                interactive_ids.add(component.id)
            for token_id in component.properties.design_token_ids:
                if design_system is None or token_id not in available_token_ids:
                    add_finding(
                        "invalid_design_token_reference",
                        f"Component '{component.id}' references unavailable design token '{token_id}'.",
                        severity="error",
                        finding_status="invalid",
                        screen_id=screen.id,
                    )

        for reference in spec.navigation_references:
            if reference.target_screen_id not in screen_ids:
                add_finding(
                    "invalid_navigation_reference",
                    f"Screen '{screen.name}' links to a screen outside this generated set.",
                    severity="error",
                    finding_status="invalid",
                    screen_id=screen.id,
                )
            else:
                outgoing[screen.id].add(reference.target_screen_id)
                incoming[reference.target_screen_id].add(screen.id)

        interactive_with_actions = {
            interaction.component_reference_id
            for interaction in spec.interactions
            if interaction.component_reference_id is not None
        }
        missing_interactions = interactive_ids - interactive_with_actions
        if missing_interactions:
            add_finding(
                "missing_interaction_description",
                f"Screen '{screen.name}' has interactive components without described interactions: "
                f"{', '.join(sorted(missing_interactions))}.",
                screen_id=screen.id,
            )

        state_types = {state.state for state in spec.application_states}
        missing_states = REQUIRED_APPLICATION_STATES - state_types
        if missing_states:
            add_finding(
                "missing_application_states",
                f"Screen '{screen.name}' does not describe these application states: "
                f"{', '.join(sorted(missing_states))}.",
                screen_id=screen.id,
            )
        if any(component.component_key in {"table", "card"} for component in spec.component_references) and "empty" not in state_types:
            add_finding(
                "missing_empty_state",
                f"Screen '{screen.name}' contains data-oriented components but has no empty state.",
                screen_id=screen.id,
            )
        if any(component.component_key in {"form", "input"} for component in spec.component_references) and not spec.validation_behavior:
            add_finding(
                "missing_validation_behavior",
                f"Screen '{screen.name}' contains form controls but no validation behavior.",
                screen_id=screen.id,
            )

        if not spec.responsive_behaviors:
            add_finding(
                "responsive_behavior_missing",
                f"Screen '{screen.name}' has no responsive behavior defined for target '{target_platform}'.",
                screen_id=screen.id,
            )
        elif target_platform == "both":
            breakpoint_names = {item.breakpoint_name.casefold() for item in spec.responsive_behaviors}
            has_mobile = any("mobile" in name or "phone" in name for name in breakpoint_names)
            has_desktop = any("desktop" in name or "wide" in name for name in breakpoint_names)
            if not (has_mobile and has_desktop):
                add_finding(
                    "cross_platform_breakpoints_missing",
                    f"Screen '{screen.name}' should describe both mobile and desktop behavior for target 'both'.",
                    screen_id=screen.id,
                )

        if not spec.accessibility.semantic_landmarks:
            add_finding(
                "semantic_landmarks_missing",
                f"Screen '{screen.name}' has no semantic landmark recommendations.",
                screen_id=screen.id,
            )
        if not spec.accessibility.keyboard_navigation:
            add_finding(
                "keyboard_navigation_missing",
                f"Screen '{screen.name}' does not specify keyboard navigation support.",
                screen_id=screen.id,
            )
        if not spec.accessibility.screen_reader_notes:
            add_finding(
                "screen_reader_guidance_missing",
                f"Screen '{screen.name}' has no screen-reader guidance.",
                screen_id=screen.id,
            )

    uncovered_requirement_ids = approved_ids - covered_requirement_ids
    if uncovered_requirement_ids:
        add_finding(
            "uncovered_approved_requirements",
            "Some approved requirements are not traced to generated screens.",
            requirement_ids=sorted(uncovered_requirement_ids, key=str),
            finding_status="needs_clarification",
        )

    if target_platform == "web" and not web_screen_present:
        add_finding(
            "target_platform_mismatch",
            "No generated screen targets a web platform.",
            severity="error",
            finding_status="invalid",
        )
    elif target_platform == "mobile" and not mobile_screen_present:
        add_finding(
            "target_platform_mismatch",
            "No generated screen targets a mobile platform.",
            severity="error",
            finding_status="invalid",
        )
    elif target_platform == "both" and not (web_screen_present and mobile_screen_present):
        add_finding(
            "cross_platform_coverage_missing",
            "Generated screens do not cover both web and mobile targets.",
            finding_status="needs_clarification",
        )

    if len(screen_list) > 1:
        connected = {
            screen_id
            for screen_id in screen_ids
            if outgoing[screen_id] or incoming[screen_id]
        }
        if len(connected) != len(screen_list):
            add_finding(
                "disconnected_screen_journey",
                "Some generated screens have no navigation relationship to another generated screen.",
            )

    if errors:
        status = "invalid"
    elif any(finding.status == "needs_clarification" for finding in findings):
        status = "needs_clarification"
    elif warnings:
        status = "warning"
    else:
        status = "valid"
    return UIUXValidationResult(
        status=status,
        errors=errors,
        warnings=warnings,
        checks_performed=CHECKS,
        findings=findings,
        uncovered_requirement_ids=sorted(uncovered_requirement_ids, key=str),
    )


def _contains_unsafe_content(value: object) -> bool:
    if isinstance(value, str):
        return UNSAFE_CONTENT_PATTERN.search(value) is not None
    if isinstance(value, dict):
        return any(_contains_unsafe_content(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_unsafe_content(item) for item in value)
    return False
