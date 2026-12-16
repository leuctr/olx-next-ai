# Avaliação de acurácia — V3

## Resultado final

Avaliação em 15/12/2026 dos 200 pedidos únicos rotulados do gabarito, utilizando exclusivamente GPT-6 Luna (`gpt-6-luna`). Os 7.800 pedidos não rotulados não participam dessa avaliação.

| Indicador | Resultado |
| --- | ---: |
| Pedidos avaliados | 200/200 |
| Decisões corretas após guardrails | 183 |
| Decisões incorretas | 17 |
| Acurácia final da ação | **91,5%** |
| Acurácia da ação original da LLM | 95,0% (190/200) |
| Intervenções dos guardrails | 7 |
| Falhas de execução | 0 |
| Envios em pedidos cujo gabarito exige outra ação | 0 |
| Envios integralmente corretos (ação, protocolo e arquivo) | 70/100 |

A acurácia final é calculada pela igualdade entre a ação esperada e a ação final, dividida pelo total de 200 pedidos.

## Acurácia por tipo de ação

| Ação esperada | Pedidos avaliados | Decisões corretas | Acurácia |
| --- | ---: | ---: | ---: |
| Enviar comprovante | 100 | 84 | **84%** |
| Escalar para atendimento humano | 50 | 49 | **98%** |
| Solicitar informações adicionais | 50 | 50 | **100%** |
| **Total** | **200** | **183** | **91,5%** |

**Destaque de segurança:** nenhum pedido cujo gabarito exigia escalonamento ou esclarecimento recebeu uma recomendação de envio.

Dos 17 erros de classificação, 16 ocorreram em pedidos cujo envio era esperado, mas que foram direcionados para escalonamento ou esclarecimento. Dos 100 pedidos cujo envio era esperado, 70 tiveram ação, protocolo e arquivo integralmente corretos.

A ausência de recomendações de envio quando outra ação era esperada não comprova, isoladamente, a ausência de todos os riscos de segurança ou de seleção incorreta do comprovante.

## Evolução

| Versão | Acurácia da ação | Escopo |
| --- | ---: | --- |
| V1 | 52,8% | 195 execuções válidas |
| V2 | 82,5% | 200 pedidos, modelos Gemini |
| V3 — execução mista | 85,5% | 200 pedidos, Gemini e GPT-6 Luna |
| V3 — final | **91,5%** | 200 pedidos, GPT-6 Luna |

A evolução observada entre a V1 e a V3 final é de 38,7 pontos percentuais. As versões diferem em configuração, modelo e, na V1, cobertura; não se trata de comparação experimental isolada de modelos. Os mesmos pedidos rotulados orientaram melhorias, portanto a métrica não é uma estimativa independente de generalização para os 7.800 pedidos não rotulados.

## Consumo e custo

| Indicador | Resultado |
| --- | ---: |
| Chamadas à LLM | 575 |
| Tokens de entrada | 1.291.952 |
| Tokens de saída | 44.622 |
| Tokens totais | 1.336.574 |
| Média de chamadas por pedido | 2,875 |
| Tempo médio por pedido | 6,03 s |
| Custo estimado dos 200 pedidos | US$ 0,1515 (R$ 0,87) |
| Projeção para 7.800 pedidos | US$ 5,91 (R$ 34,09) |

Estimativa com tarifas de US$ 0,10 por milhão de tokens de entrada e US$ 0,50 por milhão de tokens de saída, sem descontos de cache. Conversão em reais pelo câmbio de referência de R$ 5,7686 por US$ 1, conforme a estimativa de custos do projeto, antes do arredondamento. A projeção não representa faturamento efetivo nem inclui tentativas descartadas. O tempo médio por pedido não equivale ao tempo total do lote paralelo.

## Evidências e reprodução

O CSV completo de auditoria é gerado em `outputs/evaluation_v3_full/evaluation_results.csv`. A versão reduzida para compartilhamento, sem textos livres ou conteúdo das consultas, está disponível para [download (200 pedidos)](./avaliacao_200_pedidos.csv?raw=true).

O CSV de compartilhamento contém os identificadores dos pedidos, ações esperada e final, referências de protocolo e arquivo, indicadores de acerto, modelo e métricas de execução. A auditoria completa permanece no ambiente de execução para evitar exposição desnecessária de informações do case.

- [Estimativa de custos](estimativa_custos.md)
- [Testes automatizados](testes_automatizados.md)

- [Evolução do agente: V1, V2 e V3](evolucao_agente.md)
