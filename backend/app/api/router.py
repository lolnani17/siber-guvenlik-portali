from fastapi import APIRouter

from app.assignments.router import router as assignments_router
from app.auth.router import router as auth_router
from app.courses.router import router as courses_router
from app.health.router import router as health_router
from app.quizzes.router import router as quizzes_router
from app.progress.router import router as progress_router
from app.tutor_api.router import router as tutor_router
from app.twin.router import router as twin_router
from app.users.router import router as users_router
from app.voice.router import router as voice_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth_router)
api_router.include_router(courses_router)
api_router.include_router(health_router)
api_router.include_router(users_router)
api_router.include_router(tutor_router)
api_router.include_router(voice_router)
api_router.include_router(quizzes_router)
api_router.include_router(progress_router)
api_router.include_router(assignments_router)
api_router.include_router(twin_router)
