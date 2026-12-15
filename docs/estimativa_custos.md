# Estimativa de custos da LLM

## Tarifas

Modelo padrão: Gemini 3.5 Flash-Lite, modalidade Standard.

| Tipo de token | Preço por milhão |
| --- | ---: |
| Entrada | US$ 0,30 |
| Saída (incluindo raciocínio) | US$ 2,50 |

Fonte: [Tabela oficial de preços do Gemini](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.5-flash-lite), consultada em 15/12/2026. A camada gratuita não cobra tokens dentro das cotas disponíveis.

## Consumo observado

Referência: arquivo de avaliação inicial com 196 solicitações processadas (195 válidas e uma falha).

| Indicador | Total | Média por solicitação |
| --- | ---: | ---: |
| Chamadas à LLM | 550 | 2,81 |
| Tokens de entrada | 822.590 | 4.197 |
| Tokens de saída | 53.970 | 275 |
| Tokens totais | 876.560 | 4.472 |

O tool calling pode exigir múltiplas chamadas à LLM por solicitação. Cada rodada contabiliza os tokens enviados e recebidos; as consultas SQL locais não possuem tarifa própria da LLM.

## Projeção

Custo = (tokens de entrada × 0,30 + tokens de saída × 2,50) / 1.000.000.

| Solicitações | Chamadas estimadas | Tokens de entrada | Tokens de saída | Custo estimado |
| ---: | ---: | ---: | ---: | ---: |
| 200 | 561 | 839.378 | 55.071 | US$ 0,39 |
| 1.000 | 2.806 | 4.196.888 | 275.357 | US$ 1,95 |
| 7.800 | 21.888 | 32.735.724 | 2.147.786 | US$ 15,19 |
| 10.000 | 28.061 | 41.968.878 | 2.753.571 | US$ 19,47 |
| 100.000 | 280.612 | 419.688.776 | 27.535.714 | US$ 194,75 |

Custo médio estimado: US$ 0,001947 por solicitação, ou US$ 1,95 por mil solicitações.

A estimativa utiliza o consumo da avaliação inicial (que empregou mais de um modelo) e aplica a tarifa do modelo padrão atual. Será atualizada com os indicadores da avaliação final. Não representa cobrança efetiva; tentativas anteriores descartadas em retomadas e eventuais diferenças de contabilização do provedor não estão integralmente refletidas na auditoria.

## Controle de consumo

O pipeline registra tokens de entrada, saída e total, além do número de chamadas por solicitação. Limita as rodadas de consulta, aplica intervalo mínimo entre chamadas e permite retomar avaliações a partir de checkpoints, evitando reprocessamento desnecessário.

O custo apresentado refere-se exclusivamente à inferência da LLM.
