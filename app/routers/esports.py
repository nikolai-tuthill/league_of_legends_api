from fastapi import APIRouter, HTTPException
from app.core.esports_client import get_today_matches, get_box_score, _get, ESPORTS_BASE

router = APIRouter()


@router.get("/schedule/today")
async def today_schedule():
    return {"matches": await get_today_matches()}


@router.get("/debug/schedule-raw")
async def debug_schedule_raw():
    """Returns raw schedule event structure so we can identify field names."""
    try:
        data = await _get(f"{ESPORTS_BASE}/getSchedule", {"hl": "en-US", "leagueId": "98767991310872058"})
        events = data.get("data", {}).get("schedule", {}).get("events", [])
        return {"first_event": events[0] if events else None, "total": len(events)}
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.get("/event/{event_id}/boxscore")
async def event_boxscore(event_id: str):
    try:
        return await get_box_score(event_id)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to fetch box score: {e}")
