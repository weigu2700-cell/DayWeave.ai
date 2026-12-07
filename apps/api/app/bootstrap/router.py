from fastapi import APIRouter

from app.modules.planning.api import agenda_router as agenda, planning_router as planning
from app.modules.assistant.api import router as agent
from app.modules.identity.api import router as auth
from app.modules.conversations.api import router as conversations
from app.modules.tasks.api import router as tasks

api_router = APIRouter()

api_router.include_router(tasks.router)
api_router.include_router(agenda.router)
api_router.include_router(planning.router)
api_router.include_router(auth.router)
api_router.include_router(agent.router)
api_router.include_router(conversations.router)
