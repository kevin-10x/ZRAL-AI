from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.entities import AgentRunStatus, DesignStatus


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


Platform = Literal["web", "responsive_web", "ios", "android", "desktop", "tablet"]
DimensionUnit = Literal["px", "rem", "em", "percent"]
SafeIdentifier = Annotated[str, Field(min_length=1, max_length=100, pattern=r"^[A-Za-z][A-Za-z0-9_.-]*$")]
ColorHex = Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?$")]


class ScreenViewport(StrictModel):
    width: int = Field(gt=0, le=10000)
    height: int = Field(gt=0, le=10000)
    unit: Literal["px", "dp"] = "px"
    orientation: Literal["portrait", "landscape", "any"] = "any"


class ScreenMetadata(StrictModel):
    screen_type: str = Field(min_length=1, max_length=100)
    platform: Platform

    @field_validator("screen_type")
    @classmethod
    def validate_screen_type(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("screen_type cannot be blank")
        return value


class RegionVisualStyle(StrictModel):
    background_color: ColorHex | None = None
    border_color: ColorHex | None = None
    border_radius_px: float | None = Field(default=None, ge=0, le=200)
    padding_px: float | None = Field(default=None, ge=0, le=200)
    gap_px: float | None = Field(default=None, ge=0, le=200)
    direction: Literal["column", "row", "grid"] | None = None
    grid_columns: int | None = Field(default=None, ge=1, le=6)
    align_items: Literal["stretch", "start", "center", "end"] | None = None


class ComponentVisualStyle(StrictModel):
    background_color: ColorHex | None = None
    text_color: ColorHex | None = None
    border_color: ColorHex | None = None
    border_width_px: float | None = Field(default=None, ge=0, le=20)
    border_radius_px: float | None = Field(default=None, ge=0, le=200)
    width_value: float | None = Field(default=None, gt=0, le=10000)
    width_unit: DimensionUnit | None = None
    height_value: float | None = Field(default=None, gt=0, le=10000)
    height_unit: DimensionUnit | None = None
    padding_x_px: float | None = Field(default=None, ge=0, le=200)
    padding_y_px: float | None = Field(default=None, ge=0, le=200)
    margin_top_px: float | None = Field(default=None, ge=0, le=200)
    margin_bottom_px: float | None = Field(default=None, ge=0, le=200)
    font_size_px: float | None = Field(default=None, ge=8, le=128)
    font_weight: int | None = Field(default=None, ge=100, le=900, multiple_of=100)
    line_height: float | None = Field(default=None, ge=0.8, le=4)
    text_align: Literal["left", "center", "right", "justify"] | None = None
    align_self: Literal["stretch", "start", "center", "end"] | None = None
    opacity: float | None = Field(default=None, ge=0, le=1)


class LayoutRegion(StrictModel):
    id: SafeIdentifier
    name: str = Field(min_length=1, max_length=150)
    region_type: Literal["header", "navigation", "main", "sidebar", "footer", "modal", "custom"]
    description: str = Field(min_length=1, max_length=2000)
    order: int = Field(ge=0, le=1000)
    component_reference_ids: list[SafeIdentifier] = Field(default_factory=list, max_length=100)
    style: RegionVisualStyle | None = None


class ScreenComponentProperties(StrictModel):
    label: str | None = Field(default=None, max_length=200)
    title: str | None = Field(default=None, max_length=300)
    text: str | None = Field(default=None, max_length=1000)
    placeholder: str | None = Field(default=None, max_length=200)
    variant: Literal["primary", "secondary", "tertiary", "danger", "success", "warning", "info", "outlined", "filled"] | None = None
    required: bool | None = None
    disabled: bool | None = None
    read_only: bool | None = None
    sortable: bool | None = None
    filterable: bool | None = None
    searchable: bool | None = None
    page_size: int | None = Field(default=None, ge=1, le=500)
    chart_type: Literal["bar", "line", "pie", "area", "scatter"] | None = None
    design_token_ids: list[SafeIdentifier] = Field(default_factory=list, max_length=100)
    style: ComponentVisualStyle | None = None


class ScreenComponentReference(StrictModel):
    id: SafeIdentifier
    component_key: SafeIdentifier
    purpose: str = Field(min_length=1, max_length=1000)
    region_id: SafeIdentifier | None = None
    properties: ScreenComponentProperties = Field(default_factory=ScreenComponentProperties)


class ScreenContentDescription(StrictModel):
    id: SafeIdentifier
    content_type: Literal["heading", "body", "label", "helper", "empty_state", "error", "other"]
    description: str = Field(min_length=1, max_length=2000)
    component_reference_id: SafeIdentifier | None = None


class ScreenInteraction(StrictModel):
    id: SafeIdentifier
    trigger: str = Field(min_length=1, max_length=300)
    action: str = Field(min_length=1, max_length=1000)
    outcome: str = Field(min_length=1, max_length=1000)
    component_reference_id: SafeIdentifier | None = None


class ScreenNavigationReference(StrictModel):
    id: SafeIdentifier
    target_screen_id: UUID
    label: str = Field(min_length=1, max_length=200)
    trigger: str = Field(min_length=1, max_length=300)
    condition: str | None = Field(default=None, max_length=1000)
    allowed_user_roles: list[str] = Field(default_factory=list, max_length=100)


class ScreenUserRole(StrictModel):
    role: str = Field(min_length=1, max_length=120)
    goals: list[str] = Field(default_factory=list, max_length=30)
    information_needs: list[str] = Field(default_factory=list, max_length=30)
    available_actions: list[str] = Field(default_factory=list, max_length=50)


class ScreenApplicationState(StrictModel):
    id: SafeIdentifier
    state: Literal["loading", "empty", "success", "error", "validation_failure", "permission_denied"]
    description: str = Field(min_length=1, max_length=1000)
    component_reference_ids: list[SafeIdentifier] = Field(default_factory=list, max_length=100)


class ScreenValidationBehavior(StrictModel):
    id: SafeIdentifier
    component_reference_id: SafeIdentifier
    condition: str = Field(min_length=1, max_length=500)
    message: str = Field(min_length=1, max_length=500)
    prevents_action: bool = True


class ResponsiveBehavior(StrictModel):
    breakpoint_name: SafeIdentifier
    behavior: str = Field(min_length=1, max_length=1000)
    affected_region_ids: list[SafeIdentifier] = Field(default_factory=list, max_length=100)


class AccessibilityConsiderations(StrictModel):
    semantic_landmarks: list[str] = Field(default_factory=list, max_length=30)
    keyboard_navigation: bool = True
    focus_order: list[SafeIdentifier] = Field(default_factory=list, max_length=200)
    screen_reader_notes: list[str] = Field(default_factory=list, max_length=100)
    considerations: list[str] = Field(default_factory=list, max_length=100)


class ScreenDesignSpecification(StrictModel):
    metadata: ScreenMetadata
    viewport: ScreenViewport
    screen_key: SafeIdentifier | None = None
    purpose: str | None = Field(default=None, max_length=2000)
    user_roles: list[ScreenUserRole] = Field(default_factory=list, max_length=100)
    source_requirement_ids: list[UUID] = Field(default_factory=list, max_length=500)
    source_architecture_id: UUID | None = None
    layout_regions: list[LayoutRegion] = Field(default_factory=list, max_length=100)
    component_references: list[ScreenComponentReference] = Field(default_factory=list, max_length=500)
    content_descriptions: list[ScreenContentDescription] = Field(default_factory=list, max_length=500)
    interactions: list[ScreenInteraction] = Field(default_factory=list, max_length=500)
    navigation_references: list[ScreenNavigationReference] = Field(default_factory=list, max_length=200)
    application_states: list[ScreenApplicationState] = Field(default_factory=list, max_length=100)
    validation_behavior: list[ScreenValidationBehavior] = Field(default_factory=list, max_length=200)
    responsive_behaviors: list[ResponsiveBehavior] = Field(default_factory=list, max_length=100)
    accessibility: AccessibilityConsiderations = Field(default_factory=AccessibilityConsiderations)
    assumptions: list[str] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def validate_unique_references(self) -> "ScreenDesignSpecification":
        if len(self.source_requirement_ids) != len(set(self.source_requirement_ids)):
            raise ValueError("source_requirement_ids must be unique")
        element_ids: list[str] = []
        for field_name in (
            "layout_regions", "component_references", "content_descriptions",
            "interactions", "navigation_references", "application_states", "validation_behavior",
        ):
            items = getattr(self, field_name)
            element_ids.extend(item.id for item in items)
        if len(element_ids) != len(set(element_ids)):
            raise ValueError("screen element IDs must be globally unique")
        region_ids = {item.id for item in self.layout_regions}
        component_ids = {item.id for item in self.component_references}
        for region in self.layout_regions:
            unknown = set(region.component_reference_ids) - component_ids
            if unknown:
                raise ValueError(f"layout region '{region.id}' references unknown components: {', '.join(sorted(unknown))}")
        for component in self.component_references:
            if component.region_id is not None and component.region_id not in region_ids:
                raise ValueError(f"component '{component.id}' references unknown region '{component.region_id}'")
        for content in self.content_descriptions:
            if content.component_reference_id is not None and content.component_reference_id not in component_ids:
                raise ValueError(f"content '{content.id}' references unknown component '{content.component_reference_id}'")
        for interaction in self.interactions:
            if interaction.component_reference_id is not None and interaction.component_reference_id not in component_ids:
                raise ValueError(f"interaction '{interaction.id}' references unknown component '{interaction.component_reference_id}'")
        for state in self.application_states:
            unknown = set(state.component_reference_ids) - component_ids
            if unknown:
                raise ValueError(f"application state '{state.id}' references unknown components: {', '.join(sorted(unknown))}")
        for behavior in self.validation_behavior:
            if behavior.component_reference_id not in component_ids:
                raise ValueError(f"validation behavior '{behavior.id}' references unknown component '{behavior.component_reference_id}'")
        for behavior in self.responsive_behaviors:
            unknown = set(behavior.affected_region_ids) - region_ids
            if unknown:
                raise ValueError(f"responsive behavior references unknown regions: {', '.join(sorted(unknown))}")
        return self


class GeneratedNavigationReference(StrictModel):
    id: SafeIdentifier
    target_screen_key: SafeIdentifier
    label: str = Field(min_length=1, max_length=200)
    trigger: str = Field(min_length=1, max_length=300)
    condition: str | None = Field(default=None, max_length=1000)
    allowed_user_roles: list[str] = Field(default_factory=list, max_length=100)


class GeneratedScreenDesign(StrictModel):
    screen_key: SafeIdentifier
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=5000)
    specification: ScreenDesignSpecification
    navigation: list[GeneratedNavigationReference] = Field(default_factory=list, max_length=200)


class UIUXAgentOutput(StrictModel):
    status: Literal["ready", "needs_clarification"]
    screens: list[GeneratedScreenDesign] = Field(default_factory=list, max_length=100)
    clarification_questions: list[str] = Field(default_factory=list, max_length=100)
    assumptions: list[str] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def validate_output_status(self) -> "UIUXAgentOutput":
        if self.status == "ready" and not self.screens:
            raise ValueError("ready output must contain at least one screen")
        if self.status == "needs_clarification" and (self.screens or not self.clarification_questions):
            raise ValueError("clarification output must include questions and no generated screens")
        keys = [screen.screen_key for screen in self.screens]
        if len(keys) != len(set(keys)):
            raise ValueError("screen keys must be unique")
        known_keys = set(keys)
        for screen in self.screens:
            unknown_targets = {
                link.target_screen_key for link in screen.navigation
            } - known_keys
            if unknown_targets:
                raise ValueError(
                    f"screen '{screen.screen_key}' references unknown screen keys: "
                    f"{', '.join(sorted(unknown_targets))}"
                )
        return self


class ScreenDesignCreate(StrictModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    specification: ScreenDesignSpecification

    @field_validator("name", "description")
    @classmethod
    def trim_text(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not value:
            raise ValueError("name cannot be blank")
        return value


class ScreenDesignUpdate(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    specification: ScreenDesignSpecification | None = None

    @field_validator("name", "description")
    @classmethod
    def trim_text(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def require_changes(self) -> "ScreenDesignUpdate":
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("name cannot be null")
        if "specification" in self.model_fields_set and self.specification is None:
            raise ValueError("specification cannot be null")
        return self


class DesignReviewRequest(StrictModel):
    status: Literal["draft", "under_review", "approved", "rejected"]
    review_comments: str | None = Field(default=None, max_length=5000)

    @field_validator("review_comments")
    @classmethod
    def trim_review_comments(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value


class ScreenDesignResponse(StrictModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    project_id: UUID
    architecture_id: UUID | None
    name: str
    description: str | None
    screen_type: str
    platform: Platform
    specification: ScreenDesignSpecification
    version: int
    status: DesignStatus
    created_by: UUID
    agent_run_id: UUID | None
    reviewed_by: UUID | None
    review_comments: str | None
    approved_at: datetime | None
    rejected_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ScreenDesignVersionResponse(StrictModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    screen_design_id: UUID
    version: int
    snapshot: dict[str, Any]
    created_by: UUID
    created_at: datetime


class ColorPaletteValue(StrictModel):
    light: ColorHex
    dark: ColorHex | None = None


class TypographyValue(StrictModel):
    font_family: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9 ,._-]+$")
    font_size: float = Field(gt=0, le=1000)
    font_size_unit: DimensionUnit = "px"
    font_weight: int = Field(ge=100, le=900, multiple_of=100)
    line_height: float = Field(gt=0, le=5)
    letter_spacing: float = Field(ge=-20, le=100)


class DimensionValue(StrictModel):
    value: float = Field(gt=0, le=10000)
    unit: DimensionUnit = "px"


class ShadowValue(StrictModel):
    offset_x: float = Field(ge=-1000, le=1000)
    offset_y: float = Field(ge=-1000, le=1000)
    blur: float = Field(ge=0, le=1000)
    spread: float = Field(ge=-1000, le=1000)
    color: ColorHex
    inset: bool = False


class BreakpointValue(StrictModel):
    width: int = Field(gt=0, le=10000)
    unit: Literal["px"] = "px"


class DesignTokenBase(StrictModel):
    id: SafeIdentifier
    name: str = Field(min_length=1, max_length=120)


class ColorDesignToken(DesignTokenBase):
    category: Literal["color"]
    palette: SafeIdentifier = "default"
    value: ColorPaletteValue


class TypographyDesignToken(DesignTokenBase):
    category: Literal["typography"]
    value: TypographyValue


class DimensionDesignToken(DesignTokenBase):
    category: Literal["spacing", "border_radius"]
    value: DimensionValue


class ShadowDesignToken(DesignTokenBase):
    category: Literal["shadow"]
    value: ShadowValue


class BreakpointDesignToken(DesignTokenBase):
    category: Literal["breakpoint"]
    value: BreakpointValue


DesignToken = Annotated[
    ColorDesignToken
    | TypographyDesignToken
    | DimensionDesignToken
    | ShadowDesignToken
    | BreakpointDesignToken,
    Field(discriminator="category"),
]


class UIUXGenerationRequest(StrictModel):
    project_id: UUID
    architecture_id: UUID | None = None
    target_platform: Literal["web", "mobile", "both"] = "web"
    design_preferences: list[str] = Field(default_factory=list, max_length=50)
    design_system_id: UUID | None = None
    generation_instructions: str | None = Field(default=None, max_length=5000)


class UIUXValidationFinding(StrictModel):
    rule_id: SafeIdentifier
    severity: Literal["error", "warning", "info"]
    status: Literal["invalid", "warning", "needs_clarification"]
    message: str = Field(min_length=1, max_length=2000)
    screen_id: UUID | None = None
    requirement_ids: list[UUID] = Field(default_factory=list, max_length=500)


class UIUXValidationResult(StrictModel):
    status: Literal["valid", "warning", "invalid", "needs_clarification"]
    errors: list[str] = Field(default_factory=list, max_length=500)
    warnings: list[str] = Field(default_factory=list, max_length=500)
    checks_performed: list[str] = Field(default_factory=list, max_length=100)
    findings: list[UIUXValidationFinding] = Field(default_factory=list, max_length=1000)
    uncovered_requirement_ids: list[UUID] = Field(default_factory=list, max_length=500)


class UIUXAgentRunResponse(StrictModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    project_id: UUID
    agent_type: str
    status: AgentRunStatus
    model: str | None
    input_data: dict[str, Any]
    output_data: dict[str, Any] | None
    error_message: str | None
    output_summary: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class UIUXGenerationResponse(StrictModel):
    project_id: UUID
    architecture_id: UUID | None
    design_system_id: UUID | None
    status: Literal["valid", "warning", "invalid", "needs_clarification"]
    screens: list["ScreenDesignResponse"] = Field(default_factory=list, max_length=100)
    validation: UIUXValidationResult
    clarification_questions: list[str] = Field(default_factory=list, max_length=100)
    assumptions: list[str] = Field(default_factory=list, max_length=200)
    agent_run: UIUXAgentRunResponse


class ComponentConvention(StrictModel):
    component_key: SafeIdentifier
    purpose: str = Field(min_length=1, max_length=1000)
    guidance: list[str] = Field(default_factory=list, max_length=50)


class DesignAccessibilityConstraints(StrictModel):
    minimum_contrast_ratio: float = Field(default=4.5, ge=1, le=21)
    minimum_touch_target_px: int = Field(default=44, ge=1, le=1000)
    focus_indicator_required: bool = True
    keyboard_accessibility_required: bool = True
    reduced_motion_supported: bool = True
    text_scaling_supported: bool = True
    additional_constraints: list[str] = Field(default_factory=list, max_length=100)


class DesignSystemSpecification(StrictModel):
    tokens: list[DesignToken] = Field(default_factory=list, max_length=1000)
    component_conventions: list[ComponentConvention] = Field(default_factory=list, max_length=500)
    accessibility: DesignAccessibilityConstraints = Field(default_factory=DesignAccessibilityConstraints)

    @model_validator(mode="after")
    def validate_unique_tokens_and_conventions(self) -> "DesignSystemSpecification":
        token_ids = [token.id for token in self.tokens]
        if len(token_ids) != len(set(token_ids)):
            raise ValueError("design token IDs must be unique")
        token_names = [(token.category, token.name.casefold()) for token in self.tokens]
        if len(token_names) != len(set(token_names)):
            raise ValueError("design token names must be unique within each category")
        convention_keys = [item.component_key.casefold() for item in self.component_conventions]
        if len(convention_keys) != len(set(convention_keys)):
            raise ValueError("component convention keys must be unique")
        return self


class DesignSystemCreate(StrictModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    specification: DesignSystemSpecification = Field(default_factory=DesignSystemSpecification)

    @field_validator("name", "description")
    @classmethod
    def trim_text(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not value:
            raise ValueError("name cannot be blank")
        return value


class DesignSystemUpdate(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    specification: DesignSystemSpecification | None = None

    @field_validator("name", "description")
    @classmethod
    def trim_text(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def require_changes(self) -> "DesignSystemUpdate":
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("name cannot be null")
        if "specification" in self.model_fields_set and self.specification is None:
            raise ValueError("specification cannot be null")
        return self


class DesignSystemResponse(StrictModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    project_id: UUID
    name: str
    description: str | None
    specification: DesignSystemSpecification
    version: int
    status: DesignStatus
    created_by: UUID
    agent_run_id: UUID | None
    reviewed_by: UUID | None
    review_comments: str | None
    approved_at: datetime | None
    rejected_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DesignSystemVersionResponse(StrictModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    design_system_id: UUID
    version: int
    snapshot: dict[str, Any]
    created_by: UUID
    created_at: datetime


UIUXGenerationResponse.model_rebuild()
