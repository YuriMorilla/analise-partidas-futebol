# Análise de partidas de futebol

API em FastAPI e painel em Streamlit para analisar partidas do StatsBomb Open Data. As duas aplicações podem ser executadas separadamente.

## Ambiente

Use Python 3.10 ou superior. O acesso aos dados da StatsBomb requer internet.

```bash
git clone https://github.com/YuriMorilla/analise-partidas-futebol.git
cd analise-partidas-futebol
python -m venv .venv
```

Ative o ambiente com `.\.venv\Scripts\Activate.ps1` no PowerShell ou `source .venv/bin/activate` no macOS/Linux. Em seguida, instale as dependências.

```bash
python -m pip install -r requirements.txt
```

### Modelo de linguagem

Copie `.env.example` para `.env` e escolha um provedor.

- **Ollama, sem chave**. Instale e inicie o [Ollama](https://ollama.com/download), execute `ollama pull qwen3:4b-instruct` e ajuste `OLLAMA_MODEL=qwen3:4b-instruct` no `.env`. O primeiro download do modelo ocupa cerca de 2,5 GB. As chamadas ao modelo rodam na máquina que hospeda o Ollama. [Ficha do modelo](https://ollama.com/library/qwen3:4b-instruct).
- **OpenAI**. Preencha `OPENAI_API_KEY` e deixe `OLLAMA_MODEL` vazio. Use `OPENAI_MODEL` para selecionar um modelo que aceite chamadas de ferramentas pela Responses API.

Sem um provedor configurado, o resumo, o perfil e a narração usam os dados da partida para compor o texto por regras. A consulta ao agente requer um provedor ativo.

## FastAPI

```bash
python -m uvicorn app.api:app --reload
```

Abra o [Swagger local](http://127.0.0.1:8000/docs). Os exemplos usam a partida `3869685`, a final de 2022.

| Método e rota | Exemplo de parâmetros | Saída |
| --- | --- | --- |
| `GET /match_summary` | `match_id=3869685` | Placar, lances e resumo descritivo |
| `GET /player_profile` | `match_id=3869685&player=Messi` | Identificação, minutos, estatísticas e análise |
| `GET /match_narration` | `match_id=3869685&style=tecnico` | Narração em estilo `formal`, `humoristico` ou `tecnico` |
| `GET /match_events` | `match_id=3869685&kind=gol&period=1` | Gols registrados no primeiro tempo |
| `GET /player_comparison` | `match_id=3869685&player_a=Messi&player_b=Mbappe` | Perfis estatísticos dos dois jogadores |
| `POST /match_question` | `{"match_id":3869685,"question":"Quem deu mais passes?"}` | Resposta do agente fundamentada nos dados da partida |

O parâmetro `player` aceita ID, nome completo ou trecho de nome único. Um trecho ambíguo devolve HTTP 409 com os IDs correspondentes. Parâmetros inválidos devolvem 422 e partidas ou jogadores ausentes devolvem 404. Em rotas de texto, `source` informa se a resposta veio do modelo (`llm`) ou das regras locais (`deterministico`). No perfil, `with_analysis=false` seleciona o texto por regras sem chamar o modelo.

## Streamlit

```bash
python -m streamlit run streamlit_app.py
```

Abra o [painel local](http://localhost:8501). O primeiro jogo exibido é a final da Copa de 2022. Para carregar outro, informe seu ID na barra lateral. O painel tem abas de lances, jogadores, resumo e narração, e perguntas ao agente.

## Exemplos de resultados

- O resumo da final registra o empate por 3 a 3 e a vitória da Argentina por 4 a 2 nos pênaltis.
- No perfil de Messi, constam 60 passes (49 certos), 5 finalizações, 2 tentativas de desarme e 2 gols em 141,4 minutos, com acréscimos e prorrogação.
- Na narração formal, Messi abre o placar aos 22 minutos. Di María amplia no primeiro tempo, e Mbappé marca os dois gols do empate francês.
- À pergunta “Quem deu mais passes?”, o agente identifica Enzo Fernandez, com 94 tentativas. No primeiro tempo, Di María e Mac Allister lideram as finalizações com duas cada.

Consulte as [definições das métricas](docs/metodologia.md).

## Dados e testes

`get_raw_match` retorna os eventos do StatsBombPy em ordem cronológica.

```python
from app.data import get_raw_match

events = get_raw_match(3869685)
print(events[0]["type"]["name"])
```

Execute `python -m pytest -q` para testar a API, as ferramentas do agente e o painel com dados controlados. Defina `RUN_STATSBOMB_LIVE=1` antes de rodar os testes para incluir as consultas às duas finais reais.

### Fonte

Dados fornecidos pela [StatsBomb Open Data](https://github.com/statsbomb/open-data). As condições de atribuição estão no repositório da fonte.

![Hudl StatsBomb](https://raw.githubusercontent.com/statsbomb/logos/main/HudlStatsbomb_Python.svg)
