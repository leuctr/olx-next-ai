# Decisões de arquitetura

Principais escolhas técnicas adotadas na solução para o case OLX Next AI.

| Decisão | Justificativa |
| --- | --- |
| DuckDB e Parquet | Processar 150 mil comprovantes localmente, com consultas SQL e sem infraestrutura adicional. |
| Bronze, Silver e Gold | Separar extração, padronização e enriquecimento, garantindo rastreabilidade e facilitando o reprocessamento. |
| Preservação dos comprovantes | Manter todas as vias e os campos originais, evitando perda de informações durante o tratamento dos dados. |
| Tool calling | Combinar a interpretação de linguagem natural pela IA com consultas parametrizadas sobre dados financeiros estruturados. |
| Guardrails determinísticos | Aplicar o controle de acesso antes de disponibilizar os comprovantes à IA e validar a decisão de envio conforme as regras de negócio. |
| Agente único | Centralizar a interpretação, a consulta de evidências e a recomendação de envio, esclarecimento ou escalonamento. |
| Orquestração Python e checkpoints | Separar o processamento de dados da inferência e permitir a retomada das avaliações sem reprocessar pedidos concluídos. |
| Avaliação rotulada e auditoria | Comparar as decisões da IA e dos guardrails com o gabarito, registrando acertos, intervenções, consumo e tempo de processamento. |

## Princípio da solução

A IA interpreta as solicitações e recomenda ações, a engenharia de dados fornece evidências rastreáveis e o código aplica os controles de segurança.

Para detalhes, consulte o [README](../README.md) e o [relatório de qualidade dos dados](qualidade_dados.md).
