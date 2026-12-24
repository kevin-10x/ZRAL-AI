from collections import deque
from collections.abc import Iterable
import re
from uuid import UUID

from app.schemas.flows import (
    FlowValidationFinding,
    FlowValidationResult,
    FlowValidationSummary,
    UserFlowSpecification,
)


UNSAFE_CONTENT_PATTERN = re.compile(
    r"<\s*/?\s*[a-z][^>]*>|javascript\s*:|data\s*:\s*text/html|"
    r"\bon[a-z]+\s*=|\b(?:eval|Function)\s*\(",
    re.IGNORECASE,
)

FLOW_CHECKS = [
    "executable_content_check",
    "start_node_presence",
    "end_node_presence",
    "screen_node_references",
    "requirement_traceability",
    "node_reachability",
    "dead_end_detection",
    "decision_branching",
    "cycle_detection",
]


def _contains_unsafe_content(value: object) -> bool:
    if isinstance(value, str):
        return UNSAFE_CONTENT_PATTERN.search(value) is not None
    if isinstance(value, dict):
        return any(_contains_unsafe_content(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_unsafe_content(item) for item in value)
    return False


def validate_user_flow(
    specification: UserFlowSpecification,
    *,
    known_screen_ids: Iterable[UUID] = (),
    known_requirement_ids: Iterable[UUID] = (),
    flow_name: str | None = None,
    flow_description: str | None = None,
) -> FlowValidationResult:
    findings: list[FlowValidationFinding] = []
    errors: list[str] = []
    warnings: list[str] = []

    def add_finding(
        rule_id: str,
        severity: str,
        message: str,
        *,
        node_id: str | None = None,
        edge_id: str | None = None,
    ) -> None:
        findings.append(FlowValidationFinding(
            rule_id=rule_id,
            severity=severity,
            message=message,
            node_id=node_id,
            edge_id=edge_id,
        ))
        if severity == "error":
            errors.append(message)
        elif severity == "warning":
            warnings.append(message)

    if _contains_unsafe_content({
        "name": flow_name,
        "description": flow_description,
        "specification": specification.model_dump(mode="json"),
    }):
        add_finding(
            "unsafe_content",
            "error",
            "Flow contains markup or executable content that cannot be stored.",
        )

    nodes = specification.nodes
    edges = specification.edges
    node_by_id = {node.id: node for node in nodes}
    outgoing: dict[str, list] = {node.id: [] for node in nodes}
    for edge in edges:
        outgoing[edge.source_node_id].append(edge)

    start_nodes = [node for node in nodes if node.type == "start"]
    end_nodes = [node for node in nodes if node.type == "end"]

    if not nodes:
        add_finding("empty_flow", "error", "Flow must contain at least one node.")
    elif len(start_nodes) == 0:
        add_finding("start_node_missing", "error", "Flow requires a start node.")
    elif len(start_nodes) > 1:
        add_finding(
            "multiple_start_nodes",
            "warning",
            f"Flow has {len(start_nodes)} start nodes; verify whether multiple entry points are intended.",
        )

    if nodes and len(end_nodes) == 0:
        add_finding(
            "end_node_missing",
            "warning",
            "Flow has no end node to represent journey completion.",
        )

    valid_screens = set(known_screen_ids)
    for node in nodes:
        if node.type == "screen":
            if node.screen_id is None:
                add_finding(
                    "screen_node_unlinked",
                    "warning",
                    f"Screen node '{node.label}' is not linked to a project screen design.",
                    node_id=node.id,
                )
            elif node.screen_id not in valid_screens:
                add_finding(
                    "screen_node_reference_invalid",
                    "error",
                    f"Screen node '{node.label}' references a screen that does not exist in this project.",
                    node_id=node.id,
                )

    valid_requirements = set(known_requirement_ids)
    invalid_req_ids = set(specification.source_requirement_ids) - valid_requirements
    if invalid_req_ids:
        add_finding(
            "invalid_requirement_reference",
            "error",
            "Flow references one or more requirements outside this project.",
        )
    elif not specification.source_requirement_ids:
        add_finding(
            "requirement_traceability_missing",
            "warning",
            "Flow is not yet linked to any project requirements.",
        )

    # Reachability BFS from start nodes
    unreachable_ids: list[str] = []
    if start_nodes:
        visited: set[str] = set()
        queue: deque[str] = deque(node.id for node in start_nodes)
        visited.update(queue)
        while queue:
            current = queue.popleft()
            for edge in outgoing[current]:
                if edge.target_node_id not in visited:
                    visited.add(edge.target_node_id)
                    queue.append(edge.target_node_id)
        for node in nodes:
            if node.id not in visited:
                unreachable_ids.append(node.id)
                add_finding(
                    "unreachable_node",
                    "warning",
                    f"Node '{node.label}' cannot be reached from any start node.",
                    node_id=node.id,
                )

    # Dead-end detection and decision branching
    dead_end_ids: list[str] = []
    for node in nodes:
        out_edges = outgoing[node.id]
        if node.type != "end" and len(out_edges) == 0:
            dead_end_ids.append(node.id)
            add_finding(
                "dead_end_node",
                "warning",
                f"Node '{node.label}' has no outgoing transitions.",
                node_id=node.id,
            )
        if node.type == "decision":
            if len(out_edges) < 2:
                add_finding(
                    "decision_branching_incomplete",
                    "warning",
                    f"Decision '{node.label}' should have at least two outgoing branches.",
                    node_id=node.id,
                )
            for edge in out_edges:
                if not edge.is_default and not (edge.condition and edge.condition.strip()) and not (edge.label and edge.label.strip()):
                    add_finding(
                        "decision_branch_unlabeled",
                        "warning",
                        f"Branch from decision '{node.label}' lacks a condition or label.",
                        node_id=node.id,
                        edge_id=edge.id,
                    )

    # Self-loops and cycle detection (warning for human review)
    for edge in edges:
        if edge.source_node_id == edge.target_node_id:
            node_label = node_by_id[edge.source_node_id].label
            add_finding(
                "self_loop_transition",
                "warning",
                f"Node '{node_label}' transitions directly to itself.",
                node_id=edge.source_node_id,
                edge_id=edge.id,
            )

    cycle_detected = _has_cycle(node_by_id.keys(), outgoing)
    if cycle_detected:
        add_finding(
            "flow_cycle_detected",
            "warning",
            "Flow contains a loop/cycle; confirm there is an intentional exit path.",
        )

    status = "invalid" if errors else ("warning" if warnings else "valid")
    return FlowValidationResult(
        status=status,
        errors=errors,
        warnings=warnings,
        checks_performed=FLOW_CHECKS,
        findings=findings,
        summary=FlowValidationSummary(
            node_count=len(nodes),
            edge_count=len(edges),
            start_count=len(start_nodes),
            end_count=len(end_nodes),
            unreachable_node_ids=unreachable_ids,
            dead_end_node_ids=dead_end_ids,
            cycle_detected=cycle_detected,
        ),
    )


def _has_cycle(node_ids: Iterable[str], outgoing: dict[str, list]) -> bool:
    # 0 = unvisited, 1 = visiting, 2 = visited
    state: dict[str, int] = {node_id: 0 for node_id in node_ids}

    def dfs(node_id: str) -> bool:
        state[node_id] = 1
        for edge in outgoing.get(node_id, []):
            target = edge.target_node_id
            if state.get(target) == 1:
                return True
            if state.get(target) == 0 and dfs(target):
                return True
        state[node_id] = 2
        return False

    return any(state[node_id] == 0 and dfs(node_id) for node_id in list(state.keys()))
