import httpx
from datetime import datetime, timezone

ESPORTS_API_KEY = "0TvQnueqKa5mxJntVWt0w4LpLfEkrV1Ta8rQBb9Z"
ESPORTS_BASE = "https://esports-api.lolesports.com/persisted/gw"

LEAGUES: dict[str, str] = {
    "LCS":          "98767991299243165",
    "LEC":          "98767991302996019",
    "LCK":          "98767991310872058",
    "LPL":          "98767991314006698",
    "TCL":          "98767991355908944",
    "LFL":          "105266091639104326",
    "LCK CL":       "98767991332355509",
    "Prime League": "105266094998946936",
    "LES":          "105266098308571975",
    "LCP":          "104366947889790212",
    "CBLoL":        "98767991332355510",
}


async def _get(url: str, params: dict | None = None) -> dict:
    headers = {"x-api-key": ESPORTS_API_KEY}
    async with httpx.AsyncClient() as client:
        response = await client.get(url, headers=headers, params=params or {})
    response.raise_for_status()
    return response.json()


async def get_today_matches() -> list[dict]:
    today = datetime.now(timezone.utc).date().isoformat()
    results = []

    for league_name, league_id in LEAGUES.items():
        try:
            data = await _get(f"{ESPORTS_BASE}/getSchedule", {"hl": "en-US", "leagueId": league_id})
            events = data.get("data", {}).get("schedule", {}).get("events", [])
            for event in events:
                start = event.get("startTime", "")
                if not start.startswith(today):
                    continue
                match = event.get("match", {})
                teams = match.get("teams", [])
                if len(teams) < 2:
                    continue
                results.append({
                    "league": league_name,
                    "start_time": start,
                    "state": event.get("state", "unstarted"),
                    "team_a": {
                        "name": teams[0].get("name", ""),
                        "code": teams[0].get("code", ""),
                        "wins": teams[0].get("result", {}).get("gameWins", 0),
                    },
                    "team_b": {
                        "name": teams[1].get("name", ""),
                        "code": teams[1].get("code", ""),
                        "wins": teams[1].get("result", {}).get("gameWins", 0),
                    },
                })
        except Exception:
            continue

    results.sort(key=lambda x: x["start_time"])
    return results
