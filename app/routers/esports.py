from fastapi import APIRouter, HTTPException
from app.core.esports_client import get_today_matches, get_box_score

router = APIRouter()


@router.get("/schedule/today")
async def today_schedule():
    return {"matches": await get_today_matches()}



@router.get("/event/{event_id}/boxscore")
async def event_boxscore(event_id: str):
    try:
        return await get_box_score(event_id)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to fetch box score: {e}")
