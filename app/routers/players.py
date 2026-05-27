from fastapi import APIRouter, Query
from app.core import riot_client
from app.schemas.player import PlayerProfile

router = APIRouter()


@router.get("/{game_name}/{tag_line}", response_model=PlayerProfile)
async def get_player(
    game_name: str,
    tag_line: str,
    platform: str | None = Query(default=None, description="Platform routing value (e.g. na1, euw1, kr)"),
):
    account = await riot_client.get_account_by_riot_id(game_name, tag_line, platform)
    puuid = account["puuid"]
    summoner = await riot_client.get_summoner_by_puuid(puuid, platform)
    league_entries = await riot_client.get_league_entries(summoner["id"], platform)
    return PlayerProfile(
        puuid=puuid,
        game_name=account["gameName"],
        tag_line=account["tagLine"],
        summoner_id=summoner["id"],
        summoner_level=summoner["summonerLevel"],
        profile_icon_id=summoner["profileIconId"],
        league_entries=league_entries,
    )
