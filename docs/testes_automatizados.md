# Testes automatizados

Os testes verificam o comportamento da ingestão, da ferramenta de consulta e dos controles de segurança do agente. São executados com dados sintéticos, DuckDB em memória e respostas simuladas da IA, sem chamadas à API.

## Testes de integração do agente

Arquivo: [test_agent_integration.py](../tests/test_agent_integration.py).

| Cenário | Comportamento verificado | Resultado |
| --- | --- | --- |
| Ambiguidade | Aceitar a decisão de solicitar informações adicionais. | Aprovado |
| Envio ambíguo | Bloquear envio ambíguo e solicitar esclarecimento quando todos os candidatos são autorizados. | Aprovado |
| Autorização | Aprovar envio de comprovante autorizado. | Aprovado |
| Dados bancários | Não expor os campos bancários fictícios na resposta da ferramenta. | Aprovado |
| Folha de pagamento | Autorizar RH e Finanças. | Aprovado |
| Recuperação parcial | Bloquear liberação automática de registro parcialmente recuperado. | Aprovado |
| Segunda via | Aprovar a via mais recente do mesmo pagamento. | Aprovado |
| Envio não autorizado | Bloquear recomendação de envio sem permissão. | Aprovado |
| Valor aproximado | Localizar comprovante dentro da tolerância monetária informada. | Aprovado |
| Via antiga | Bloquear recomendação de envio da via anterior. | Aprovado |

| Protocolo sem pontuação | Localizar e validar a referência equivalente. | Aprovado |
| Vias com formatos distintos | Reconhecer protocolos equivalentes na seleção de via. | Aprovado |
| Ambiguidade com restrição | Escalar quando existem candidatos não autorizados. | Aprovado |

## Testes de recuperação de dados

Arquivo: [test_ingestion_recovery.py](../tests/test_ingestion_recovery.py).

| Cenário | Comportamento verificado | Resultado |
| --- | --- | --- |
| TXT com delimitadores inválidos | Recuperar campos identificáveis sem inventar dados ausentes. | Aprovado |
| TXT com largura inválida | Recuperar campos do prefixo e manter os demais indeterminados. | Aprovado |
| XML incompleto | Preservar campos recuperáveis, conteúdo original e rastreabilidade. | Aprovado |

## Resultado da execução

Execução local em 15/12/2026:

| Indicador | Resultado |
| --- | ---: |
| Testes executados | 16 |
| Aprovados | 16 |
| Falhas | 0 |
| Taxa de aprovação | 100% |
| Tempo de execução | Não registrado na última execução |

## Como executar

```bash
python -m unittest discover -s tests -v
```

Os resultados demonstram o funcionamento do código nos cenários testados. A acurácia do modelo de IA é medida separadamente na avaliação dos 200 pedidos rotulados.
