import asyncio
import httpx
from datetime import datetime, timezone, timedelta

ESPORTS_API_KEY = "0TvQnueqKa5mxJntVWt0w4LpLfEkrV1Ta8rQBb9Z"
ESPORTS_BASE = "https://esports-api.lolesports.com/persisted/gw"
LIVESTATS_BASE = "https://feed.lolesports.com/livestats/v1"

# Cache the working lookback offset (seconds) per game_id. The feed delay is
# consistent within a game, so reusing the last successful offset avoids the
# 4-candidate sweep on every poll.
_live_lookback_cache: dict[str, int] = {}

# Schedule cache: avoid re-fetching all league schedules on every 30s page load.
# TTL of 25s means the cache is always fresh by the next browser refresh cycle.
_schedule_cache: dict[str, object] = {"result": None, "expires": 0.0}
_schedule_lock = asyncio.Lock()

# Box-score cache: prevents concurrent probes for the same event (e.g. multiple
# browser tabs) from each firing independent Riot API sweeps.
# Live games use a short TTL (5s) to stay current; completed series use 60s.
# The TTL is intentionally longer than the 2s poll interval so a slow fetch
# (which can take 3-5s) has time to complete and be served from cache.
_boxscore_cache: dict[str, dict] = {}  # event_id -> {"result": ..., "expires": float}
# Per-event locks: if a fetch is already in flight, subsequent requests wait
# for it rather than starting their own independent Riot API sweep.
_boxscore_locks: dict[str, asyncio.Lock] = {}

# Best live frames seen per game: keyed by game_id, stores the frames with the
# highest total kills observed during live polling. Used as a floor in anchor
# seeks so a post-game seek against an expiring feed can't return worse data
# than what we captured while the game was live.
_best_frames_seen: dict[str, list] = {}  # game_id -> frames

LEAGUES: dict[str, str] = {
    "LCS":             "98767991299243165",
    "LEC":             "98767991302996019",
    "LCK":             "98767991310872058",
    "LPL":             "98767991314006698",
    "TCL":             "98767991343597634",
    "LFL":             "105266103462388553",
    "LCK Challengers": "98767991335774713",
    "Prime League":    "105266091639104326",
    "LES":             "105266074488398661",
    "LCP":             "113476371197627891",
    "CBLoL":           "98767991332355509",
    "EMEA Masters":    "100695891328981122",
    "First Stand":     "113464388705111224",
    "MSI":             "98767991325878492",
    "Worlds":          "98767975604431411",
    "Esports World Cup": "116838530616006090",
    "WSCI":            "",
    "Demacia Cup":     "",
}

ROLE_ORDER: dict[str, int] = {
    "top": 0, "jungle": 1, "jng": 1, "mid": 2, "middle": 2,
    "bot": 3, "adc": 3, "bottom": 3, "support": 4, "utility": 4, "sup": 4,
}


async def _get(url: str, params: dict | None = None) -> dict:
    headers = {"x-api-key": ESPORTS_API_KEY}
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.get(url, headers=headers, params=params or {})
            if response.status_code in (429, 500, 502, 503, 504):
                await asyncio.sleep(2 ** attempt)
                continue
            response.raise_for_status()
            return response.json()
        except Exception as e:
            last_exc = e
            if attempt < 2:
                await asyncio.sleep(2 ** attempt)
    raise last_exc or RuntimeError("request failed")


async def _get_window(
    game_id: str,
    starting_time: str | None = None,
    fast_fail_on_400: bool = False,
) -> dict:
    params = {"startingTime": starting_time} if starting_time else {}
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.get(f"{LIVESTATS_BASE}/window/{game_id}", params=params)
            if r.status_code in (429, 500, 502, 503, 504):
                await asyncio.sleep(2 ** attempt)
                continue
            # 400 from the livestats feed means the requested timestamp is past
            # the game's end. When fast_fail_on_400 is set (anchor seeks only),
            # don't retry — the result is definitive. For live lookbacks the 400
            # may be transient, so fall through and retry normally.
            if r.status_code == 400 and fast_fail_on_400:
                raise httpx.HTTPStatusError("400", request=r.request, response=r)
            r.raise_for_status()
            return r.json()
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 400 and fast_fail_on_400:
                raise
            last_exc = e
            if attempt < 2:
                await asyncio.sleep(2 ** attempt)
        except Exception as e:
            last_exc = e
            if attempt < 2:
                await asyncio.sleep(2 ** attempt)
    raise last_exc or RuntimeError("request failed")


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


async def _get_game_stats(game_id: str, teams_by_id: dict, is_live: bool = False,
                          ref_ts: str | None = None,
                          skip_now_lookbacks: bool = False) -> tuple[list[dict], str, str]:
    """
    Fetch player stats from the livestats window endpoint.
    For live games: use latest frames (no startingTime).
    For completed games: seek forward from a reference timestamp, trying multiple
    offsets (35, 25, 45 min) and taking the first result with totalKills > 0.
    ref_ts is used as the seek anchor; it comes from the first frame of the initial
    window call when available, or from an estimated game-start time as fallback.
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
    game_start_ts = frames[0].get("rfc460Timestamp", "") if frames else ""

    anchor_found_frames = False
    if is_live:
        # The no-startingTime call returns beginning-of-game frames, not the latest.
        # The feed has a ~2-3 min delay, so try progressively larger lookbacks until
        # we get non-empty frames; fall back to the initial frames as a last resort.
        final_frames = frames
        now = datetime.now(timezone.utc)
        now_rounded = now.replace(second=(now.second // 10) * 10, microsecond=0)
        found_live_frames = False
        cached_offset = _live_lookback_cache.get(game_id)
        sweep = [90, 150, 240, 360, 480, 600, 720, 900]
        candidates = ([cached_offset] + sweep) if cached_offset is not None else sweep
        for lookback_sec in candidates:
            try:
                recent_ts = now_rounded - timedelta(seconds=lookback_sec)
                recent_window = await _get_window(
                    game_id, recent_ts.strftime("%Y-%m-%dT%H:%M:%SZ")
                )
                recent_frames = recent_window.get("frames", [])
                if recent_frames:
                    # Dead-game detection: for a live game the feed returns frames
                    # starting at or after the requested time, so last_dt >= recent_ts.
                    # For a dead game the feed always returns its final frames regardless
                    # of startingTime, so last_dt will be far before recent_ts.
                    # Comparing against recent_ts (not now) is correct — comparing
                    # against now falsely fires for longer lookback offsets (e.g. 360s)
                    # when the API returns a partial window with fewer frames.
                    last_frame_ts = recent_frames[-1].get("rfc460Timestamp", "")
                    if last_frame_ts:
                        try:
                            last_dt = datetime.fromisoformat(last_frame_ts.replace("Z", "+00:00"))
                            if (recent_ts - last_dt).total_seconds() > 1800:
                                final_frames = recent_frames
                                anchor_found_frames = True  # triggers finished detection
                                break
                        except Exception:
                            pass
                    final_frames = recent_frames
                    found_live_frames = True
                    _live_lookback_cache[game_id] = lookback_sec
                    # Persist the best frames we've seen so anchor seeks after
                    # game end have a floor that beats feed wrap-around data.
                    last_live = recent_frames[-1]
                    live_kills = (
                        last_live.get("blueTeam", {}).get("totalKills", 0)
                        + last_live.get("redTeam", {}).get("totalKills", 0)
                    )
                    prev_best = _best_frames_seen.get(game_id)
                    if prev_best:
                        prev_last = prev_best[-1]
                        prev_kills = (
                            prev_last.get("blueTeam", {}).get("totalKills", 0)
                            + prev_last.get("redTeam", {}).get("totalKills", 0)
                        )
                    else:
                        prev_kills = -1
                    if live_kills > prev_kills:
                        _best_frames_seen[game_id] = recent_frames
                    break
            except Exception:
                continue

        if not found_live_frames:
            # Stale cache offset may have caused the miss — clear it so the
            # next poll does a clean sweep rather than retrying a bad offset.
            _live_lookback_cache.pop(game_id, None)

        # All now-based lookbacks returned empty: the game likely ended long ago but
        # getEventDetails still reports state=inProgress. Fall back to anchor-based
        # seeking. If historical frames with kills are found, treat the game as
        # finished — the feed only stops serving data when a game ends, so empty
        # recent lookbacks + accessible historical data is a reliable end signal
        # even when gameState never transitions to "finished" (Riot data pipeline bug).
        anchor_found_frames = False
        if not found_live_frames:
            anchor = frames[0].get("rfc460Timestamp", "") if frames else (ref_ts or "")
            if anchor:
                try:
                    dt = datetime.fromisoformat(anchor.replace("Z", "+00:00"))
                    dt = dt.replace(second=(dt.second // 10) * 10, microsecond=0)
                    # Try all offsets and keep the one with the most kills —
                    # the highest kill count corresponds to the latest real
                    # game data. "First non-zero" undershoots when the feed
                    # returns start-of-game wrap-around frames (0 kills) at
                    # offsets past game end, causing a smaller offset with
                    # mid-game data to win incorrectly.
                    best_seek_kills = -1
                    best_seek_gold = -1
                    best_seek_finished = False
                    feed_frozen = False  # identical kills+gold at two offsets = feed stopped
                    for offset_min in [70, 65, 60, 59, 58, 57, 56, 55, 54, 53, 52, 51, 50, 49, 48, 47, 46, 45, 44, 43, 42, 41, 40, 39, 38, 37, 36, 35, 34, 33, 32, 31, 30, 29, 28, 27, 26, 25, 22, 20]:
                        try:
                            end_time = (dt + timedelta(minutes=offset_min)).strftime("%Y-%m-%dT%H:%M:%SZ")
                            seek_window = await _get_window(game_id, end_time, fast_fail_on_400=True)
                            seek_frames = seek_window.get("frames", [])
                            if not seek_frames:
                                continue
                            last_seek = seek_frames[-1]
                            total_kills = (
                                last_seek.get("blueTeam", {}).get("totalKills", 0)
                                + last_seek.get("redTeam", {}).get("totalKills", 0)
                            )
                            total_gold = (
                                last_seek.get("blueTeam", {}).get("totalGold", 0)
                                + last_seek.get("redTeam", {}).get("totalGold", 0)
                            )
                            if total_kills > best_seek_kills:
                                best_seek_kills = total_kills
                                best_seek_gold = total_gold
                                best_seek_finished = last_seek.get("gameState", "") == "finished"
                                final_frames = seek_frames
                            elif (total_kills == best_seek_kills and
                                  total_gold == best_seek_gold and
                                  total_kills > 0):
                                # Same kills AND gold at two different offsets:
                                # gold changes every second in LoL so this can
                                # only happen when the feed froze at game end.
                                feed_frozen = True
                        except Exception:
                            continue
                    # Use best frames seen during live polling as a floor —
                    # they were captured before the feed expired so they
                    # always beat wrap-around or mid-game seek results.
                    cached_best = _best_frames_seen.get(game_id)
                    if cached_best:
                        cached_last = cached_best[-1]
                        cached_kills = (
                            cached_last.get("blueTeam", {}).get("totalKills", 0)
                            + cached_last.get("redTeam", {}).get("totalKills", 0)
                        )
                        if cached_kills > best_seek_kills:
                            best_seek_kills = cached_kills
                            best_seek_gold = (
                                cached_last.get("blueTeam", {}).get("totalGold", 0)
                                + cached_last.get("redTeam", {}).get("totalGold", 0)
                            )
                            best_seek_finished = cached_last.get("gameState", "") == "finished"
                            final_frames = cached_best
                    # Declare finished when: seek explicitly says "finished",
                    # OR the feed is frozen (identical kills+gold at two offsets
                    # with stuck in_game state — Riot pipeline bug).
                    if best_seek_kills > 0 and (best_seek_finished or feed_frozen):
                        anchor_found_frames = True
                except Exception:
                    pass

        # If all seeks returned empty but initial frames exist from 2+ hours ago,
        # Riot's feed has fully expired for this game. Any LoL game is over by
        # then — force anchor_found_frames so the game resolves as finished.
        if not anchor_found_frames and frames:
            first_ts = frames[0].get("rfc460Timestamp", "")
            if first_ts:
                try:
                    game_start_dt = datetime.fromisoformat(first_ts.replace("Z", "+00:00"))
                    elapsed = (datetime.now(timezone.utc) - game_start_dt).total_seconds()
                    if elapsed > 7200:
                        anchor_found_frames = True
                except Exception:
                    pass
    else:
        _live_lookback_cache.pop(game_id, None)
        final_frames = frames
        found_recent = False
        # When the caller knows this game is finished because its successor is live,
        # skip now-based lookbacks entirely. Those timestamps fall during the successor
        # game, and Riot's feed serves the active game's frames for any game ID in the
        # same series — so the lookbacks would return the wrong game's data.
        if not skip_now_lookbacks:
            # For recently completed games, try the same now-based lookbacks used for
            # live games first. This avoids a kill-count regression when the game state
            # flips to completed: the live feed was fetched at now-Ns and showed the
            # correct final state; repeating that lookup immediately after completion
            # returns the same frames. For older games all lookbacks return empty and
            # we fall through to the anchor-based seek.
            now = datetime.now(timezone.utc)
            now_rounded = now.replace(second=(now.second // 10) * 10, microsecond=0)
            for lookback_sec in [90, 150, 240, 360, 600, 900]:
                try:
                    recent_ts = now_rounded - timedelta(seconds=lookback_sec)
                    recent_window = await _get_window(
                        game_id, recent_ts.strftime("%Y-%m-%dT%H:%M:%SZ")
                    )
                    recent_frames = recent_window.get("frames", [])
                    if recent_frames:
                        last = recent_frames[-1]
                        total = (
                            last.get("blueTeam", {}).get("totalKills", 0)
                            + last.get("redTeam", {}).get("totalKills", 0)
                        )
                        if total > 0:
                            final_frames = recent_frames
                            found_recent = True
                        break  # First non-empty lookback is the most recent; stop here
                except Exception:
                    continue

        if not found_recent:
            # Anchor: prefer first-frame timestamp; fall back to caller-supplied estimate
            anchor = frames[0].get("rfc460Timestamp", "") if frames else (ref_ts or "")
            if anchor:
                try:
                    dt = datetime.fromisoformat(anchor.replace("Z", "+00:00"))
                    # Riot's livestats API requires startingTime rounded to 10s intervals.
                    dt = dt.replace(second=(dt.second // 10) * 10, microsecond=0)
                    # Try all offsets and keep the one with the most kills.
                    best_seek_kills = -1
                    for offset_min in [70, 65, 60, 59, 58, 57, 56, 55, 54, 53, 52, 51, 50, 49, 48, 47, 46, 45, 44, 43, 42, 41, 40, 39, 38, 37, 36, 35, 34, 33, 32, 31, 30, 29, 28, 27, 26, 25, 22, 20]:
                        try:
                            end_time = (dt + timedelta(minutes=offset_min)).strftime("%Y-%m-%dT%H:%M:%SZ")
                            seek_window = await _get_window(game_id, end_time, fast_fail_on_400=True)
                            seek_frames = seek_window.get("frames", [])
                            if not seek_frames:
                                continue
                            last_seek = seek_frames[-1]
                            total_kills = (
                                last_seek.get("blueTeam", {}).get("totalKills", 0)
                                + last_seek.get("redTeam", {}).get("totalKills", 0)
                            )
                            if total_kills > best_seek_kills:
                                best_seek_kills = total_kills
                                final_frames = seek_frames
                        except Exception:
                            continue
                except Exception:
                    pass

    blue_kills = 0
    red_kills = 0
    blue_inhibitors = 0
    red_inhibitors = 0
    blue_won = False
    actually_finished = False
    detected_game_state = ""
    if final_frames:
        last = final_frames[-1]
        blue_kills = last.get("blueTeam", {}).get("totalKills", 0)
        red_kills = last.get("redTeam", {}).get("totalKills", 0)
        blue_inhibitors = last.get("blueTeam", {}).get("inhibitors", 0)
        red_inhibitors = last.get("redTeam", {}).get("inhibitors", 0)
        # Inhibitors are the most reliable win signal: a team cannot destroy the
        # nexus without first destroying at least one inhibitor. If exactly one
        # side has inhibitors the winner is unambiguous regardless of kill count.
        # When both sides have equal inhibitors, towers are the next best signal
        # (winning team always pushes through more towers). Fall back to gold,
        # then kills as a last resort.
        if blue_inhibitors > 0 and red_inhibitors == 0:
            blue_won = True
        elif red_inhibitors > 0 and blue_inhibitors == 0:
            blue_won = False
        else:
            blue_towers = last.get("blueTeam", {}).get("towers", 0)
            red_towers = last.get("redTeam", {}).get("towers", 0)
            if blue_towers != red_towers:
                blue_won = blue_towers > red_towers
            else:
                blue_gold = last.get("blueTeam", {}).get("totalGold", 0)
                red_gold = last.get("redTeam", {}).get("totalGold", 0)
                blue_won = (blue_gold > red_gold) if blue_gold != red_gold else (blue_kills > red_kills)
        detected_game_state = last.get("gameState", "")
        # anchor_found_frames is only set in the is_live branch; treat it as finished
        # because the feed stops serving data after a game ends — empty recent lookbacks
        # plus accessible historical data is a reliable end signal even when Riot's
        # gameState field is stuck at "in_game" due to a data pipeline issue.
        actually_finished = detected_game_state == "finished" or (
            is_live and anchor_found_frames
        )
        if actually_finished:
            detected_game_state = "finished"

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

    # esportsTeamId in window metadata sometimes differs from team.id in getEventDetails.
    # If exactly one window ID is missing from teams_by_id and exactly one match team is
    # unaccounted for, they must be the same team — map them together.
    unmatched_window = set(team_players) - set(teams_by_id)
    unused_match = set(teams_by_id) - set(team_players)
    resolved_teams = dict(teams_by_id)
    if len(unmatched_window) == 1 and len(unused_match) == 1:
        resolved_teams[next(iter(unmatched_window))] = teams_by_id[next(iter(unused_match))]

    teams_out = []
    for team_id, players in team_players.items():
        info = resolved_teams.get(team_id, {"name": team_id, "code": "???"})
        is_blue = team_id == blue_team_id
        teams_out.append({
            "name": info["name"],
            "code": info["code"],
            "side": "blue" if is_blue else "red",
            "win": (blue_won if is_blue else not blue_won) if (not is_live or actually_finished) else None,
            "total_kills": blue_kills if is_blue else red_kills,
            "inhibitors": blue_inhibitors if is_blue else red_inhibitors,
            "players": _sort_players(players),
        })

    return teams_out, game_start_ts, detected_game_state


_FUZZY_TOKENS: dict[str, list[str]] = {
    "EMEA Masters":      ["emea", "master"],
    "First Stand":       ["first", "stand"],
    "Esports World Cup": ["esports", "world", "cup"],
    "WSCI":              ["world", "star", "challengers"],
    "Demacia Cup":       ["demacia"],
}


def _fuzzy_match_league(name_lower: str, slug: str) -> str | None:
    """Return our LEAGUES key if name/slug contains all required tokens for a fuzzy entry."""
    combined = f"{name_lower} {slug}"
    for key, tokens in _FUZZY_TOKENS.items():
        if all(t in combined for t in tokens):
            return key
    return None


async def _resolve_league_ids() -> dict[str, str]:
    """
    Fetch current league IDs from getLeagues and match to our desired leagues
    by name or slug. Falls back to the hardcoded LEAGUES values for any miss.
    """
    our_names = {k.lower(): k for k in LEAGUES}
    # Build slug variants: "LCK CL" -> "lck-cl", "Prime League" -> "prime-league"
    our_slugs = {k.lower().replace(" ", "-"): k for k in LEAGUES}

    resolved = dict(LEAGUES)
    try:
        data = await _get(f"{ESPORTS_BASE}/getLeagues", {"hl": "en-US"})
        for league in data.get("data", {}).get("leagues", []):
            name_lower = league.get("name", "").lower()
            slug = league.get("slug", "").lower()
            lid = league.get("id", "")
            matched = (
                our_names.get(name_lower)
                or our_slugs.get(slug)
                or _fuzzy_match_league(name_lower, slug)
            )
            if matched and lid:
                resolved[matched] = lid
    except Exception:
        pass
    return resolved


async def get_today_matches() -> list[dict]:
    import time as _time
    async with _schedule_lock:
        if _schedule_cache["result"] is not None and _time.monotonic() < _schedule_cache["expires"]:
            return _schedule_cache["result"]
        result = await _get_today_matches_inner()
        _schedule_cache["result"] = result
        _schedule_cache["expires"] = _time.monotonic() + 25
        return result


async def _get_today_matches_inner() -> list[dict]:
    now = datetime.now(timezone.utc)
    # Show matches from up to 12 hours ago through the next 24 hours so that
    # late-night completed matches and early next-day matches are always visible.
    window_start = (now - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    window_end = (now + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")

    league_ids = await _resolve_league_ids()
    results = []
    seen_ids: set[str] = set()

    for league_name, league_id in league_ids.items():
        try:
            params: dict = {"hl": "en-US", "leagueId": league_id}
            league_events: list[dict] = []
            for _ in range(5):
                data = await _get(f"{ESPORTS_BASE}/getSchedule", params)
                schedule = data.get("data", {}).get("schedule", {})
                events = schedule.get("events", [])
                passed_window = False
                for event in events:
                    start = event.get("startTime", "")
                    if not start:
                        continue
                    if start < window_start:
                        passed_window = True
                        continue
                    if start > window_end:
                        continue
                    match = event.get("match") or {}
                    mid = match.get("id", "")
                    if not mid or mid in seen_ids:
                        continue
                    seen_ids.add(mid)
                    teams = match.get("teams", [])
                    if len(teams) < 2:
                        continue
                    league_events.append(event)
                if passed_window:
                    break
                older_token = schedule.get("pages", {}).get("older")
                if not older_token:
                    break
                params = {"hl": "en-US", "leagueId": league_id, "pageToken": older_token}
            league_has_live = any(e.get("state") == "inProgress" for e in league_events)
            now = datetime.now(timezone.utc)
            for event in league_events:
                start = event.get("startTime", "")
                match = event.get("match") or {}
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
                    "league": event.get("league", {}).get("name", league_name),
                    "start_time": start,
                    "state": state,
                    "best_of": strategy.get("count", 1),
                    "team_a": {
                        "name": teams[0].get("name", ""),
                        "code": teams[0].get("code", ""),
                        "wins": teams[0].get("result", {}).get("gameWins", 0),
                        "outcome": teams[0].get("result", {}).get("outcome", ""),
                    },
                    "team_b": {
                        "name": teams[1].get("name", ""),
                        "code": teams[1].get("code", ""),
                        "wins": teams[1].get("result", {}).get("gameWins", 0),
                        "outcome": teams[1].get("result", {}).get("outcome", ""),
                    },
                })
        except Exception:
            continue

    results.sort(key=lambda x: x["start_time"])
    return results


async def get_box_score(event_id: str) -> dict:
    import time as _time
    # Fast path: return cached result if still fresh.
    cached = _boxscore_cache.get(event_id)
    if cached and _time.monotonic() < cached["expires"]:
        return cached["result"]
    # Acquire a per-event lock so concurrent requests (multiple tabs, rapid polls)
    # wait for the one in-flight fetch rather than each starting their own.
    if event_id not in _boxscore_locks:
        _boxscore_locks[event_id] = asyncio.Lock()
    async with _boxscore_locks[event_id]:
        # Re-check cache after acquiring lock — another waiter may have just populated it.
        cached = _boxscore_cache.get(event_id)
        if cached and _time.monotonic() < cached["expires"]:
            return cached["result"]
        result = await _get_box_score_inner(event_id)
        ttl = 5 if result.get("live") else 60
        _boxscore_cache[event_id] = {"result": result, "expires": _time.monotonic() + ttl}
        return result


async def _get_box_score_inner(event_id: str) -> dict:
    event_data = await _get(f"{ESPORTS_BASE}/getEventDetails", {"hl": "en-US", "id": event_id})
    event = event_data["data"]["event"]
    match = event["match"]
    best_of: int = match.get("strategy", {}).get("count", 1)
    teams_by_id = {t["id"]: {"name": t["name"], "code": t["code"]} for t in match.get("teams", [])}
    code_to_id = {info["code"]: tid for tid, info in teams_by_id.items()}

    # Extract per-game team outcomes from getEventDetails if the API provides them.
    # These are used to override kill-based winner detection, which is unreliable
    # for objective-focused games where the losing team may end with more kills.
    game_api_outcomes: dict[int, dict[str, bool]] = {}
    for g in match.get("games", []):
        outcomes: dict[str, bool] = {}
        for t in g.get("teams", []):
            tid = t.get("id", "")
            outcome = t.get("result", {}).get("outcome", "")
            if tid and outcome in ("win", "loss"):
                outcomes[tid] = (outcome == "win")
        if outcomes:
            game_api_outcomes[g.get("number", 0)] = outcomes

    # Use the event start time as a fallback seek anchor for games whose initial
    # window call returns empty frames. Each subsequent game is estimated to start
    # ~75 min after the previous one (35 min game + 15 min break + 25 min setup).
    event_start_ts = event.get("startTime", "")
    event_start_dt: datetime | None = None
    if event_start_ts:
        try:
            event_start_dt = datetime.fromisoformat(event_start_ts.replace("Z", "+00:00"))
        except Exception:
            pass

    games_sorted = sorted(match.get("games", []), key=lambda g: g.get("number", 0))
    # Build a set of game numbers whose successor is already inProgress.
    # If game N+1 is live, game N must be complete — use this to skip the
    # live lookback path and go straight to anchor seeks with winner detection.
    successor_live_numbers: set[int] = set()
    for i, g in enumerate(games_sorted):
        if i + 1 < len(games_sorted) and games_sorted[i + 1].get("state") == "inProgress":
            successor_live_numbers.add(g.get("number", 0))

    games_out = []
    for game in games_sorted:
        number = game.get("number", 0)
        state = game.get("state", "unstarted")

        game_id = game.get("id", "")

        if state not in ("completed", "inProgress") and not (state == "unstarted" and game_id):
            games_out.append({"number": number, "state": state, "teams": []})
            continue

        # Estimated start of this specific game based on match start time
        ref_ts: str | None = None
        if event_start_dt is not None:
            estimated = event_start_dt + timedelta(minutes=(number - 1) * 75)
            ref_ts = estimated.strftime("%Y-%m-%dT%H:%M:%SZ")

        try:
            if games_out:
                await asyncio.sleep(1)
            # Some leagues (e.g. EMEA Masters) don't update game state in
            # getEventDetails even when the game is live. Treat as live and
            # let _get_game_stats confirm via the livestats feed; if it
            # returns no players the game truly hasn't started.
            # Exception: if the next game is already inProgress, this game
            # must be finished — skip live lookbacks and anchor-seek directly.
            is_live = state in ("inProgress", "unstarted") and number not in successor_live_numbers
            # When the successor game is live we know this game is done, so skip
            # now-based lookbacks in _get_game_stats — they would return the next
            # game's frames because Riot's feed serves the currently active game
            # for any game ID in the same series at recent timestamps.
            skip_now_lb = number in successor_live_numbers
            teams_out, game_start_ts, detected_game_state = await _get_game_stats(
                game_id, teams_by_id, is_live=is_live, ref_ts=ref_ts,
                skip_now_lookbacks=skip_now_lb,
            )
            all_players = [p for team in teams_out for p in team.get("players", [])]
            if state == "unstarted" and not all_players:
                games_out.append({"number": number, "state": "unstarted", "teams": []})
                continue
            if detected_game_state == "finished":
                is_live = False
                effective_state = "completed"
            else:
                effective_state = "inProgress" if state == "unstarted" else state
            # Override kill-based win with getEventDetails outcome when available.
            # Kills are an unreliable winner signal for objective-focused games.
            api_game_wins = game_api_outcomes.get(number, {})
            if api_game_wins:
                for team in teams_out:
                    tid = code_to_id.get(team["code"])
                    if tid and tid in api_game_wins:
                        team["win"] = api_game_wins[tid]
            if is_live:
                stats_available = bool(all_players)
            else:
                stats_available = any(
                    p.get("kills", 0) + p.get("deaths", 0) + p.get("assists", 0) > 0
                    for p in all_players
                )
            games_out.append({
                "number": number, "state": effective_state, "teams": teams_out,
                "live": is_live, "stats_available": stats_available,
                "game_start": game_start_ts,
            })
        except Exception as e:
            games_out.append({"number": number, "state": state, "teams": [], "error": str(e)})

    # Include games with data regardless of live/completed — aggregate is useful
    # even when the last game hasn't officially flipped to completed yet.
    games_with_data = [
        g for g in games_out
        if g["state"] in ("completed", "inProgress") and g.get("teams")
    ]
    combined: dict[str, list] = {}
    if best_of == 3 and len(games_with_data) >= 2:
        agg = _aggregate_players(games_with_data[:2])
        if agg:
            combined["maps_1_2"] = agg
    if best_of >= 5 and len(games_with_data) >= 2:
        agg = _aggregate_players(games_with_data[:3])
        if agg:
            combined["maps_1_3"] = agg

    wins_needed = (best_of + 1) // 2

    # If the deciding game (game best_of) has been played (live OR completed with
    # kills), each team must have won exactly wins_needed-1 of the preceding games
    # (1-1 for BO3, 2-2 for BO5). For any team whose confirmed win count in those
    # games is already at wins_needed-1, all unresolved preceding games belong to
    # the other team. Flip state to completed so team_wins counts them correctly.
    # This also fires after game N finishes so a lag in the previous game's
    # official "completed" status doesn't leave it stuck as live.
    if best_of in (3, 5):
        gN = next(
            (g for g in games_out if g["number"] == best_of
             and (g.get("live") or g.get("state") == "completed")),
            None,
        )
        if gN and any(t.get("total_kills", 0) > 0 for t in gN.get("teams", [])):
            prev_games = [g for g in games_out if g["number"] < best_of]
            all_codes = {t["code"] for g in prev_games for t in g.get("teams", [])}
            if len(all_codes) == 2:
                codes = list(all_codes)
                wins_per_code = {
                    c: sum(
                        1 for g in prev_games
                        if any(t["code"] == c and t.get("win") is True for t in g.get("teams", []))
                    )
                    for c in codes
                }
                # Step 1: assign unresolved (win=None) games to the team that needs wins.
                for code, wins in wins_per_code.items():
                    if wins == wins_needed - 1:
                        other_code = next(c for c in codes if c != code)
                        for g in prev_games:
                            if any(t.get("win") is True for t in g.get("teams", [])):
                                continue
                            if not g.get("teams"):
                                continue
                            for t in g["teams"]:
                                if t.get("win") is None:
                                    t["win"] = (t["code"] == other_code)
                            g["state"] = "completed"
                            g["live"] = False

                # Step 2: correct overcounted wins from wrong kill detection.
                # Game N being live with kills proves each team won exactly
                # wins_needed-1 previous games. Flip excess wins by smallest kill margin.
                wins_per_code = {
                    c: sum(
                        1 for g in prev_games
                        if any(t["code"] == c and t.get("win") is True for t in g.get("teams", []))
                    )
                    for c in codes
                }
                for overcounted_code, count in wins_per_code.items():
                    excess = count - (wins_needed - 1)
                    if excess <= 0:
                        continue
                    candidates = []
                    for g in prev_games:
                        winner = next(
                            (t for t in g.get("teams", [])
                             if t.get("win") is True and t["code"] == overcounted_code),
                            None,
                        )
                        if winner is None:
                            continue
                        loser = next((t for t in g.get("teams", []) if t["code"] != overcounted_code), None)
                        margin = winner.get("total_kills", 0) - (loser.get("total_kills", 0) if loser else 0)
                        candidates.append((margin, g["number"]))
                    candidates.sort()
                    for _, game_num in candidates[:excess]:
                        for g in prev_games:
                            if g["number"] == game_num:
                                for t in g["teams"]:
                                    if t.get("win") is not None:
                                        t["win"] = not t["win"]
                                break

    team_wins: dict[str, int] = {}
    for g in games_out:
        if g["state"] == "completed" and g.get("teams"):
            for t in g["teams"]:
                if t.get("win") is True:
                    team_wins[t["code"]] = team_wins.get(t["code"], 0) + 1
    series_decided = any(w >= wins_needed for w in team_wins.values())

    # Correct kill-based win assignments using series-level gameWins when per-game
    # result.outcome is null (Riot pipeline gap). Only correct when the series is
    # definitively decided at the series level — applying this mid-series risks
    # flipping a correctly-detected win if Riot's gameWins haven't yet counted the
    # most recent game (their update lags per-game results).
    # Strategy: flip the overcounted team's game(s) with the smallest kill margin —
    # objective-focused wins tend to have the narrowest kill gap.
    series_wins_by_code: dict[str, int] = {}
    for t in match.get("teams", []):
        tid = t.get("id", "")
        code = teams_by_id.get(tid, {}).get("code", "")
        gw = t.get("result", {}).get("gameWins", 0)
        if code:
            series_wins_by_code[code] = gw
    series_level_decided = any(gw >= wins_needed for gw in series_wins_by_code.values())
    if series_level_decided and series_wins_by_code != team_wins:
        for overcounted_code, correct_count in series_wins_by_code.items():
            excess = team_wins.get(overcounted_code, 0) - correct_count
            if excess <= 0:
                continue
            candidates = []
            for g in games_out:
                if g["state"] != "completed" or not g.get("teams"):
                    continue
                winner = next(
                    (t for t in g["teams"] if t.get("win") is True and t["code"] == overcounted_code),
                    None,
                )
                if winner is None:
                    continue
                loser = next((t for t in g["teams"] if t["code"] != overcounted_code), None)
                margin = winner.get("total_kills", 0) - (loser.get("total_kills", 0) if loser else 0)
                candidates.append((margin, g["number"]))
            candidates.sort()
            for _, game_num in candidates[:excess]:
                for g in games_out:
                    if g["number"] == game_num:
                        for t in g["teams"]:
                            if t.get("win") is not None:
                                t["win"] = not t["win"]
                        break
        # Recompute after correction
        team_wins = {}
        for g in games_out:
            if g["state"] == "completed" and g.get("teams"):
                for t in g["teams"]:
                    if t.get("win") is True:
                        team_wins[t["code"]] = team_wins.get(t["code"], 0) + 1
        series_decided = any(w >= wins_needed for w in team_wins.values())

    # These fallbacks trust Riot's metadata or elapsed time rather than
    # per-game kill detection. Guard all of them: if any game is currently live
    # our kill-detection data is more reliable than Riot's (potentially lagged
    # or premature) gameWins and state fields.
    has_live_game = any(g.get("live") for g in games_out)

    # Fallback: use event-level gameWins from getEventDetails when per-game kill
    # detection can't determine wins (e.g. livestats data expired for old games).
    if not series_decided and not has_live_game:
        for t in match.get("teams", []):
            if t.get("result", {}).get("gameWins", 0) >= wins_needed:
                series_decided = True
                break

    # Last resort: if every possible game in the series is completed, it must be
    # decided — a full BO3/BO5 cannot end without a winner.
    if not series_decided and not has_live_game:
        completed_count = sum(1 for g in games_out if g["state"] == "completed")
        if completed_count >= best_of:
            series_decided = True

    # Absolute-time fallback: when Riot's livestats data has fully expired for
    # later games, all other detection paths can fail. If the first-game
    # timestamp is older than the maximum realistic series duration, the series
    # must be over regardless of what the game states say.
    if not series_decided and not has_live_game:
        first_game_start = next(
            (g.get("game_start", "") for g in games_out if g.get("game_start")), ""
        )
        if first_game_start:
            try:
                fgs_dt = datetime.fromisoformat(first_game_start.replace("Z", "+00:00"))
                max_series_sec = best_of * 90 * 60 + 1800
                if (datetime.now(timezone.utc) - fgs_dt).total_seconds() > max_series_sec:
                    series_decided = True
            except Exception:
                pass

    match_live = any(g.get("live") for g in games_out) and not series_decided

    series_start = next((g.get("game_start", "") for g in games_out if g.get("game_start")), "")

    return {
        "event_id": event_id,
        "best_of": best_of,
        "live": match_live,
        "series_decided": series_decided,
        "series_start": series_start,
        "games": games_out,
        "combined": combined,
    }


async def debug_event(event_id: str) -> dict:
    """Diagnostic: shows raw window data for each game in an event."""
    try:
        event_data = await _get(f"{ESPORTS_BASE}/getEventDetails", {"hl": "en-US", "id": event_id})
    except Exception as e:
        return {"error": f"getEventDetails failed: {e}"}

    event = event_data.get("data", {}).get("event", {})
    match = event.get("match", {})

    out: dict = {
        "event_start_time": event.get("startTime"),
        "match_id": match.get("id"),
        "match_teams": [
            {
                "id": t.get("id"),
                "code": t.get("code"),
                "result": t.get("result"),
            }
            for t in match.get("teams", [])
        ],
        "games": [],
    }

    for game in sorted(match.get("games", []), key=lambda g: g.get("number", 0)):
        entry: dict = {
            "number": game.get("number"),
            "id": game.get("id"),
            "state": game.get("state"),
            "api_teams": [
                {
                    "id": t.get("id"),
                    "side": t.get("side"),
                    "result": t.get("result"),
                }
                for t in game.get("teams", [])
            ],
        }
        if game.get("state") not in ("completed", "inProgress"):
            out["games"].append(entry)
            continue

        try:
            w0 = await _get_window(game["id"])
            f0 = w0.get("frames", [])
            entry["initial"] = {
                "frame_count": len(f0),
                "first_ts": f0[0].get("rfc460Timestamp") if f0 else None,
                "first_game_state": f0[0].get("gameState") if f0 else None,
                "last_game_state": f0[-1].get("gameState") if f0 else None,
                "last_blue_kills": f0[-1].get("blueTeam", {}).get("totalKills") if f0 else None,
                "last_red_kills": f0[-1].get("redTeam", {}).get("totalKills") if f0 else None,
            }
        except Exception as e:
            entry["initial_error"] = str(e)
            out["games"].append(entry)
            continue

        first_ts = f0[0].get("rfc460Timestamp") if f0 else None
        if first_ts:
            seeks: dict = {}
            try:
                dt = datetime.fromisoformat(first_ts.replace("Z", "+00:00"))
                dt = dt.replace(second=(dt.second // 10) * 10, microsecond=0)
                for offset in [20, 25, 30, 35, 40, 45, 60, 90]:
                    end_time = (dt + timedelta(minutes=offset)).strftime("%Y-%m-%dT%H:%M:%SZ")
                    try:
                        sw = await _get_window(game["id"], end_time)
                        sf = sw.get("frames", [])
                        last_sf = sf[-1] if sf else {}
                        blue_obj = {k: v for k, v in last_sf.get("blueTeam", {}).items() if k != "participants"}
                        red_obj = {k: v for k, v in last_sf.get("redTeam", {}).items() if k != "participants"}
                        seeks[f"{offset}min"] = {
                            "frames": len(sf),
                            "game_state": last_sf.get("gameState"),
                            "blue": blue_obj,
                            "red": red_obj,
                        }
                    except Exception as e:
                        seeks[f"{offset}min"] = {"error": str(e)}
            except Exception:
                pass
            entry["seeks"] = seeks

        out["games"].append(entry)

    return out


async def debug_schedule() -> dict:
    """Show all leagues from getLeagues and which IDs we resolved for each."""
    resolved = await _resolve_league_ids()
    try:
        data = await _get(f"{ESPORTS_BASE}/getLeagues", {"hl": "en-US"})
        all_leagues = [
            {"id": l.get("id"), "name": l.get("name"), "slug": l.get("slug")}
            for l in data.get("data", {}).get("leagues", [])
        ]
    except Exception as e:
        all_leagues = [{"error": str(e)}]
    return {
        "resolved_ids": resolved,
        "all_leagues_from_api": all_leagues,
    }


async def debug_league_schedule(league_id: str) -> dict:
    """Return raw schedule events for a league (up to 3 pages) for diagnosis."""
    events_out = []
    params: dict = {"hl": "en-US", "leagueId": league_id}
    for page in range(3):
        try:
            data = await _get(f"{ESPORTS_BASE}/getSchedule", params)
            schedule = data.get("data", {}).get("schedule", {})
            events = schedule.get("events", [])
            for e in events:
                match = e.get("match") or {}
                teams = match.get("teams", [])
                events_out.append({
                    "start": e.get("startTime"),
                    "state": e.get("state"),
                    "type": e.get("type"),
                    "match_id": match.get("id"),
                    "match_null": e.get("match") is None,
                    "team_count": len(teams),
                    "teams": [{"code": t.get("code"), "name": t.get("name")} for t in teams],
                })
            older = schedule.get("pages", {}).get("older")
            if not older:
                break
            params = {"hl": "en-US", "leagueId": league_id, "pageToken": older}
        except Exception as exc:
            events_out.append({"error": str(exc), "page": page})
            break
    return {"league_id": league_id, "events": events_out}
