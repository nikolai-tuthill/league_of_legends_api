from fastapi import APIRouter, HTTPException
from app.core.esports_client import get_today_matches, get_box_score, _get, ESPORTS_BASE

router = APIRouter()


@router.get("/schedule/today")
async def today_schedule():
    return {"matches": await get_today_matches()}



@router.get("/debug/game-raw/{game_id}")
async def debug_game_raw(game_id: str):
    """Returns raw getGames response to inspect player/stat field names."""
    try:
        return await _get(f"{ESPORTS_BASE}/getGames", {"hl": "en-US", "id": game_id})
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.get("/debug/event-raw/{event_id}")
async def debug_event_raw(event_id: str):
    """Returns raw getEventDetails structure to inspect game/player field names."""
    try:
        return await _get(f"{ESPORTS_BASE}/getEventDetails", {"hl": "en-US", "id": event_id})
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.get("/event/{event_id}/boxscore")
async def event_boxscore(event_id: str):
    try:
        return await get_box_score(event_id)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to fetch box score: {e}")
