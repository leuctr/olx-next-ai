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

## Cenário operacional proposto

O candidato propõe executar o agente três vezes ao dia, às **09h, 13h30 e 16h**, processando 1.000 novas solicitações por execução, sem reprocessar pedidos concluídos.

Premissas: 3.000 solicitações diárias, consumo médio observado de 2,81 chamadas por solicitação e tarifa de tokens descrita acima. Conversão pela PTAX de venda de 14/12/2026, de R$ 5,7686 por US$ 1 ([referência publicada em 15/12/2026](https://dinheirocorrente.com.br/dolar-hoje/)). Valores calculados antes do arredondamento, sem tributos ou encargos cambiais.

| Período | Solicitações | Chamadas estimadas | Custo em USD | Custo em BRL |
| --- | ---: | ---: | ---: | ---: |
| Por execução | 1.000 | 2.806 | US$ 1,95 | R$ 11,23 |
| Por dia | 3.000 | 8.418 | US$ 5,84 | R$ 33,70 |
| Por semana (5 dias úteis) | 15.000 | 42.092 | US$ 29,21 | R$ 168,51 |
| Por mês (22 dias úteis) | 66.000 | 185.204 | US$ 128,53 | R$ 741,45 |
| Por semana (7 dias) | 21.000 | 58.929 | US$ 40,90 | R$ 235,92 |
| Por mês (30 dias) | 90.000 | 252.551 | US$ 175,27 | R$ 1.011,07 |

O cenário de referência considera dias úteis; os valores para operação diária também são apresentados para comparação. Trata-se de uma proposta de operação, não de um agendamento já implementado. Para cumprir os horários, será necessário dimensionar a capacidade de processamento e as cotas da API: a execução sequencial atual, com intervalo mínimo de cinco segundos entre chamadas, não comporta integralmente esses lotes nas janelas propostas.

## Custo versus capacidade operacional

No cenário de 66.000 solicitações mensais (22 dias úteis), o custo estimado da LLM é de **R$ 741,45 por mês**, equivalente a aproximadamente **R$ 0,011 por solicitação**.

Considerando, como premissa ilustrativa, dois minutos de análise manual por solicitação:

| Indicador | Projeção mensal |
| --- | ---: |
| Solicitações | 66.000 |
| Tempo de análise manual potencial | 2.200 horas |
| Capacidade equivalente (176 horas por profissional/mês) | 12,5 profissionais |
| Custo estimado da LLM | R$ 741,45 |

O volume de trabalho manual evitado depende da proporção de solicitações efetivamente resolvidas sem intervenção humana. Por exemplo, com 50% de resolução automática, o potencial seria de 1.100 horas mensais, antes de descontar eventuais atividades de revisão e acompanhamento.

O cenário representa capacidade operacional potencial, não redução comprovada de quadro ou economia financeira realizada. O tempo manual de dois minutos é uma hipótese, não uma medição da operação.

## Controle de consumo

O pipeline registra tokens de entrada, saída e total, além do número de chamadas por solicitação. Limita as rodadas de consulta, aplica intervalo mínimo entre chamadas e permite retomar avaliações a partir de checkpoints, evitando reprocessamento desnecessário.

O custo apresentado refere-se exclusivamente à inferência da LLM.
