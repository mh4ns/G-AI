from fastapi import APIRouter

from app.api.v1.endpoints import auth, body, mind, nutrition, prediction, quiz, store, today, workout

api_router = APIRouter()

api_router.include_router(auth.router)
api_router.include_router(quiz.router)
api_router.include_router(today.router)
api_router.include_router(nutrition.router)
api_router.include_router(body.router)
api_router.include_router(mind.router)
api_router.include_router(prediction.router)
api_router.include_router(store.router)
api_router.include_router(workout.router)
