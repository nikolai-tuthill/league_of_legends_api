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
    # LES = LVP SuperLiga (Liga Española) — verify this ID on Render if extra matches appear
    "LES":          "105266091542088696",
    "LCP":          "104366947889790212",
    "CBLoL":        "98767991332355510",
}

ROLE_ORDER: dict[str, int] = {
    "top": 0, "jungle": 1, "mid": 2, "middle": 2,
    "bot": 3, "adc": 3, "bottom": 3, "support": 4, "utility": 4,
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
                strategy = match.get("strategy", {})
                results.append({
                    "event_id": event.get("id", ""),
                    "league": league_name,
                    "start_time": start,
                    "state": event.get("state", "unstarted"),
                    "best_of": strategy.get("count", 1),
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


def _sort_players(players: list[dict]) -> list[dict]:
    return sorted(players, key=lambda p: ROLE_ORDER.get(p.get("role", "").lower(), 5))


def _aggregate_players(games: list[dict]) -> list[dict]:
    """Sum KDA for each player across a list of game team dicts."""
    team_map: dict[str, dict] = {}
    for game in games:
        for team in game.get("teams", []):
            code = team["code"]
            if code not in team_map:
                team_map[code] = {"name": team["name"], "code": code, "win": False, "players": {}}
            for p in team.get("players", []):
                key = p["name"]
                if key not in team_map[code]["players"]:
                    team_map[code]["players"][key] = {
                        "name": p["name"], "champion": p["champion"],
                        "role": p["role"], "kills": 0, "deaths": 0, "assists": 0,
                    }
                team_map[code]["players"][key]["kills"] += p["kills"]
                team_map[code]["players"][key]["deaths"] += p["deaths"]
                team_map[code]["players"][key]["assists"] += p["assists"]

    result = []
    for team in team_map.values():
        players = _sort_players(list(team["players"].values()))
        result.append({"name": team["name"], "code": team["code"], "win": False, "players": players})
    return result


async def get_box_score(event_id: str) -> dict:
    event_data = await _get(f"{ESPORTS_BASE}/getEventDetails", {"hl": "en-US", "id": event_id})
    event = event_data["data"]["event"]
    match = event["match"]
    best_of: int = match.get("strategy", {}).get("count", 1)
    teams_by_id = {t["id"]: {"name": t["name"], "code": t["code"]} for t in match.get("teams", [])}

    games_out = []
    for game in sorted(match.get("games", []), key=lambda g: g.get("number", 0)):
        if game.get("state") != "completed":
            games_out.append({"number": game.get("number", 0), "state": game.get("state", ""), "teams": []})
            continue

        game_data = await _get(f"{ESPORTS_BASE}/getGames", {"hl": "en-US", "id": game["id"]})
        detail = game_data["data"]["games"][0]

        teams_out = []
        for team in detail.get("teams", []):
            info = teams_by_id.get(team.get("id", ""), {})
            players = []
            for p in team.get("players", []):
                players.append({
                    "name": p.get("summonerName", p.get("name", "")),
                    "champion": p.get("championId", p.get("champion", "")),
                    "role": p.get("role", "").lower(),
                    "kills": p.get("kills", 0),
                    "deaths": p.get("deaths", 0),
                    "assists": p.get("assists", 0),
                })
            teams_out.append({
                "name": info.get("name", team.get("name", "")),
                "code": info.get("code", team.get("code", "")),
                "side": team.get("side", ""),
                "win": team.get("result", {}).get("outcome", "") == "win",
                "players": _sort_players(players),
            })

        games_out.append({"number": game.get("number", 0), "state": "completed", "teams": teams_out})

    completed = [g for g in games_out if g["state"] == "completed"]
    combined: dict[str, list] = {}
    if best_of >= 3 and len(completed) >= 2:
        combined["maps_1_2"] = _aggregate_players(completed[:2])
    if best_of >= 5 and len(completed) >= 3:
        combined["maps_1_3"] = _aggregate_players(completed[:3])

    return {"event_id": event_id, "best_of": best_of, "games": games_out, "combined": combined}
