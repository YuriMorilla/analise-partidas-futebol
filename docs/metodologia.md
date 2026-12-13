# Metodologia

## Eventos e placar

Os eventos vêm do StatsBomb Open Data pelo StatsBombPy. A ordem segue o índice publicado pela fonte. As duas equipes são identificadas pelos eventos `Starting XI`. Gols contra espelhados como `Own Goal For` e `Own Goal Against` contam uma vez para a equipe beneficiada.

A assistência exige um passe marcado como `goal_assist` ligado pelo identificador a uma finalização que terminou em gol. As expulsões por segundo amarelo são apresentadas em categoria própria. Categorias de lances incluem também substituições e as cobranças convertidas ou perdidas na disputa de pênaltis.

| Período | Descrição |
| --- | --- |
| 1 e 2 | Primeiro e segundo tempos |
| 3 e 4 | Primeiro e segundo tempos da prorrogação |
| 5 | Disputa de pênaltis |

## Perfis

| Métrica | Definição |
| --- | --- |
| Passes | Eventos `Pass` atribuídos ao jogador |
| Passes certos | Passes que a fonte descreve sem um resultado de falha |
| Finalizações | Eventos `Shot` dos períodos 1 a 4 |
| Desarmes tentados | Eventos `Duel` do tipo `Tackle` |
| Gols | Finalizações com resultado `Goal` dos períodos 1 a 4 |
| Assistências | Passes ligados a gols conforme a regra acima |
| Minutos | Tempo de relógio em campo com base em escalação, entradas, saídas permanentes, expulsões e fim de cada período |

Os minutos incluem acréscimos. Pausas entre os períodos são excluídas. Quando faltam eventos para estabelecer o intervalo em campo, o valor de minutos é nulo. Os números das cobranças do período 5 ficam separados das estatísticas individuais e do placar em jogo.

## Textos e agente

A análise calcula placar, cronologia e perfis antes de consultar o LLM. O resumo e a narração enviam os fatos estruturados da partida. As ferramentas do agente operam apenas sobre a partida selecionada, com filtros de tipos de evento e de período. Os rankings devolvem todos os jogadores empatados no primeiro lugar; o agente usa esse retorno para redigir a resposta.
