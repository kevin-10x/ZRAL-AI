from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.entities import ProjectStatus, WorkspaceRole


class ProjectCreate(BaseModel):
    workspace_id: UUID
    name: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=10000)
    project_type: str = Field(min_length=1, max_length=100)

    @field_validator("name", "project_type", mode="before")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        if not isinstance(value, str):
            return value
        return value.strip()

    @field_validator("description", mode="before")
    @classmethod
    def trim_description(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=10000)
    project_type: str | None = Field(default=None, min_length=1, max_length=100)
    status: ProjectStatus | None = None

    @field_validator("name", "project_type", mode="before")
    @classmethod
    def trim_optional_required_text(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value

    @field_validator("description", mode="before")
    @classmethod
    def trim_optional_description(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    created_by: UUID
    name: str
    description: str | None
    project_type: str
    status: ProjectStatus
    created_at: datetime
    updated_at: datetime
    workspace_role: WorkspaceRole | None = None


class ProjectVersionCreate(BaseModel):
    version_summary: str | None = Field(default=None, max_length=5000)

    @field_validator("version_summary", mode="before")
    @classmethod
    def trim_summary(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value


class ProjectVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    created_by: UUID
    version_number: int
    snapshot: dict
    version_summary: str | None
    created_at: datetime
