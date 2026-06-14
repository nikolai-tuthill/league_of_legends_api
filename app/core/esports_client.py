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


def _sort_players(players: list[dict]) -> list[dict]:
    return sorted(players, key=lambda p: ROLE_ORDER.get(p.get("role", "").lower(), 5))


def _aggregate_players(games: list[dict]) -> list[dict]:
    """Sum KDA across games; collect all champions played per player."""
    team_map: dict[str, dict] = {}
    for g in games:
        for team in g.get("teams", []):
            code = team["code"]
            if code not in team_map:
                team_map[code] = {"name": team["name"], "code": code, "win": None, "players": {}}
            for p in team.get("players", []):
                key = p["name"]
                if key not in team_map[code]["players"]:
                    team_map[code]["players"][key] = {
                        "name": p["name"],
                        "champion": p["champion"],
                        "champions": [],
                        "role": p["role"],
                        "kills": 0, "deaths": 0, "assists": 0,
                    }
                entry = team_map[code]["players"][key]
                champ = p.get("champion", "")
                if champ and champ not in entry["champions"]:
                    entry["champions"].append(champ)
                entry["kills"] += p["kills"]
                entry["deaths"] += p["deaths"]
                entry["assists"] += p["assists"]

    result = []
    for team in team_map.values():
        players = _sort_players(list(team["players"].values()))
        result.append({"name": team["name"], "code": team["code"], "win": None, "players": players})
    return result


async def _get_game_stats(game_id: str, teams_by_id: dict, is_live: bool = False) -> list[dict]:
    """
    Fetch player stats from the livestats window endpoint.
    For live games: use latest frames (no startingTime).
    For completed games: seek 90 min past first frame to retrieve final stats.
    """
    window = await _get_window(game_id)
    metadata = window.get("gameMetadata", {})

    blue_team_id = metadata.get("blueTeamMetadata", {}).get("esportsTeamId", "")
    red_team_id = metadata.get("redTeamMetadata", {}).get("esportsTeamId", "")

    participant_info: dict[int, dict] = {}
    for side_key, team_id in (("blueTeamMetadata", blue_team_id), ("redTeamMetadata", red_team_id)):
        for p in metadata.get(side_key, {}).get("participantMetadata", []):
            participant_info[p["participantId"]] = {
                "name": p.get("summonerName", ""),
                "champion": p.get("championId", ""),
                "champions": [p.get("championId", "")] if p.get("championId") else [],
                "role": p.get("role", "").lower(),
                "team_id": team_id,
                "kills": 0, "deaths": 0, "assists": 0,
            }

    frames = window.get("frames", [])

    if is_live:
        # Latest frames are already the current game state
        final_frames = frames
    else:
        # Seek 90 min past first frame — lands after any possible game length,
        # causing the API to return the last available frames (final game state).
        final_frames = frames
        if frames:
            first_ts = frames[0].get("rfc460Timestamp", "")
            if first_ts:
                try:
                    dt = datetime.fromisoformat(first_ts.replace("Z", "+00:00"))
                    end_time = (dt + timedelta(minutes=90)).strftime("%Y-%m-%dT%H:%M:%SZ")
                    final_window = await _get_window(game_id, end_time)
                    if final_window.get("frames"):
                        final_frames = final_window["frames"]
                except Exception:
                    pass

    blue_won = False
    if final_frames:
        last = final_frames[-1]
        blue_kills = last.get("blueTeam", {}).get("totalKills", 0)
        red_kills = last.get("redTeam", {}).get("totalKills", 0)
        blue_won = blue_kills > red_kills

        for side in ("blueTeam", "redTeam"):
            for p in last.get(side, {}).get("participants", []):
                pid = p["participantId"]
                if pid in participant_info:
                    participant_info[pid]["kills"] = p.get("kills", 0)
                    participant_info[pid]["deaths"] = p.get("deaths", 0)
                    participant_info[pid]["assists"] = p.get("assists", 0)

    team_players: dict[str, list] = {blue_team_id: [], red_team_id: []}
    for p in participant_info.values():
        tid = p.pop("team_id")
        if tid in team_players:
            team_players[tid].append(p)

    teams_out = []
    for team_id, players in team_players.items():
        info = teams_by_id.get(team_id, {"name": team_id, "code": "???"})
        is_blue = team_id == blue_team_id
        teams_out.append({
            "name": info["name"],
            "code": info["code"],
            "side": "blue" if is_blue else "red",
            "win": blue_won if is_blue else not blue_won,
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
            today_events = [
                e for e in events
                if e.get("startTime", "").startswith(today) and len(e.get("match", {}).get("teams", [])) >= 2
            ]
            league_has_live = any(e.get("state") == "inProgress" for e in today_events)
            now = datetime.now(timezone.utc)
            for event in today_events:
                start = event.get("startTime", "")
                match = event.get("match", {})
                teams = match.get("teams", [])
                strategy = match.get("strategy", {})
                state = event.get("state", "unstarted")
                if state == "unstarted" and not league_has_live and start:
                    try:
                        start_dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
                        if now >= start_dt + timedelta(minutes=5):
                            state = "inProgress"
                    except ValueError:
                        pass
                results.append({
                    "event_id": match.get("id", ""),
                    "league": league_name,
                    "start_time": start,
                    "state": state,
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

        if state not in ("completed", "inProgress"):
            games_out.append({"number": number, "state": state, "teams": []})
            continue

        try:
            is_live = state == "inProgress"
            teams_out = await _get_game_stats(game["id"], teams_by_id, is_live=is_live)
            games_out.append({"number": number, "state": state, "teams": teams_out, "live": is_live})
        except Exception as e:
            games_out.append({"number": number, "state": state, "teams": [], "error": str(e)})

    completed = [g for g in games_out if g["state"] == "completed" and g.get("teams")]
    combined: dict[str, list] = {}
    if best_of >= 3 and len(completed) >= 2:
        combined["maps_1_2"] = _aggregate_players(completed[:2])
    if best_of >= 5 and len(completed) >= 3:
        combined["maps_1_3"] = _aggregate_players(completed[:3])

    match_live = any(g.get("live") for g in games_out)
    return {
        "event_id": event_id,
        "best_of": best_of,
        "live": match_live,
        "games": games_out,
        "combined": combined,
    }
