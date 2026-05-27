from fastapi import APIRouter
from app.core.esports_client import get_today_matches

router = APIRouter()


@router.get("/schedule/today")
async def today_schedule():
    return {"matches": await get_today_matches()}
