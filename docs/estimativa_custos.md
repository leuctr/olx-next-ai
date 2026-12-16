# Estimativa de custos da LLM — versão final

## GPT-6 Luna

Modelo utilizado na avaliação final e produção: `gpt-6-luna`. Tarifas de referência: US$ 0,10/milhão de tokens de entrada e US$ 0,50/milhão de tokens de saída ([preços da API](https://developers.openai.com/api/docs/pricing)). Cálculos sem descontos de cache, tributos ou encargos. Câmbio ilustrativo mantido da estimativa anterior: R$ 5,7686/US$.

| Indicador da avaliação final | Resultado |
| --- | ---: |
| Pedidos | 200 |
| Chamadas | 575 |
| Tokens de entrada | 1.291.952 |
| Tokens de saída | 44.622 |
| Custo calculado | US$ 0.1515 |
| Média de chamadas por pedido | 2,875 |

## Projeção operacional

O candidato propõe três execuções diárias (09h, 13h30 e 16h), cada uma com 1.000 novas solicitações. Projeção baseada no consumo médio dos 200 pedidos, sem reprocessamento dos concluídos.

| Período | Pedidos | Chamadas estimadas | USD | BRL |
| --- | ---: | ---: | ---: | ---: |
| Execução | 1.000 | 2.875 | US$ 0,76 | R$ 4,37 |
| Dia | 3.000 | 8.625 | US$ 2,27 | R$ 13,11 |
| Semana útil | 15.000 | 43.125 | US$ 11,36 | R$ 65,55 |
| Mês (22 dias úteis) | 66.000 | 189.750 | US$ 50,00 | R$ 288,41 |
| Mês (30 dias) | 90.000 | 258.750 | US$ 68,18 | R$ 393,29 |
| Entrega do case | 7.800 | 22.425 | US$ 5,91 | R$ 34,09 |

O custo médio projetado é US$ 0.000758 por pedido. A última evidência de execução disponível antes da conclusão registrou US$ 5,7013 acumulados para 7.442 predições válidas, incluindo gastos da avaliação. O valor final faturado não foi informado; a projeção não deve ser apresentada como cobrança efetiva.

## Potencial operacional

Com 66.000 pedidos/mês e hipótese de dois minutos de análise manual por pedido, o volume potencial de trabalho corresponde a 2.200 horas/mês ou 12,5 profissionais equivalentes (176 horas/mês). Com 50% de resolução automática, seriam 1.100 horas potencialmente evitadas. Não se trata de economia medida nem de redução de quadro. Custo projetado da LLM: R$ 288,41/mês.

## Controle de consumo

O pipeline OpenAI executa até oito pedidos em paralelo na configuração utilizada, registra tokens e chamadas, mantém checkpoints SQLite e interrompe preventivamente a submissão de pedidos conforme orçamento estimado. O controle não equivale a um teto de cobrança garantido.

## Referência histórica — Gemini

A avaliação inicial (196 registros processados) consumiu 822.590 tokens de entrada, 53.970 de saída e 550 chamadas. A estimativa anterior, baseada na tarifa Gemini de US$ 0,30/milhão de entrada e US$ 2,50/milhão de saída, era US$ 15,19 para 7.800 pedidos. A migração de provedor alterou a referência de custos; os dois perfis de consumo não constituem comparação controlada.
