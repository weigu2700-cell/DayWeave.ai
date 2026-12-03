from fastapi import APIRouter

from app.api.v1 import agenda, agent, auth, planning, tasks

api_router = APIRouter()

api_router.include_router(tasks.router)
api_router.include_router(agenda.router)
api_router.include_router(planning.router)
api_router.include_router(auth.router)
api_router.include_router(agent.router)
