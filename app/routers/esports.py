import asyncio
from datetime import datetime, timedelta

import httpx
from fastapi import APIRouter, HTTPException
from app.core.esports_client import get_today_matches, get_box_score, _get, _get_window, ESPORTS_BASE

router = APIRouter()


@router.get("/schedule/today")
async def today_schedule():
    return {"matches": await get_today_matches()}


@router.get("/debug/boxscore-raw/{event_id}")
async def debug_boxscore_raw(event_id: str):
    try:
        event_data = await _get(f"{ESPORTS_BASE}/getEventDetails", {"hl": "en-US", "id": event_id})
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"getEventDetails failed: {e}")

    match = event_data["data"]["event"]["match"]
    games = sorted(match.get("games", []), key=lambda g: g.get("number", 0))
    results = []

    for game in games:
        entry: dict = {"number": game["number"], "id": game["id"], "state": game["state"]}

        # Initial window call (no startingTime)
        try:
            w = await _get_window(game["id"])
            frames = w.get("frames", [])
            first_ts = frames[0].get("rfc460Timestamp") if frames else None
            last = frames[-1] if frames else {}
            entry.update({
                "frame_count": len(frames),
                "first_ts": first_ts,
                "initial_blue_kills": last.get("blueTeam", {}).get("totalKills"),
                "initial_red_kills": last.get("redTeam", {}).get("totalKills"),
            })
        except httpx.HTTPStatusError as e:
            entry["initial_error"] = f"HTTP {e.response.status_code}"
            results.append(entry)
            await asyncio.sleep(0.5)
            continue
        except Exception as e:
            entry["initial_error"] = str(e)
            results.append(entry)
            await asyncio.sleep(0.5)
            continue

        # Seek window call (+90 min)
        if first_ts:
            try:
                dt = datetime.fromisoformat(first_ts.replace("Z", "+00:00"))
                seek_ts = (dt + timedelta(minutes=90)).strftime("%Y-%m-%dT%H:%M:%SZ")
                entry["seek_ts"] = seek_ts
                w2 = await _get_window(game["id"], seek_ts)
                frames2 = w2.get("frames", [])
                last2 = frames2[-1] if frames2 else {}
                entry.update({
                    "seek_frame_count": len(frames2),
                    "seek_last_ts": last2.get("rfc460Timestamp"),
                    "seek_blue_kills": last2.get("blueTeam", {}).get("totalKills"),
                    "seek_red_kills": last2.get("redTeam", {}).get("totalKills"),
                })
            except httpx.HTTPStatusError as e:
                entry["seek_error"] = f"HTTP {e.response.status_code}"
            except Exception as e:
                entry["seek_error"] = str(e)

        results.append(entry)
        await asyncio.sleep(0.5)

    return {"event_id": event_id, "games": results}


@router.get("/event/{event_id}/boxscore")
async def event_boxscore(event_id: str):
    try:
        return await get_box_score(event_id)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to fetch box score: {e}")
