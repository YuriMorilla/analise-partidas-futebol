import pandas as pd
import streamlit as st

from app.agent import AgentUnavailable, ask_match
from app.analysis import EVENT_LABELS, STAT_LABELS, load_match
from app.data import DataUnavailable, MatchNotFound
from app.text import analyze_player, llm_configured, narrate, summarize

STYLES = {"Formal": "formal", "Humorístico": "humoristico", "Técnico": "tecnico"}
PERIODS = {
    1: "1º tempo",
    2: "2º tempo",
    3: "1º tempo da prorrogação",
    4: "2º tempo da prorrogação",
    5: "Disputa de pênaltis",
}

st.set_page_config(page_title="Análise de partidas", page_icon="⚽", layout="wide")
st.title("Análise de partidas")
st.caption("Explore lances e compare jogadores com dados da StatsBomb.")

with st.sidebar:
    st.header("Partida")
    with st.form("match_form"):
        match_id = st.number_input("ID StatsBomb", min_value=1, value=3869685, step=1)
        submitted = st.form_submit_button("Carregar partida", type="primary", width="stretch")
    st.caption("3869685 · Argentina × França, final de 2022")
    st.markdown("[Dados da partida: StatsBomb Open Data](https://github.com/statsbomb/open-data)")

if submitted or "match" not in st.session_state:
    try:
        with st.spinner("Consultando a StatsBomb…"):
            st.session_state.match = load_match(int(match_id))
        st.session_state.results = {}
    except (MatchNotFound, DataUnavailable) as exc:
        st.session_state.pop("match", None)
        st.error(str(exc))
        st.stop()

match = st.session_state.match
score = match.score
results = st.session_state.results
st.header(f"{score.first_team} {score.first_goals} × {score.second_goals} {score.second_team}")
st.caption(f"Partida {match.id}")
if score.first_shootout is not None:
    st.markdown(f"**Disputa de pênaltis** · {score.first_shootout} × {score.second_shootout}")

events_tab, players_tab, texts_tab, agent_tab = st.tabs(["Lances", "Jogadores", "Resumo e narração", "Pergunte à partida"])


def render_text(result) -> None:
    st.write(result.text)
    st.caption("Gerado por IA" if result.source == "llm" else "Gerado a partir das estatísticas por regras.")


with events_tab:
    st.subheader("Lances da partida")
    left, right = st.columns([2, 1])
    kinds = left.multiselect("Tipos de lance", list(EVENT_LABELS), format_func=EVENT_LABELS.__getitem__)
    period = right.selectbox("Período", [None, *PERIODS], format_func=lambda p: PERIODS.get(p, "Todos"))
    filtered = [
        event for event in match.filter_events(period=period)
        if not kinds or event.kind in kinds
    ]
    if filtered:
        st.dataframe(pd.DataFrame([
            {
                "Relógio": f"{e.minute:02d}:{e.second:02d}",
                "Período": PERIODS[e.period],
                "Lance": EVENT_LABELS[e.kind],
                "Equipe": e.team,
                "Jogador": e.player or "—",
                "Relacionado": e.related_player or "—",
            }
            for e in filtered
        ]), hide_index=True, width="stretch")
    else:
        st.info("Nenhum lance encontrado para os filtros selecionados.")


with players_tab:
    st.subheader("Perfil e comparação")
    options = sorted(match.players, key=lambda pid: match.players[pid][0])

    def player_label(pid: int | None) -> str:
        if pid is None:
            return "Selecione um jogador"
        name, team = match.players[pid]
        return f"{name} · {team}"

    first_picker, second_picker = st.columns(2)
    first = first_picker.selectbox("Jogador", options, format_func=player_label, key=f"first_{match.id}")
    second = second_picker.selectbox(
        "Comparar com", [None, *(pid for pid in options if pid != first)],
        format_func=player_label, key=f"second_{match.id}",
    )
    first_profile = match.profile(first)
    profiles = [first_profile] if second is None else [first_profile, match.profile(second)]
    table = []
    chart = []
    for profile in profiles:
        label = f"{profile.name} · {profile.team}" if len(profiles) > 1 else profile.name
        stats = {STAT_LABELS[k]: v for k, v in profile.stats.model_dump().items()}
        table.append({
            "Jogador": label, "Equipe": profile.team,
            "Titular": "Sim" if profile.started else "Não",
            "Minutos": profile.minutes_played, **stats,
        })
        chart.extend({"Métrica": metric, "Total": value, "Jogador": label} for metric, value in stats.items())
    st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch")
    st.bar_chart(pd.DataFrame(chart), x="Métrica", y="Total", color="Jogador", stack=False)
    if st.button("Analisar jogador"):
        with st.spinner("Preparando análise…"):
            results[("profile", first)] = analyze_player(first_profile).analysis
    if ("profile", first) in results:
        render_text(results[("profile", first)])


with texts_tab:
    summary_column, narration_column = st.columns(2)
    with summary_column:
        st.subheader("Resumo")
        if st.button("Gerar resumo"):
            with st.spinner("Preparando resumo…"):
                results["summary"] = summarize(match).summary
        if "summary" in results:
            render_text(results["summary"])
    with narration_column:
        st.subheader("Narração")
        style_label = st.selectbox("Estilo", STYLES)
        style = STYLES[style_label]
        if st.button("Gerar narração"):
            with st.spinner("Preparando narração…"):
                results[("narration", style)] = narrate(match, style).narration
        if ("narration", style) in results:
            render_text(results[("narration", style)])


with agent_tab:
    st.subheader("Pergunte à partida")
    available = llm_configured()
    if not available:
        st.info("Configure OPENAI_API_KEY no arquivo .env para usar o agente.")
    st.caption("Exemplos: Quem deu mais passes? Quem mais finalizou no primeiro tempo?")
    with st.form("question_form"):
        question = st.text_input("Sua pergunta", max_chars=500, disabled=not available)
        asked = st.form_submit_button("Consultar agente", disabled=not available)
    if asked and question.strip():
        results.pop("answer", None)
        try:
            with st.spinner("Consultando os dados da partida…"):
                results["answer"] = (question.strip(), ask_match(match, question.strip()))
        except AgentUnavailable as exc:
            st.error(str(exc))
    elif asked:
        st.warning("Digite uma pergunta.")
    if "answer" in results:
        asked_question, answer = results["answer"]
        st.write(asked_question)
        st.markdown(answer)
