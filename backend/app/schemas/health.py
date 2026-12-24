from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    database: str
    version: str


class RootResponse(BaseModel):
    name: str
    version: str
    message: str
