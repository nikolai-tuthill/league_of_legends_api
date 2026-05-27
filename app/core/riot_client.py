import httpx
from app.core.config import settings, PLATFORM_TO_REGION


class RiotAPIError(Exception):
    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        self.message = message
        super().__init__(message)


async def _get(url: str, params: dict | None = None) -> dict | list:
    if not settings.riot_api_key:
        raise RiotAPIError(503, "RIOT_API_KEY is not configured — copy .env.example to .env and set your key")
    headers = {"X-Riot-Token": settings.riot_api_key}
    async with httpx.AsyncClient() as client:
        response = await client.get(url, headers=headers, params=params)
    if response.status_code == 200:
        return response.json()
    if response.status_code == 404:
        raise RiotAPIError(404, "Resource not found")
    if response.status_code == 429:
        raise RiotAPIError(429, "Rate limit exceeded — retry after a moment")
    if response.status_code == 403:
        raise RiotAPIError(403, "Invalid or expired Riot API key")
    raise RiotAPIError(response.status_code, f"Riot API error {response.status_code}")


def _region_host_from_match_id(match_id: str) -> str:
    platform = match_id.split("_")[0].lower()
    region = PLATFORM_TO_REGION.get(platform, "americas")
    return f"https://{region}.api.riotgames.com"


async def get_account_by_riot_id(game_name: str, tag_line: str, platform: str | None = None) -> dict:
    base = settings.regional_host(platform)
    return await _get(f"{base}/riot/account/v1/accounts/by-riot-id/{game_name}/{tag_line}")


async def get_summoner_by_puuid(puuid: str, platform: str | None = None) -> dict:
    base = settings.platform_host(platform)
    return await _get(f"{base}/lol/summoner/v4/summoners/by-puuid/{puuid}")


async def get_match_ids_by_puuid(
    puuid: str,
    platform: str | None = None,
    count: int = 20,
    queue: int | None = None,
    start: int = 0,
) -> list[str]:
    base = settings.regional_host(platform)
    params: dict = {"count": count, "start": start}
    if queue is not None:
        params["queue"] = queue
    return await _get(f"{base}/lol/match/v5/matches/by-puuid/{puuid}/ids", params=params)


async def get_match(match_id: str) -> dict:
    base = _region_host_from_match_id(match_id)
    return await _get(f"{base}/lol/match/v5/matches/{match_id}")


async def get_live_game_by_puuid(puuid: str, platform: str | None = None) -> dict:
    base = settings.platform_host(platform)
    return await _get(f"{base}/lol/spectator/v5/active-games/by-summoner/{puuid}")


async def get_league_entries(summoner_id: str, platform: str | None = None) -> list:
    base = settings.platform_host(platform)
    return await _get(f"{base}/lol/league/v4/entries/by-summoner/{summoner_id}")
