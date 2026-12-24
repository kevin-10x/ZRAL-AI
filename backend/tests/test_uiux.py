from typing import Any
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import TypeAdapter, ValidationError

from app.api.v1.routes.uiux import EDIT_ROLES
from app.dependencies.project import ProjectAccess, require_project_role
from app.main import app
from app.models.entities import (
    DesignStatus,
    DesignSystem,
    DesignSystemVersion,
    Project,
    ProjectStatus,
    ScreenDesign,
    ScreenDesignVersion,
    WorkspaceMember,
    WorkspaceRole,
)
from app.schemas.uiux import (
    DesignSystemCreate,
    DesignSystemSpecification,
    DesignSystemUpdate,
    DesignReviewRequest,
    DesignToken,
    ScreenDesignCreate,
    ScreenDesignSpecification,
    ScreenDesignUpdate,
)
from app.services.uiux_service import (
    ReadOnlyDesignError,
    create_design_system,
    create_screen_design,
    review_screen_design,
    set_design_token,
    update_design_system,
    update_screen_design,
)


class FakeResult:
    def __init__(self, values: list[Any] | None = None) -> None:
        self.values = values or []

    def all(self) -> list[Any]:
        return self.values


class FakeSession:
    def __init__(
        self,
        scalar_values: list[Any] | None = None,
        scalar_rows: list[list[Any]] | None = None,
    ) -> None:
        self.scalar_values = list(scalar_values or [])
        self.scalar_rows = list(scalar_rows or [])
        self.added: list[Any] = []
        self.commits = 0

    def scalar(self, statement: Any) -> Any:
        del statement
        return self.scalar_values.pop(0) if self.scalar_values else None

    def scalars(self, statement: Any) -> FakeResult:
        del statement
        return FakeResult(self.scalar_rows.pop(0) if self.scalar_rows else [])

    def add(self, value: Any) -> None:
        self.added.append(value)

    def commit(self) -> None:
        self.commits += 1

    def refresh(self, value: Any) -> None:
        del value

    def rollback(self) -> None:
        pass


def project() -> Project:
    return Project(
        id=uuid4(),
        workspace_id=uuid4(),
        created_by=uuid4(),
        name="Atlas",
        project_type="web",
        status=ProjectStatus.DRAFT,
    )


def screen_payload(**updates: Any) -> ScreenDesignCreate:
    values: dict[str, Any] = {
        "name": "Sign in",
        "specification": {
            "metadata": {"screen_type": "authentication", "platform": "responsive_web"},
            "viewport": {"width": 1440, "height": 900},
        },
    }
    values.update(updates)
    return ScreenDesignCreate.model_validate(values)


def test_screen_specification_rejects_bad_component_and_region_references() -> None:
    with pytest.raises(ValidationError):
        ScreenDesignSpecification.model_validate({
            "metadata": {"screen_type": "home", "platform": "web"},
            "viewport": {"width": 1280, "height": 800},
            "layout_regions": [{
                "id": "main",
                "name": "Main",
                "region_type": "main",
                "description": "Main content",
                "order": 0,
                "component_reference_ids": ["missing"],
            }],
        })


def test_design_token_schema_is_discriminated_and_rejects_unsafe_color() -> None:
    adapter = TypeAdapter(DesignToken)
    token = adapter.validate_python({
        "id": "primary",
        "name": "Primary",
        "category": "color",
        "value": {"light": "#112233", "dark": "#445566"},
    })
    assert token.category == "color"
    with pytest.raises(ValidationError):
        adapter.validate_python({
            "id": "primary",
            "name": "Primary",
            "category": "color",
            "value": {"light": "url(javascript:alert(1))"},
        })


def test_screen_create_and_edit_store_immutable_version_snapshots() -> None:
    item_project = project()
    db = FakeSession()
    screen = create_screen_design(db, item_project, item_project.created_by, screen_payload())

    assert isinstance(screen, ScreenDesign)
    assert screen.status is DesignStatus.DRAFT
    assert screen.version == 1
    assert isinstance(db.added[-1], ScreenDesignVersion)
    assert db.added[-1].snapshot["specification"]["metadata"]["platform"] == "responsive_web"

    update_screen_design(db, screen, ScreenDesignUpdate(name="Updated sign in"), item_project.created_by)
    assert screen.name == "Updated sign in"
    assert screen.version == 2
    assert [item.version for item in db.added if isinstance(item, ScreenDesignVersion)] == [1, 2]
    assert db.commits == 2


def test_screen_cross_project_architecture_reference_is_rejected() -> None:
    item_project = project()
    db = FakeSession(scalar_values=[None])
    payload = screen_payload(specification={
        "metadata": {"screen_type": "home", "platform": "web"},
        "viewport": {"width": 1280, "height": 800},
        "source_architecture_id": str(uuid4()),
    })
    with pytest.raises(LookupError, match="architecture"):
        create_screen_design(db, item_project, item_project.created_by, payload)


@pytest.mark.parametrize(
    ("reference_field", "reference_value", "expected_error"),
    [
        ("source_requirement_ids", [str(uuid4())], "requirement"),
        ("navigation_references", [{
            "id": "next",
            "target_screen_id": str(uuid4()),
            "label": "Next",
            "trigger": "Continue",
        }], "screen"),
    ],
)
def test_screen_references_must_resolve_inside_the_project(
    reference_field: str,
    reference_value: Any,
    expected_error: str,
) -> None:
    item_project = project()
    specification: dict[str, Any] = {
        "metadata": {"screen_type": "home", "platform": "web"},
        "viewport": {"width": 1280, "height": 800},
        reference_field: reference_value,
    }
    with pytest.raises(LookupError, match=expected_error):
        create_screen_design(
            FakeSession(),
            item_project,
            item_project.created_by,
            screen_payload(specification=specification),
        )


def test_approved_screen_design_is_read_only() -> None:
    item_project = project()
    screen = create_screen_design(FakeSession(), item_project, item_project.created_by, screen_payload())
    screen.status = DesignStatus.APPROVED
    with pytest.raises(ReadOnlyDesignError):
        update_screen_design(FakeSession(), screen, ScreenDesignUpdate(name="Changed"), item_project.created_by)


def test_human_screen_review_records_status_reviewer_and_version() -> None:
    item_project = project()
    reviewer_id = uuid4()
    db = FakeSession()
    screen = create_screen_design(db, item_project, item_project.created_by, screen_payload())
    assert screen.status is DesignStatus.DRAFT

    review_screen_design(
        db,
        screen,
        DesignReviewRequest(status="approved", review_comments="Reviewed by a human."),
        reviewer_id,
    )

    assert screen.status is DesignStatus.APPROVED
    assert screen.reviewed_by == reviewer_id
    assert screen.approved_at is not None
    assert screen.version == 2
    assert db.added[-1].snapshot["status"] == "approved"


def test_rejected_design_can_return_to_draft_for_revision() -> None:
    item_project = project()
    reviewer_id = uuid4()
    db = FakeSession()
    screen = create_screen_design(db, item_project, item_project.created_by, screen_payload())
    review_screen_design(
        db,
        screen,
        DesignReviewRequest(status="rejected", review_comments="Revise the empty state."),
        reviewer_id,
    )
    rejected_at = screen.rejected_at

    review_screen_design(db, screen, DesignReviewRequest(status="draft"), item_project.created_by)
    update_screen_design(db, screen, ScreenDesignUpdate(name="Revised sign in"), item_project.created_by)

    assert screen.status is DesignStatus.DRAFT
    assert screen.name == "Revised sign in"
    assert screen.reviewed_by == reviewer_id
    assert screen.rejected_at == rejected_at
    assert screen.version == 4


def test_design_system_creation_token_update_and_history() -> None:
    item_project = project()
    db = FakeSession()
    system = create_design_system(
        db,
        item_project,
        item_project.created_by,
        DesignSystemCreate(name="Atlas UI"),
    )
    assert isinstance(system, DesignSystem)
    assert system.status is DesignStatus.DRAFT
    assert isinstance(db.added[-1], DesignSystemVersion)

    token = TypeAdapter(DesignToken).validate_python({
        "id": "space-small",
        "name": "Small spacing",
        "category": "spacing",
        "value": {"value": 8, "unit": "px"},
    })
    set_design_token(db, system, token.id, token, item_project.created_by)
    assert system.version == 2
    assert system.specification["tokens"][0]["id"] == token.id
    assert [item.version for item in db.added if isinstance(item, DesignSystemVersion)] == [1, 2]

    updated = update_design_system(db, system, DesignSystemUpdate(name="Atlas Design System"), item_project.created_by)
    assert updated.name == "Atlas Design System"
    assert updated.version == 3


def test_design_system_schema_rejects_duplicate_tokens_and_invalid_values() -> None:
    with pytest.raises(ValidationError):
        DesignSystemSpecification.model_validate({
            "tokens": [
                {"id": "primary", "name": "Primary", "category": "color", "value": {"light": "#123456"}},
                {"id": "primary", "name": "Primary two", "category": "color", "value": {"light": "#654321"}},
            ],
        })
    with pytest.raises(ValidationError):
        DesignSystemCreate(name="  ")


def test_uiux_routes_exist_and_mutation_roles_exclude_viewers() -> None:
    paths = app.openapi()["paths"]
    assert "/api/v1/projects/{project_id}/screens" in paths
    assert "/api/v1/screens/{screen_id}" in paths
    assert "/api/v1/screens/{screen_id}/versions" in paths
    assert "/api/v1/screens/{screen_id}/review" in paths
    assert "/api/v1/projects/{project_id}/design-system" in paths
    assert "/api/v1/design-systems/{design_system_id}" in paths
    assert "/api/v1/design-systems/{design_system_id}/review" in paths
    assert "/api/v1/design-systems/{design_system_id}/tokens/{token_id}" in paths
    assert WorkspaceRole.VIEWER not in EDIT_ROLES


def test_viewer_project_access_dependency_rejects_uiux_mutation() -> None:
    access = ProjectAccess(
        project=project(),
        member=WorkspaceMember(workspace_id=uuid4(), user_id=uuid4(), role=WorkspaceRole.VIEWER),
    )
    with pytest.raises(HTTPException) as error:
        require_project_role(*EDIT_ROLES)(access)
    assert error.value.status_code == 403


def test_screen_specification_accepts_visual_designer_styles_and_rejects_invalid_values() -> None:
    spec = ScreenDesignSpecification.model_validate({
        "metadata": {"screen_type": "landing", "platform": "responsive_web"},
        "viewport": {"width": 1280, "height": 800},
        "layout_regions": [{
            "id": "region_main_1",
            "name": "Main",
            "region_type": "main",
            "description": "Hero and cards",
            "order": 0,
            "component_reference_ids": ["hero_image", "cta_button"],
            "style": {
                "direction": "grid",
                "grid_columns": 2,
                "gap_px": 16,
                "padding_px": 24,
                "background_color": "#F8FAFC",
                "border_radius_px": 12,
                "align_items": "stretch",
            },
        }],
        "component_references": [
            {
                "id": "hero_image",
                "component_key": "image",
                "purpose": "Display product screenshot placeholder",
                "region_id": "region_main_1",
                "properties": {
                    "title": "Dashboard preview",
                    "label": "Product screenshot",
                    "style": {
                        "border_radius_px": 8,
                        "width_value": 100,
                        "width_unit": "percent",
                    },
                },
            },
            {
                "id": "cta_button",
                "component_key": "button",
                "purpose": "Primary call to action",
                "region_id": "region_main_1",
                "properties": {
                    "label": "Get started",
                    "variant": "primary",
                    "style": {
                        "background_color": "#4F46E5",
                        "text_color": "#FFFFFF",
                        "padding_x_px": 20,
                        "padding_y_px": 12,
                        "font_size_px": 15,
                        "font_weight": 600,
                        "text_align": "center",
                        "align_self": "start",
                    },
                },
            },
        ],
    })
    assert spec.layout_regions[0].style is not None
    assert spec.layout_regions[0].style.direction == "grid"
    assert spec.component_references[1].properties.style is not None
    assert spec.component_references[1].properties.style.background_color == "#4F46E5"

    with pytest.raises(ValidationError):
        ScreenDesignSpecification.model_validate({
            "metadata": {"screen_type": "landing", "platform": "web"},
            "viewport": {"width": 1280, "height": 800},
            "component_references": [{
                "id": "bad_btn",
                "component_key": "button",
                "purpose": "Bad style",
                "properties": {
                    "style": {
                        "background_color": "url(javascript:alert(1))",
                    },
                },
            }],
        })

    with pytest.raises(ValidationError):
        ScreenDesignSpecification.model_validate({
            "metadata": {"screen_type": "landing", "platform": "web"},
            "viewport": {"width": 1280, "height": 800},
            "component_references": [{
                "id": "bad_font",
                "component_key": "text",
                "purpose": "Bad weight",
                "properties": {
                    "style": {
                        "font_weight": 450,
                    },
                },
            }],
        })


def test_visual_style_properties_do_not_trigger_unsupported_property_warnings() -> None:
    from app.models.entities import Architecture, Requirement, RequirementPriority, RequirementStatus, RequirementType
    from app.services.uiux_validation import validate_uiux_screens

    item_project = project()
    req = Requirement(
        id=uuid4(),
        project_id=item_project.id,
        requirement_code="FR-101",
        title="Show landing page",
        description="Users can view a landing page.",
        requirement_type=RequirementType.FUNCTIONAL,
        priority=RequirementPriority.HIGH,
        status=RequirementStatus.APPROVED,
    )
    arch = Architecture(
        id=uuid4(),
        project_id=item_project.id,
        created_by=item_project.created_by,
        name="Web arch",
        architecture_type="layered",
        status=DesignStatus.APPROVED,
        specification={},
        components=[],
    )
    screen = ScreenDesign(
        id=uuid4(),
        project_id=item_project.id,
        architecture_id=arch.id,
        name="Landing",
        screen_type="landing",
        platform="responsive_web",
        specification={
            "metadata": {"screen_type": "landing", "platform": "responsive_web"},
            "viewport": {"width": 1280, "height": 800},
            "purpose": "Showcase the product",
            "user_roles": [{"role": "visitor", "goals": ["Learn"], "information_needs": [], "available_actions": []}],
            "source_requirement_ids": [str(req.id)],
            "source_architecture_id": str(arch.id),
            "layout_regions": [{
                "id": "main",
                "name": "Main",
                "region_type": "main",
                "description": "Primary region",
                "order": 0,
                "component_reference_ids": ["hero_img", "hero_txt"],
            }],
            "component_references": [
                {
                    "id": "hero_img",
                    "component_key": "image",
                    "purpose": "Visual frame",
                    "region_id": "main",
                    "properties": {
                        "title": "Hero visual",
                        "style": {"border_radius_px": 12},
                    },
                },
                {
                    "id": "hero_txt",
                    "component_key": "text",
                    "purpose": "Intro copy",
                    "region_id": "main",
                    "properties": {
                        "title": "Welcome",
                        "text": "Design visually.",
                        "style": {"font_size_px": 20, "text_color": "#0F172A"},
                    },
                },
            ],
            "application_states": [
                {"id": "st_loading", "state": "loading", "description": "Loading"},
                {"id": "st_ok", "state": "success", "description": "Ready"},
                {"id": "st_err", "state": "error", "description": "Error"},
            ],
            "responsive_behaviors": [
                {"breakpoint_name": "desktop", "behavior": "Two columns", "affected_region_ids": ["main"]},
            ],
            "accessibility": {
                "semantic_landmarks": ["main"],
                "keyboard_navigation": True,
                "focus_order": [],
                "screen_reader_notes": ["Describe hero visual."],
                "considerations": [],
            },
        },
        version=1,
        status=DesignStatus.DRAFT,
        created_by=item_project.created_by,
    )
    result = validate_uiux_screens([screen], [req], arch, None, "web")
    rule_ids = {finding.rule_id for finding in result.findings}
    assert "unsupported_component_type" not in rule_ids
    assert "unsupported_component_properties" not in rule_ids
