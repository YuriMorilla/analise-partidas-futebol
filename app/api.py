from typing import Annotated

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse

from .agent import AgentUnavailable, ask_match
from .analysis import AmbiguousPlayer, PlayerNotFound, load_match
from .data import DataUnavailable, MatchNotFound
from .schemas import (
    ComparisonRequest, EventRequest, MatchEvent, MatchNarration, MatchQuestion, MatchRequest,
    MatchSummary, NarrationRequest, PlayerProfile, ProfileRequest, ProfileResponse, QuestionRequest,
)
from .text import analyze_player, narrate, summarize


app = FastAPI(title="Análise de partidas de futebol", version="1.0.0")


@app.exception_handler(MatchNotFound)
@app.exception_handler(PlayerNotFound)
async def not_found(_: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(AmbiguousPlayer)
async def ambiguous(_: Request, exc: AmbiguousPlayer) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(DataUnavailable)
@app.exception_handler(AgentUnavailable)
async def upstream_unavailable(_: Request, exc: DataUnavailable) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": str(exc)})


@app.get("/match_summary", response_model=MatchSummary)
def match_summary(query: Annotated[MatchRequest, Query()]) -> MatchSummary:
    return summarize(load_match(query.match_id))


@app.get("/player_profile", response_model=ProfileResponse)
def player_profile(query: Annotated[ProfileRequest, Query()]) -> ProfileResponse:
    match = load_match(query.match_id)
    profile = match.profile(match.player_id(query.player))
    return analyze_player(profile, use_llm=query.with_analysis)


@app.get("/match_narration", response_model=MatchNarration)
def match_narration(query: Annotated[NarrationRequest, Query()]) -> MatchNarration:
    return narrate(load_match(query.match_id), query.style)


@app.get("/match_events", response_model=list[MatchEvent])
def match_events(query: Annotated[EventRequest, Query()]) -> list[MatchEvent]:
    return load_match(query.match_id).filter_events(query.kind, query.period)


@app.get("/player_comparison", response_model=list[PlayerProfile])
def player_comparison(query: Annotated[ComparisonRequest, Query()]) -> list[PlayerProfile]:
    match = load_match(query.match_id)
    return [match.profile(match.player_id(player)) for player in (query.player_a, query.player_b)]


@app.post("/match_question", response_model=MatchQuestion)
def match_question(body: QuestionRequest) -> MatchQuestion:
    match = load_match(body.match_id)
    return MatchQuestion(match_id=match.id, answer=ask_match(match, body.question))
