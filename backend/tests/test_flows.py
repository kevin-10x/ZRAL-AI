from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models.entities import (
    DesignStatus,
    Project,
    ProjectStatus,
    UserFlow,
    UserFlowVersion,
)
from app.schemas.flows import (
    UserFlowCreate,
    UserFlowSpecification,
    UserFlowUpdate,
)
from app.schemas.uiux import DesignReviewRequest
from app.services.flow_service import (
    create_user_flow,
    delete_user_flow,
    review_user_flow,
    update_user_flow,
)
from app.services.flow_validation import validate_user_flow
from app.services.uiux_service import ReadOnlyDesignError


class FakeResult:
    def __init__(self, values: list[Any] | None = None) -> None:
        self.values = values or []

    def all(self) -> list[Any]:
        return self.values


class FakeSession:
    def __init__(self, scalar_rows: list[list[Any]] | None = None) -> None:
        self.scalar_rows = list(scalar_rows or [])
        self.added: list[Any] = []
        self.deleted: list[Any] = []
        self.commits = 0

    def scalars(self, statement: Any) -> FakeResult:
        del statement
        return FakeResult(self.scalar_rows.pop(0) if self.scalar_rows else [])

    def add(self, value: Any) -> None:
        self.added.append(value)

    def delete(self, value: Any) -> None:
        self.deleted.append(value)

    def commit(self) -> None:
        self.commits += 1

    def refresh(self, value: Any) -> None:
        del value


def sample_project() -> Project:
    return Project(
        id=uuid4(),
        workspace_id=uuid4(),
        created_by=uuid4(),
        name="Atlas",
        project_type="web",
        status=ProjectStatus.DRAFT,
    )


def sample_spec(screen_id=None, req_ids=None) -> UserFlowSpecification:
    return UserFlowSpecification.model_validate({
        "persona": "Operator",
        "goal": "Complete onboarding",
        "nodes": [
            {"id": "start_1", "type": "start", "label": "Start", "position": {"x": 40, "y": 100}},
            {"id": "screen_1", "type": "screen", "label": "Welcome", "screen_id": str(screen_id) if screen_id else None, "position": {"x": 240, "y": 100}},
            {"id": "decision_1", "type": "decision", "label": "Verified?", "position": {"x": 440, "y": 100}},
            {"id": "end_ok", "type": "end", "label": "Done", "position": {"x": 640, "y": 40}},
            {"id": "end_fail", "type": "end", "label": "Retry", "position": {"x": 640, "y": 160}},
        ],
        "edges": [
            {"id": "e1", "source_node_id": "start_1", "target_node_id": "screen_1", "label": "Open"},
            {"id": "e2", "source_node_id": "screen_1", "target_node_id": "decision_1", "label": "Submit"},
            {"id": "e3", "source_node_id": "decision_1", "target_node_id": "end_ok", "label": "Yes", "condition": "verified"},
            {"id": "e4", "source_node_id": "decision_1", "target_node_id": "end_fail", "label": "No", "is_default": True},
        ],
        "source_requirement_ids": [str(r) for r in (req_ids or [])],
    })


def test_flow_schema_rejects_duplicate_ids_and_missing_endpoints() -> None:
    with pytest.raises(ValidationError):
        UserFlowSpecification.model_validate({
            "nodes": [
                {"id": "n1", "type": "start", "label": "A"},
                {"id": "n1", "type": "end", "label": "B"},
            ],
        })
    with pytest.raises(ValidationError):
        UserFlowSpecification.model_validate({
            "nodes": [{"id": "n1", "type": "start", "label": "A"}],
            "edges": [{"id": "e1", "source_node_id": "n1", "target_node_id": "missing"}],
        })


def test_validate_user_flow_clean_valid() -> None:
    screen_id = uuid4()
    req_id = uuid4()
    result = validate_user_flow(
        sample_spec(screen_id=screen_id, req_ids=[req_id]),
        known_screen_ids=[screen_id],
        known_requirement_ids=[req_id],
        flow_name="Onboarding",
    )
    assert result.status == "valid"
    assert result.errors == []
    assert result.warnings == []
    assert result.summary.node_count == 5
    assert result.summary.edge_count == 4
    assert result.summary.cycle_detected is False


def test_validate_user_flow_detects_missing_start_unreachable_dead_end_and_cycle() -> None:
    spec = UserFlowSpecification.model_validate({
        "nodes": [
            {"id": "a", "type": "action", "label": "Step A"},
            {"id": "b", "type": "action", "label": "Step B"},
            {"id": "d", "type": "decision", "label": "Only one branch"},
        ],
        "edges": [
            {"id": "e1", "source_node_id": "a", "target_node_id": "b", "label": "Next"},
            {"id": "e2", "source_node_id": "b", "target_node_id": "a", "label": "Loop"},
        ],
    })
    result = validate_user_flow(spec, flow_name="Broken")
    rule_ids = {finding.rule_id for finding in result.findings}
    assert result.status == "invalid"
    assert "start_node_missing" in rule_ids
    assert "end_node_missing" in rule_ids
    assert "dead_end_node" in rule_ids
    assert "decision_branching_incomplete" in rule_ids
    assert "flow_cycle_detected" in rule_ids
    assert result.summary.cycle_detected is True


def test_validate_user_flow_rejects_unsafe_markup() -> None:
    spec = sample_spec()
    result = validate_user_flow(spec, flow_name="<script>alert(1)</script>")
    assert result.status == "invalid"
    assert any(f.rule_id == "unsafe_content" for f in result.findings)


def test_create_update_review_and_readonly_flow_lifecycle() -> None:
    proj = sample_project()
    user_id = uuid4()
    screen_id = uuid4()
    db = FakeSession(scalar_rows=[[screen_id], [screen_id]])

    payload = UserFlowCreate(name="Onboarding", description="Main path", specification=sample_spec(screen_id=screen_id))
    flow = create_user_flow(db, proj, user_id, payload)
    assert isinstance(flow, UserFlow)
    assert flow.version == 1
    assert flow.status is DesignStatus.DRAFT
    assert any(isinstance(item, UserFlowVersion) and item.version == 1 for item in db.added)

    updated = update_user_flow(db, flow, UserFlowUpdate(name="Onboarding v2"), user_id)
    assert updated.version == 2
    assert updated.name == "Onboarding v2"

    reviewed = review_user_flow(db, flow, DesignReviewRequest(status="approved", review_comments="Looks good"), user_id)
    assert reviewed.status is DesignStatus.APPROVED
    assert reviewed.version == 3

    with pytest.raises(ReadOnlyDesignError):
        update_user_flow(db, flow, UserFlowUpdate(name="Cannot edit"), user_id)

    with pytest.raises(ReadOnlyDesignError):
        delete_user_flow(db, flow)


def test_create_user_flow_rejects_cross_project_screen_reference() -> None:
    proj = sample_project()
    user_id = uuid4()
    foreign_screen_id = uuid4()
    db = FakeSession(scalar_rows=[[]])  # Not found in project

    payload = UserFlowCreate(name="Bad link", specification=sample_spec(screen_id=foreign_screen_id))
    with pytest.raises(LookupError, match="screen"):
        create_user_flow(db, proj, user_id, payload)
