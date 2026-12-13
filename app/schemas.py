from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


Style = Literal["formal", "humoristico", "tecnico"]
EventKind = Literal[
    "gol", "gol_contra", "assistencia", "amarelo", "segundo_amarelo",
    "vermelho", "substituicao", "penalti_convertido", "penalti_perdido",
]
Period = Literal[1, 2, 3, 4, 5]


class MatchEvent(BaseModel):
    kind: EventKind
    period: int
    minute: int
    second: int
    team: str
    player: str | None = None
    related_player: str | None = None


class Score(BaseModel):
    first_team: str
    second_team: str
    first_goals: int = Field(ge=0)
    second_goals: int = Field(ge=0)
    first_shootout: int | None = Field(default=None, ge=0)
    second_shootout: int | None = Field(default=None, ge=0)


class PlayerStats(BaseModel):
    passes: int = Field(default=0, ge=0)
    passes_completed: int = Field(default=0, ge=0)
    shots: int = Field(default=0, ge=0)
    tackles: int = Field(default=0, ge=0)
    goals: int = Field(default=0, ge=0)
    assists: int = Field(default=0, ge=0)


class PlayerProfile(BaseModel):
    match_id: int
    player_id: int
    name: str
    team: str
    started: bool
    minutes_played: float | None = Field(ge=0)
    stats: PlayerStats


class GeneratedText(BaseModel):
    text: str
    source: Literal["llm", "deterministico"]


class MatchSummary(BaseModel):
    match_id: int
    score: Score
    events: list[MatchEvent]
    summary: GeneratedText


class MatchNarration(BaseModel):
    match_id: int
    score: Score
    style: Style
    narration: GeneratedText


class ProfileResponse(PlayerProfile):
    analysis: GeneratedText


class MatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    match_id: int = Field(gt=0)


class ProfileRequest(MatchRequest):
    player: str = Field(min_length=1, max_length=150)
    with_analysis: bool = True


class NarrationRequest(MatchRequest):
    style: Style = "formal"


class EventRequest(MatchRequest):
    kind: EventKind | None = None
    period: int | None = Field(default=None, ge=1, le=5)


class ComparisonRequest(MatchRequest):
    player_a: str = Field(min_length=1, max_length=150)
    player_b: str = Field(min_length=1, max_length=150)


class QuestionRequest(MatchRequest):
    question: str = Field(min_length=1, max_length=500, pattern=r"\S")


class MatchQuestion(BaseModel):
    match_id: int
    answer: str
