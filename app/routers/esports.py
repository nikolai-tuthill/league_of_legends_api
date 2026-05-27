from fastapi import APIRouter, HTTPException
from app.core.esports_client import get_today_matches, get_box_score, _get, _get_window, ESPORTS_BASE

router = APIRouter()


@router.get("/schedule/today")
async def today_schedule():
    return {"matches": await get_today_matches()}


@router.get("/debug/boxscore-raw/{event_id}")
async def debug_boxscore_raw(event_id: str):
    """Shows raw window responses and errors for each game in a match."""
    import asyncio
    event_data = await _get(f"{ESPORTS_BASE}/getEventDetails", {"hl": "en-US", "id": event_id})
    match = event_data["data"]["event"]["match"]
    games = sorted(match.get("games", []), key=lambda g: g.get("number", 0))

    results = []
    for game in games:
        entry = {"number": game["number"], "id": game["id"], "state": game["state"]}
        try:
            w = await _get_window(game["id"])
            frames = w.get("frames", [])
            first_ts = frames[0].get("rfc460Timestamp") if frames else None
            last_frame = frames[-1] if frames else {}
            entry["first_ts"] = first_ts
            entry["frame_count"] = len(frames)
            entry["last_frame_blue_kills"] = last_frame.get("blueTeam", {}).get("totalKills")
            entry["last_frame_red_kills"] = last_frame.get("redTeam", {}).get("totalKills")

            if first_ts:
                from datetime import datetime, timedelta
                dt = datetime.fromisoformat(first_ts.replace("Z", "+00:00"))
                seek_ts = (dt + timedelta(minutes=90)).strftime("%Y-%m-%dT%H:%M:%SZ")
                entry["seek_ts"] = seek_ts
                try:
                    w2 = await _get_window(game["id"], seek_ts)
                    frames2 = w2.get("frames", [])
                    last2 = frames2[-1] if frames2 else {}
                    entry["seek_frame_count"] = len(frames2)
                    entry["seek_last_blue_kills"] = last2.get("blueTeam", {}).get("totalKills")
                    entry["seek_last_red_kills"] = last2.get("redTeam", {}).get("totalKills")
                    entry["seek_last_ts"] = last2.get("rfc460Timestamp")
                except Exception as e2:
                    entry["seek_error"] = str(e2)
        except Exception as e:
            entry["window_error"] = str(e)
        results.append(entry)
        await asyncio.sleep(0.3)

    return {"event_id": event_id, "games": results}


@router.get("/event/{event_id}/boxscore")
async def event_boxscore(event_id: str):
    try:
        return await get_box_score(event_id)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to fetch box score: {e}")
