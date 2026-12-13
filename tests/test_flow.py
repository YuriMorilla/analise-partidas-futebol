import os
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, ToolMessage
from streamlit.testing.v1 import AppTest

from app import api, models, text
from app.agent import build_agent
from app.analysis import Match
from app.data import get_raw_match


def event(index, kind, *, period=1, timestamp="00:00:00.000", team="Azul", player=None, **payload):
    minute, second = timestamp.split(":")[1:]
    result = {
        "id": str(index), "index": index, "type": {"name": kind}, "team": {"name": team},
        "period": period, "minute": int(minute), "second": int(float(second)), "timestamp": timestamp,
        **payload,
    }
    if player:
        result["player"] = player
    return result


@pytest.fixture
def match(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    joao = {"id": 1, "name": "João"}
    ana = {"id": 2, "name": "Ana"}
    lucas = {"id": 3, "name": "Lucas"}
    bia = {"id": 4, "name": "Bia"}
    result = Match(100, (
        event(1, "Starting XI", tactics={"lineup": [{"player": joao}, {"player": ana}]}),
        event(2, "Starting XI", team="Verde", tactics={"lineup": [{"player": lucas}]}),
        event(3, "Pass", timestamp="00:03:00.000", player=joao, **{
            "pass": {"goal_assist": True, "assisted_shot_id": "4"}
        }),
        event(4, "Shot", timestamp="00:03:02.000", player=ana, shot={"outcome": {"name": "Goal"}}),
        event(5, "Own Goal For", timestamp="00:10:00.000"),
        event(6, "Own Goal Against", timestamp="00:10:00.000", team="Verde", player=lucas),
        event(7, "Half End", timestamp="00:47:00.000"),
        event(8, "Substitution", timestamp="00:10:00.000", player=joao, period=2,
              substitution={"replacement": bia}),
        event(9, "Bad Behaviour", timestamp="00:11:00.000", player=bia, period=2,
              bad_behaviour={"card": {"name": "Second Yellow"}}),
        event(10, "Half End", timestamp="00:46:00.000", period=2),
        event(11, "Shot", player=ana, period=5, shot={"outcome": {"name": "Goal"}}),
        event(12, "Shot", team="Verde", player=lucas, period=5, shot={"outcome": {"name": "Saved"}}),
    ))
    return result


def test_score_and_player_minutes(match):
    assert match.score.first_goals == 2
    assert match.score.first_shootout == 1
    assert match.score.second_shootout == 0
    assert len(match.filter_events("gol_contra")) == 1
    assert match.filter_events("gol_contra")[0].player == "Lucas"
    assert match.player_id("joao") == 1
    assert match.profile(1).minutes_played == 57
    assert match.profile(4).minutes_played == 1
    assert match.profile(1).stats.assists == 1
    assert match.profile(2).stats.shots == 1


def test_api_contract(match, monkeypatch):
    monkeypatch.setattr(api, "load_match", lambda _: match)
    client = TestClient(api.app)
    assert client.get("/match_summary?match_id=0").status_code == 422
    assert client.get("/player_profile?match_id=100&player=desconhecido").status_code == 404
    assert client.get("/match_events?match_id=100&period=5").json()[0]["kind"] == "penalti_convertido"
    assert client.get("/match_narration?match_id=100&style=tecnico").json()["style"] == "tecnico"
    profile = client.get("/player_profile", params={"match_id": 100, "player": "João"}).json()
    assert profile["stats"]["assists"] == 1
    assert profile["analysis"]["source"] == "deterministico"
    compared = client.get("/player_comparison?match_id=100&player_a=1&player_b=4").json()
    assert [p["minutes_played"] for p in compared] == [57, 1]
    assert client.get("/match_summary?match_id=100").json()["score"]["first_goals"] == 2
    assert client.post("/match_question", json={"match_id": 100, "question": "  "}).status_code == 422


class ScriptedModel(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def test_react_executes_tool(match):
    model = ScriptedModel(responses=[
        AIMessage(content="", tool_calls=[
            {"name": "lideres_da_partida", "args": {"metrica": "shots", "periodo": 1}, "id": "leaders"}
        ]),
        AIMessage(content="Ana liderou com uma finalização no primeiro tempo."),
    ])
    result = build_agent(match, model).invoke({"messages": [("user", "Quem mais finalizou no 1º tempo?")]})
    tool_output = next(message for message in result["messages"] if isinstance(message, ToolMessage))
    assert tool_output.name == "lideres_da_partida"
    assert "Ana" in tool_output.content
    assert "1" in tool_output.content
    assert result["messages"][-1].text.startswith("Ana")


def test_llm_uses_structured_match_facts(match, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-value")
    client = MagicMock()
    client.__enter__.return_value.responses.create.return_value.status = "completed"
    client.__enter__.return_value.responses.create.return_value.output_text = "Azul venceu por 2 a 0."
    monkeypatch.setattr(text, "OpenAI", lambda **kwargs: client)
    output = text.summarize(match)
    assert output.summary.source == "llm"
    request = client.__enter__.return_value.responses.create.call_args.kwargs
    assert '"first_goals": 2' in request["input"]
    assert request["store"] is False


def test_ollama_works_without_a_key(match, monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "qwen3:4b-instruct")
    mock_model = MagicMock()
    mock_model.invoke.return_value = AIMessage(content="Azul venceu por 2 a 0.")
    monkeypatch.setattr(text, "ollama_model", lambda: mock_model)
    assert models.model_provider() == "ollama"
    assert text.summarize(match).summary.source == "llm"
    assert "first_goals" in mock_model.invoke.call_args.args[0][1][1]
    mock_model.invoke.return_value = AIMessage(content="Azul venceu", response_metadata={"done_reason": "length"})
    assert text.summarize(match).summary.source == "deterministico"


def test_streamlit_flow(match, monkeypatch):
    monkeypatch.setattr("app.analysis.load_match", lambda _: match)
    script = Path(__file__).resolve().parents[1] / "streamlit_app.py"
    at = AppTest.from_file(script, default_timeout=15).run()
    assert not at.exception
    at.multiselect[0].select("gol").run()
    assert not at.exception
    assert list(at.dataframe[0].value["Lance"]) == ["Gol"]
    comparison = next(select for select in at.selectbox if select.label == "Comparar com")
    comparison.select(4).run()
    assert not at.exception
    assert len(at.dataframe[1].value) == 2
    next(button for button in at.button if button.label == "Gerar resumo").click().run()
    assert not at.exception
    assert any("Azul venceu Verde por 2 a 0" in markdown.value for markdown in at.markdown)


@pytest.mark.parametrize("match_id, expected", [(3869685, (3, 3, 4, 2)), (8658, (4, 2, None, None))])
def test_statsbomb_live(match_id, expected):
    if os.getenv("RUN_STATSBOMB_LIVE") != "1":
        pytest.skip("Defina RUN_STATSBOMB_LIVE=1 para consultar a fonte externa.")
    match = Match(match_id, tuple(get_raw_match(match_id)))
    s = match.score
    assert (s.first_goals, s.second_goals, s.first_shootout, s.second_shootout) == expected
    if match_id == 3869685:
        assert match.profile(match.player_id("Messi")).stats.passes == 60
        shots = match.statistics(1)
        assert {pid for pid, stats in shots.items() if stats.shots == 2} == {
            match.player_id("Di Maria"), match.player_id("Mac Allister"),
        }
    else:
        assert len(match.filter_events("gol_contra")) == 1
