from fastapi import APIRouter, Query
from app.core import riot_client

router = APIRouter()


@router.get("/{puuid}")
async def get_live_game(
    puuid: str,
    platform: str | None = Query(default=None, description="Platform routing value (e.g. na1, euw1, kr)"),
):
    return await riot_client.get_live_game_by_puuid(puuid, platform)
