from pydantic import BaseModel


class PlayerProfile(BaseModel):
    puuid: str
    game_name: str
    tag_line: str
    summoner_id: str
    summoner_level: int
    profile_icon_id: int
    league_entries: list[dict]
