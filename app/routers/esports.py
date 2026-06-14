from fastapi import APIRouter, HTTPException
from app.core.esports_client import get_today_matches, get_box_score, debug_event, debug_schedule, debug_league_schedule

router = APIRouter()


@router.get("/schedule/today")
async def today_schedule():
    return {"matches": await get_today_matches()}


@router.get("/debug/schedule")
async def debug_schedule_endpoint():
    return await debug_schedule()


@router.get("/debug/league/{league_id}/schedule")
async def debug_league_schedule_endpoint(league_id: str):
    return await debug_league_schedule(league_id)


@router.get("/debug/event/{event_id}")
async def debug_event_endpoint(event_id: str):
    return await debug_event(event_id)


@router.get("/event/{event_id}/boxscore")
async def event_boxscore(event_id: str):
    try:
        return await get_box_score(event_id)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to fetch box score: {e}")
