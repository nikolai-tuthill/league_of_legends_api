from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from app.core.riot_client import RiotAPIError
from app.routers import players, matches, live, esports, scoreboard

app = FastAPI(
    title="League of Legends Esports API",
    description="Real-time stats aggregation for professional LoL leagues",
    version="0.1.0",
)


@app.exception_handler(RiotAPIError)
async def riot_api_error_handler(request: Request, exc: RiotAPIError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


app.include_router(players.router, prefix="/players", tags=["players"])
app.include_router(matches.router, prefix="/matches", tags=["matches"])
app.include_router(live.router, prefix="/live", tags=["live"])
app.include_router(esports.router, prefix="/esports", tags=["esports"])
app.include_router(scoreboard.router, tags=["scoreboard"])


@app.get("/health", tags=["health"])
async def health() -> dict:
    return {"status": "ok"}
