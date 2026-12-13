import json
import logging
from collections import Counter

from openai import OpenAI

from .analysis import EVENT_LABELS, STAT_LABELS, Match
from .models import MODEL_ERRORS, model_provider, ollama_model, openai_model_name
from .schemas import GeneratedText, MatchEvent, MatchNarration, MatchSummary, PlayerProfile, ProfileResponse, Score, Style

logger = logging.getLogger(__name__)
TEXT_INSTRUCTIONS = (
    "Escreva em português do Brasil, em até 90 palavras. Use somente os fatos "
    "fornecidos e preserve nomes, números e ordem dos lances. Ao citar uma "
    "assistência, mantenha o autor e o destinatário indicados. Separe gols em "
    "jogo de cobranças na disputa de pênaltis."
)
STYLES: dict[Style, str] = {
    "formal": "Descreva o placar e os lances em tom de transmissão esportiva.",
    "humoristico": "Use o resultado ou os lances como ponto de partida para o humor.",
    "tecnico": "Explique a sequência dos lances com as estatísticas disponíveis.",
}


def _generate(task: str, facts: dict, fallback: str) -> GeneratedText:
    provider = model_provider()
    if provider:
        prompt = f"{task}\n{json.dumps(facts, ensure_ascii=False)}"
        try:
            if provider == "ollama":
                result = ollama_model().invoke([("system", TEXT_INSTRUCTIONS), ("human", prompt)])
                answer = "" if result.response_metadata.get("done_reason") == "length" else result.text
            else:
                with OpenAI(timeout=45, max_retries=1) as client:
                    response = client.responses.create(
                        model=openai_model_name(), max_output_tokens=1600, store=False,
                        instructions=TEXT_INSTRUCTIONS, input=prompt,
                    )
                answer = response.output_text if response.status == "completed" else ""
            if answer.strip():
                return GeneratedText(text=answer.strip(), source="llm")
        except MODEL_ERRORS as exc:
            logger.warning("Texto local usado após falha no modelo (%s).", type(exc).__name__)
    return GeneratedText(text=fallback, source="deterministico")


def score_sentence(score: Score, *, casual: bool = False) -> str:
    first, second = score.first_team, score.second_team
    a, b = score.first_goals, score.second_goals
    if a == b:
        verb = "ficaram no" if casual else "empataram por"
        text = f"{first} e {second} {verb} {a} a {b}."
    elif a > b:
        verb = "levou a melhor sobre" if casual else "venceu"
        text = f"{first} {verb} {second} por {a} a {b}."
    else:
        verb = "levou a melhor sobre" if casual else "venceu"
        text = f"{second} {verb} {first} por {b} a {a}."
    x, y = score.first_shootout, score.second_shootout
    if x is not None and y is not None:
        if x == y:
            text += f" A disputa de pênaltis tem registro de {x} a {y}."
        else:
            winner, won, lost = (first, x, y) if x > y else (second, y, x)
            if casual:
                text += f" A decisão foi na marca da cal e deu {winner}, {won} a {lost}."
            else:
                text += f" Na disputa de pênaltis, {winner} venceu por {won} a {lost}."
    return text


def describe_event(event: MatchEvent) -> str:
    actor = event.player or event.team
    minute = f"aos {event.minute:02d}:{event.second:02d}"
    if event.kind == "gol":
        return f"{actor} marcou para {event.team} {minute}"
    if event.kind == "gol_contra":
        return f"Gol contra a favor de {event.team} {minute}" + (f", de {event.player}" if event.player else "")
    if event.kind == "assistencia":
        return f"{actor} deu assistência para {event.related_player} {minute}"
    return f"{EVENT_LABELS[event.kind]} para {actor} {minute}"


def _match_text(match: Match, style: Style | None = None) -> GeneratedText:
    events = [event for event in match.highlights if event.kind != "substituicao"]
    goals = [event for event in events if event.kind in {"gol", "gol_contra", "assistencia"}]
    counts = Counter(event.kind for event in events)
    paragraphs = [score_sentence(match.score, casual=style == "humoristico")]
    if goals:
        paragraphs.append(". ".join(describe_event(event) for event in goals) + ".")
    if style == "tecnico":
        team_stats: dict[str, Counter] = {team: Counter() for team in match.teams}
        for pid, stats in match.statistics().items():
            team_stats[match.players[pid][1]].update(stats.model_dump())
        paragraphs.append(" ".join(
            f"{team} teve {stats['shots']} finalizações e acertou {stats['passes_completed']} de {stats['passes']} passes."
            for team, stats in team_stats.items()
        ))
    cards = []
    for kind, singular, plural in (
        ("amarelo", "cartão amarelo", "cartões amarelos"),
        ("segundo_amarelo", "expulsão por segundo amarelo", "expulsões por segundo amarelo"),
        ("vermelho", "cartão vermelho direto", "cartões vermelhos diretos"),
    ):
        total = counts[kind]
        if total:
            cards.append(f"{total} {singular if total == 1 else plural}")
    if cards:
        listed = " e ".join(filter(None, [", ".join(cards[:-1]), cards[-1]]))
        paragraphs.append(f"A partida teve {listed}.")
    facts = {
        "placar": match.score.model_dump(),
        "gols": [describe_event(event) for event in goals if event.kind != "assistencia"],
        "assistencias_confirmadas": [describe_event(event) for event in goals if event.kind == "assistencia"],
        "cartoes": cards,
    }
    if style == "tecnico":
        facts["estatisticas_por_equipe"] = {
            team: {STAT_LABELS[metric]: stats[metric] for metric in STAT_LABELS}
            for team, stats in team_stats.items()
        }
    task = "Informe o resultado da partida. Destaque os gols e as assistências e mencione os cartões registrados."
    if style:
        task = f"Narre a partida. {STYLES[style]}"
    return _generate(task, facts, "\n\n".join(paragraphs))


def summarize(match: Match) -> MatchSummary:
    return MatchSummary(match_id=match.id, score=match.score, events=match.highlights, summary=_match_text(match))


def narrate(match: Match, style: Style) -> MatchNarration:
    return MatchNarration(match_id=match.id, style=style, score=match.score, narration=_match_text(match, style))


def analyze_player(profile: PlayerProfile, use_llm: bool = True) -> ProfileResponse:
    stats = profile.stats
    accuracy = f" ({stats.passes_completed / stats.passes:.1%} de acerto)" if stats.passes else ""
    minutes = profile.minutes_played
    time = f" com {minutes:.1f} minutos em campo" if minutes is not None else ""
    fallback = (
        f"{profile.name}, da equipe {profile.team}, realizou {stats.passes} passes{accuracy}{time}. "
        f"Registrou {stats.shots} finalizações, {stats.tackles} tentativas de desarme, "
        f"{stats.goals} gols e {stats.assists} assistências."
    )
    facts = {
        "jogador": profile.name,
        "equipe": profile.team,
        "titular": profile.started,
        "minutos": profile.minutes_played,
        "estatisticas": {STAT_LABELS[metric]: value for metric, value in stats.model_dump().items()},
    }
    text = (
        _generate("Em duas frases, descreva a participação do jogador com os números fornecidos.", facts, fallback)
        if use_llm else GeneratedText(text=fallback, source="deterministico")
    )
    return ProfileResponse(**profile.model_dump(), analysis=text)
