# Decisões de arquitetura

Principais escolhas técnicas da solução para o case OLX Next AI.

| Decisão | Justificativa | Alternativa | Limitação |
| --- | --- | --- | --- |
| DuckDB e Parquet | Processar 150 mil comprovantes localmente, com SQL e sem infraestrutura adicional. | PostgreSQL ou data warehouse gerenciado. | Restrições de concorrência entre leitura e escrita. |
| Bronze, Silver e Gold | Separar extração, padronização e enriquecimento, garantindo rastreabilidade. | Tabela única ou leitura direta dos arquivos. | Mais etapas de processamento. |
| Preservação dos comprovantes | Manter todas as vias e os campos originais, evitando perda de informações. | Deduplicação antecipada ou descarte de registros incompletos. | Inconsistências devem ser consideradas nas buscas e na autorização. |
| Tool calling | Combinar interpretação de linguagem natural com consultas parametrizadas sobre dados estruturados. | RAG vetorial ou text-to-SQL livre. | A recuperação depende dos filtros e dos campos disponíveis. |
| Guardrails determinísticos | Verificar permissões independentemente da decisão da IA, antes da consulta ao modelo e da liberação recomendada. | Controle de acesso exclusivamente pelo prompt. | Casos sem autorização confirmada exigem análise humana. |
| Agente único | Resolver o fluxo com menos componentes, recomendando envio, esclarecimento ou escalonamento. | Arquitetura multiagente. | Não realiza envio efetivo nem integração com filas humanas. |
| Orquestração Python e checkpoints | Separar processamento de dados e inferência, permitindo retomada das avaliações. | Airflow ou notebook monolítico. | Execução local e dependência das cotas da API. |
| Avaliação rotulada e auditoria | Comparar decisões da IA e dos guardrails com o gabarito, medindo acertos, intervenções e consumo. | Avaliação exclusivamente manual. | Os 200 pedidos orientam o desenvolvimento e não são um teste independente. |

## Princípio da solução

A IA interpreta as solicitações e recomenda ações; a engenharia de dados fornece evidências rastreáveis e o código aplica os controles de segurança. Inconsistências cadastrais devem ser corrigidas preferencialmente na origem e refletidas por reprocessamento.

As alternativas apresentadas são comparações de arquitetura, não resultados de benchmarks.

Para detalhes de execução e qualidade, consulte o [README](../README.md) e o [relatório de qualidade dos dados](qualidade_dados.md).
