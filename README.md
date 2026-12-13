# Análise de partidas de futebol

Explore os eventos de uma partida do StatsBomb Open Data. O projeto reúne uma API REST em FastAPI e um painel em Streamlit. As duas versões usam a mesma lógica de análise e podem ser executadas independentemente.

- **FastAPI** oferece resumo, narração, perfil, filtros por lance e período, comparação de jogadores e perguntas via agente. O Swagger permite testar as rotas e consultar os esquemas Pydantic.
- **Streamlit** apresenta placar, tabela filtrável de lances, gráficos de estatísticas e a comparação lado a lado. O agente ReAct do LangChain consulta ferramentas de eventos, comparação, rankings e placar.

## Ambiente

Use Python 3.10 ou superior. O ambiente de desenvolvimento foi validado com Python 3.12. O acesso aos dados abertos requer internet. O modo com IA usa a API da OpenAI.

```bash
git clone https://github.com/YuriMorilla/analise-partidas-futebol.git
cd analise-partidas-futebol
python -m venv .venv
```

Ative o ambiente com `.\.venv\Scripts\Activate.ps1` no PowerShell ou `source .venv/bin/activate` no macOS/Linux. Em seguida, instale as dependências.

```bash
python -m pip install -r requirements.txt
```

Para ativar a IA, copie `.env.example` para `.env` e preencha `OPENAI_API_KEY`. O valor de `OPENAI_MODEL` pode ser alterado para outro modelo OpenAI compatível com chamadas de ferramentas via Responses API. Sem chave, resumos, perfis e os três estilos de narração usam texto gerado por regras. O agente fica disponível após a configuração da chave.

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

Abra o [painel local](http://localhost:8501). A final de 2022 vem selecionada. Escolha um ID na barra lateral e clique em **Carregar partida** para explorar outro jogo. Use **Lances** para filtrar a cronologia, **Jogadores** para ver o perfil e comparar estatísticas, **Resumo e narração** para selecionar um estilo e **Pergunte à partida** para consultar o agente.

## Exemplos de resultados

- **Resumo** · Argentina e França empataram por 3 a 3. A Argentina venceu por 4 a 2 na disputa de pênaltis.
- **Perfil de Messi** · 60 passes, 49 certos, 5 finalizações, 2 tentativas de desarme e 2 gols em 141,4 minutos de relógio da partida, incluindo acréscimos e prorrogação.
- **Narração formal** · Lionel Messi abriu o placar aos 22 minutos e Ángel Di María ampliou no primeiro tempo. A França empatou com dois gols de Kylian Mbappé.
- **Agente** · “Quem deu mais passes?” Enzo Fernandez, com 94 passes tentados. “Quem mais finalizou no primeiro tempo?” Ángel Di María e Alexis Mac Allister, com duas finalizações cada.

Os exemplos de texto podem variar com o estilo e com o modelo. A origem dos números e as definições das métricas estão na [nota metodológica](docs/metodologia.md).

## Dados e testes

A função `app.data.get_raw_match(match_id)` consulta o StatsBombPy e retorna a lista cronológica de registros aninhados. Por exemplo:

```python
from app.data import get_raw_match

events = get_raw_match(3869685)
print(events[0]["type"]["name"])
```

Execute `python -m pytest -q` para testar a API, as ferramentas do agente e o painel com dados controlados. Defina `RUN_STATSBOMB_LIVE=1` antes de rodar os testes para incluir as consultas às duas finais reais.

### Fonte

Dados fornecidos pela [StatsBomb Open Data](https://github.com/statsbomb/open-data). As condições de atribuição estão no repositório da fonte.

![Hudl StatsBomb](https://raw.githubusercontent.com/statsbomb/logos/main/HudlStatsbomb_Python.svg)
