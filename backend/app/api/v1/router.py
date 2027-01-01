from fastapi import APIRouter

from app.api.v1.routes import ai, architectures, auth, billing, consistency, designs, flows, health, projects, requirements, uiux, uml, verification, workspaces

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(workspaces.router)
api_router.include_router(projects.router)
api_router.include_router(ai.router)
api_router.include_router(architectures.router)
api_router.include_router(uml.router)
api_router.include_router(requirements.router)
api_router.include_router(designs.router)
api_router.include_router(consistency.router)
api_router.include_router(uiux.router)
api_router.include_router(flows.router)
api_router.include_router(verification.router)

api_router.include_router(billing.router)
