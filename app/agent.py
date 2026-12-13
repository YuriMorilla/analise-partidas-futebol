from typing import Annotated, Literal

from langchain.agents import create_agent
from langchain_core.tools import tool
from langgraph.errors import GraphRecursionError
from pydantic import Field

from .analysis import AmbiguousPlayer, Match, Metric, PlayerNotFound, STAT_LABELS
from .models import MODEL_ERRORS, agent_model, model_provider
from .schemas import EventKind, Period


AGENT_ERRORS = (*MODEL_ERRORS, GraphRecursionError)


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
        """Lista até 20 lances por página, com filtros de tipo, período e jogador."""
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
        """Compara dois jogadores por nome ou ID na partida ou em um período de 1 a 4."""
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
    def lideres_da_partida(metrica: Metric, periodo: Literal[0, 1, 2, 3, 4] = 0) -> dict:
        """Lista os líderes e os empates. Use período 0 para a partida inteira, ou 1 a 4 para um tempo específico."""
        values = {pid: getattr(stats, metrica) for pid, stats in match.statistics(periodo or None).items()}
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
        """Mostra o placar da partida e, se houver disputa de pênaltis, o resultado das cobranças."""
        return match.score.model_dump()

    return [consultar_eventos, comparar_jogadores, lideres_da_partida, consultar_placar]


def build_agent(match: Match, model):
    return create_agent(
        model=model,
        tools=match_tools(match),
        system_prompt=(
            "Você responde sobre a partida selecionada, em português do Brasil. Use as ferramentas "
            "e dê a resposta direta com os nomes e os valores encontrados. Em rankings, use "
            "'passes' para passes tentados e 'shots' para finalizações. Faça uma consulta ao "
            "ranking com período 0 para a partida inteira. Use um período específico apenas "
            "quando a pergunta citar um tempo: 1 ou 2 para o tempo normal e 3 ou 4 para a "
            "prorrogação. Por exemplo, 'Quem deu mais passes na partida?' pede passes no "
            "período 0. Inclua todos os líderes empatados. Para lances da disputa de pênaltis, "
            "consulte eventos no período 5. Use somente os fatos retornados pelas ferramentas."
        ),
    )


def ask_match(match: Match, question: str) -> str:
    if not model_provider():
        raise AgentUnavailable("Configure o Ollama ou a chave da OpenAI para usar o agente.")
    agent = build_agent(match, agent_model())
    try:
        result = agent.invoke(
            {"messages": [{"role": "user", "content": question}]},
            config={"recursion_limit": 12},
        )
    except AGENT_ERRORS as exc:
        raise AgentUnavailable("O agente não conseguiu concluir a consulta.") from exc
    answer = result["messages"][-1].text.strip()
    if not answer:
        raise AgentUnavailable("O agente retornou uma resposta vazia.")
    return answer
