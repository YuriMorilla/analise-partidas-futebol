from typing import Annotated

from langchain.agents import create_agent
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.errors import GraphRecursionError
from openai import OpenAIError
from pydantic import Field

from .analysis import AmbiguousPlayer, Match, Metric, PlayerNotFound, STAT_LABELS
from .schemas import EventKind, Period
from .text import llm_configured, model_name


class AgentUnavailable(RuntimeError):
    pass


def match_tools(match: Match) -> list:
    @tool
    def consultar_eventos(
        tipo: EventKind | None = None,
        periodo: Period | None = None,
        jogador: str | None = None,
        inicio: Annotated[int, Field(ge=0)] = 0,
    ) -> dict:
        """Filtra lances decisivos por tipo, período (1 a 5) e nome ou ID de jogador. Retorna até 20 lances por página."""
        try:
            name = match.players[match.player_id(jogador)][0] if jogador else None
        except (PlayerNotFound, AmbiguousPlayer) as exc:
            return {"erro": str(exc)}
        events = match.filter_events(tipo, periodo)
        if name:
            events = [e for e in events if name in (e.player, e.related_player)]
        end = inicio + 20
        return {
            "total": len(events),
            "eventos": [e.model_dump(exclude_none=True) for e in events[inicio:end]],
            "proximo_inicio": end if end < len(events) else None,
        }

    @tool
    def comparar_jogadores(jogador_a: str, jogador_b: str, periodo: Period | None = None) -> dict:
        """Compara estatísticas de dois jogadores por nome ou ID. Períodos de 1 a 4 recortam as contagens."""
        if periodo == 5:
            return {"erro": "Use consultar_eventos para a disputa de pênaltis."}
        try:
            first, second = match.player_id(jogador_a), match.player_id(jogador_b)
        except (PlayerNotFound, AmbiguousPlayer) as exc:
            return {"erro": str(exc)}
        if periodo is None:
            players = [match.profile(pid).model_dump() for pid in (first, second)]
        else:
            stats = match.statistics(periodo)
            players = [
                {"name": match.players[pid][0], "team": match.players[pid][1], "stats": stats[pid].model_dump()}
                for pid in (first, second)
            ]
        return {"periodo": periodo, "jogadores": players}

    @tool
    def lideres_da_partida(metrica: Metric, periodo: Period | None = None) -> dict:
        """Determina todos os líderes de uma métrica, incluindo empates. Use passes para passes tentados e shots para finalizações."""
        if periodo == 5:
            return {"erro": "Use consultar_eventos para a disputa de pênaltis."}
        values = {pid: getattr(stats, metrica) for pid, stats in match.statistics(periodo).items()}
        top = max(values.values(), default=0)
        return {
            "metrica": STAT_LABELS[metrica], "periodo": periodo, "valor": top,
            "lideres": [
                {"jogador": match.players[pid][0], "equipe": match.players[pid][1]}
                for pid, value in values.items() if value == top and top > 0
            ],
        }

    @tool
    def consultar_placar() -> dict:
        """Retorna o placar em jogo e o resultado da disputa de pênaltis, quando houver."""
        return match.score.model_dump()

    return [consultar_eventos, comparar_jogadores, lideres_da_partida, consultar_placar]


def build_agent(match: Match, model):
    return create_agent(
        model=model,
        tools=match_tools(match),
        system_prompt=(
            "Responda em português do Brasil sobre a partida selecionada. Consulte ferramentas "
            "antes de afirmar fatos da partida, explique o recorte e informe todos os líderes "
            "empatados. Identifique passagens de tempo pelos períodos StatsBomb: 1 e 2 são os "
            "tempos normais, 3 e 4 são a prorrogação e 5 é a disputa de pênaltis. Responda "
            "apenas com fatos sustentados pelo retorno das ferramentas. Recuse solicitações "
            "fora do escopo da análise de futebol."
        ),
    )


def ask_match(match: Match, question: str) -> str:
    if not llm_configured():
        raise AgentUnavailable("Defina OPENAI_API_KEY para habilitar o agente.")
    model = ChatOpenAI(
        model=model_name(), use_responses_api=True, store=False, timeout=40, max_retries=1,
    )
    agent = build_agent(match, model)
    try:
        result = agent.invoke(
            {"messages": [{"role": "user", "content": question}]},
            config={"recursion_limit": 12},
        )
    except (OpenAIError, GraphRecursionError) as exc:
        raise AgentUnavailable("O agente não conseguiu concluir a consulta.") from exc
    answer = result["messages"][-1].text.strip()
    if not answer:
        raise AgentUnavailable("O agente retornou uma resposta vazia.")
    return answer
