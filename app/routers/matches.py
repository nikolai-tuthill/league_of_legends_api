from fastapi import APIRouter, Query
from app.core import riot_client

router = APIRouter()


@router.get("/by-puuid/{puuid}")
async def list_matches(
    puuid: str,
    platform: str | None = Query(default=None, description="Platform routing value (e.g. na1, euw1, kr)"),
    count: int = Query(default=20, ge=1, le=100),
    queue: int | None = Query(default=None, description="Queue ID filter (420=Ranked Solo, 440=Flex)"),
    start: int = Query(default=0, ge=0),
):
    match_ids = await riot_client.get_match_ids_by_puuid(
        puuid, platform=platform, count=count, queue=queue, start=start
    )
    return {"puuid": puuid, "match_ids": match_ids, "count": len(match_ids)}


@router.get("/{match_id}")
async def get_match(match_id: str):
    return await riot_client.get_match(match_id)
