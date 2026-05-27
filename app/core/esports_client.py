import httpx
from datetime import datetime, timezone, timedelta

ESPORTS_API_KEY = "0TvQnueqKa5mxJntVWt0w4LpLfEkrV1Ta8rQBb9Z"
ESPORTS_BASE = "https://esports-api.lolesports.com/persisted/gw"
LIVESTATS_BASE = "https://feed.lolesports.com/livestats/v1"

LEAGUES: dict[str, str] = {
    "LCS":          "98767991299243165",
    "LEC":          "98767991302996019",
    "LCK":          "98767991310872058",
    "LPL":          "98767991314006698",
    "TCL":          "98767991355908944",
    "LFL":          "105266091639104326",
    "LCK CL":       "98767991332355509",
    "Prime League": "105266094998946936",
    "LES":          "105266091542088696",
    "LCP":          "104366947889790212",
    "CBLoL":        "98767991332355510",
}

ROLE_ORDER: dict[str, int] = {
    "top": 0, "jungle": 1, "jng": 1, "mid": 2, "middle": 2,
    "bot": 3, "adc": 3, "bottom": 3, "support": 4, "utility": 4, "sup": 4,
}


async def _get(url: str, params: dict | None = None) -> dict:
    headers = {"x-api-key": ESPORTS_API_KEY}
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.get(url, headers=headers, params=params or {})
    response.raise_for_status()
    return response.json()


async def _get_window(game_id: str, starting_time: str | None = None) -> dict:
    params = {"startingTime": starting_time} if starting_time else {}
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(f"{LIVESTATS_BASE}/window/{game_id}", params=params)
    r.raise_for_status()
    return r.json()


def _calc_game_end_time(vods: list[dict]) -> str | None:
    """Return ISO timestamp ~2 min before game end, calculated from VOD timing."""
    for vod in vods:
        first_frame = vod.get("firstFrameTime")
        end_millis = vod.get("endMillis")
        if first_frame and end_millis is not None:
            try:
                dt = datetime.fromisoformat(first_frame.replace("Z", "+00:00"))
                game_end = dt + timedelta(milliseconds=end_millis) - timedelta(minutes=2)
                return game_end.strftime("%Y-%m-%dT%H:%M:%SZ")
            except Exception:
                continue
    return None


def _sort_players(players: list[dict]) -> list[dict]:
    return sorted(players, key=lambda p: ROLE_ORDER.get(p.get("role", "").lower(), 5))


def _aggregate_players(games: list[dict]) -> list[dict]:
    team_map: dict[str, dict] = {}
    for g in games:
        for team in g.get("teams", []):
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


async def _get_game_stats(game_id: str, vods: list[dict], teams_by_id: dict) -> dict:
    """Fetch player names/champions from metadata and final KDA from last frame."""
    # First call: get gameMetadata (player names, champions, roles)
    window = await _get_window(game_id)
    metadata = window.get("gameMetadata", {})

    # Build participantId → player info map
    participant_info: dict[int, dict] = {}
    blue_team_id = metadata.get("blueTeamMetadata", {}).get("esportsTeamId", "")
    red_team_id = metadata.get("redTeamMetadata", {}).get("esportsTeamId", "")

    for side_key, team_id in (("blueTeamMetadata", blue_team_id), ("redTeamMetadata", red_team_id)):
        for p in metadata.get(side_key, {}).get("participantMetadata", []):
            participant_info[p["participantId"]] = {
                "name": p.get("summonerName", ""),
                "champion": p.get("championId", ""),
                "role": p.get("role", "").lower(),
                "team_id": team_id,
                "kills": 0, "deaths": 0, "assists": 0,
            }

    # Second call: get final frame KDA using end-of-game timestamp
    end_time = _calc_game_end_time(vods)
    if end_time:
        try:
            final_window = await _get_window(game_id, end_time)
            frames = final_window.get("frames", [])
        except Exception:
            frames = window.get("frames", [])
    else:
        frames = window.get("frames", [])

    # Use last frame for KDA
    if frames:
        last_frame = frames[-1]
        for side in ("blueTeam", "redTeam"):
            for p in last_frame.get(side, {}).get("participants", []):
                pid = p["participantId"]
                if pid in participant_info:
                    participant_info[pid]["kills"] = p.get("kills", 0)
                    participant_info[pid]["deaths"] = p.get("deaths", 0)
                    participant_info[pid]["assists"] = p.get("assists", 0)

    # Group into teams
    team_players: dict[str, list] = {blue_team_id: [], red_team_id: []}
    for p in participant_info.values():
        tid = p.pop("team_id")
        if tid in team_players:
            team_players[tid].append(p)

    teams_out = []
    for team_id, players in team_players.items():
        info = teams_by_id.get(team_id, {"name": team_id, "code": "???"})
        teams_out.append({
            "name": info["name"],
            "code": info["code"],
            "side": "blue" if team_id == blue_team_id else "red",
            "win": False,
            "players": _sort_players(players),
        })

    return teams_out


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
                    "event_id": match.get("id", ""),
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


async def get_box_score(event_id: str) -> dict:
    event_data = await _get(f"{ESPORTS_BASE}/getEventDetails", {"hl": "en-US", "id": event_id})
    event = event_data["data"]["event"]
    match = event["match"]
    best_of: int = match.get("strategy", {}).get("count", 1)
    teams_by_id = {t["id"]: {"name": t["name"], "code": t["code"]} for t in match.get("teams", [])}

    games_out = []
    for game in sorted(match.get("games", []), key=lambda g: g.get("number", 0)):
        number = game.get("number", 0)
        state = game.get("state", "unstarted")

        if state != "completed":
            games_out.append({"number": number, "state": state, "teams": []})
            continue

        try:
            teams_out = await _get_game_stats(game["id"], game.get("vods", []), teams_by_id)
            games_out.append({"number": number, "state": "completed", "teams": teams_out})
        except Exception as e:
            games_out.append({"number": number, "state": "completed", "teams": [], "error": str(e)})

    completed = [g for g in games_out if g["state"] == "completed" and g.get("teams")]
    combined: dict[str, list] = {}
    if best_of >= 3 and len(completed) >= 2:
        combined["maps_1_2"] = _aggregate_players(completed[:2])
    if best_of >= 5 and len(completed) >= 3:
        combined["maps_1_3"] = _aggregate_players(completed[:3])

    return {"event_id": event_id, "best_of": best_of, "games": games_out, "combined": combined}
