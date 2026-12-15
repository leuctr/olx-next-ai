# Relatório de qualidade dos dados

## 1. Escopo e cobertura

A base do case contém 150.000 registros de comprovantes (XML, TXT e Excel) e 8.000 solicitações (CSV, Slack e e-mail). A estratégia adotada é preservar os dados de origem, padronizar os campos identificáveis e sinalizar inconsistências, sem descartar comprovantes por falta de padronização.

Contagens de pagamentos:

| Camada | Inicial | Após recuperação (15/12/2026) |
| --- | ---: | ---: |
| Silver | 149.909 | 150.000 |
| Gold | 149.157 (consolidação inicial) | 150.000 |

A Gold também contém 8.000 solicitações. A cobertura estrutural dos comprovantes atingiu 100%; isso não equivale a 100% de completude ou exatidão dos campos.

## 2. Recuperação de registros

Foram identificadas 91 rejeições na ingestão inicial:

| Origem e problema | Registros |
| --- | ---: |
| TXT — largura inválida | 64 |
| TXT — delimitador/estrutura inválida | 18 |
| XML — estrutura malformada ou incompleta | 9 |
| Total | 91 |

Os parsers foram ajustados para extrair campos identificáveis sem inventar valores. O conteúdo original permanece na Bronze; o status RECUPERACAO_PARCIAL e o motivo são propagados à Gold. Os 91 registros estão presentes na Gold.

### Completude dos registros recuperados

| Campo | XML (9) | TXT (82) | Total preenchido |
| --- | ---: | ---: | ---: |
| Protocolo | 6 | 15 | 21 |
| Favorecido | 5 | 0 | 5 |
| CNPJ | 6 | 74 | 80 |
| Valor | 5 | 73 | 78 |
| Data | 6 | 67 | 73 |
| Centro de custo | 3 | 33 | 36 |
| Área dona | 3 | 33 | 36 |
| Via | 0 | 0 | 0 |

Esses indicadores medem preenchimento, não exatidão. Os fragmentos recuperados não recebem autorização automática de acesso.

## 3. Consistência da Gold

| Status de consolidação | Comprovantes | % da base |
| --- | ---: | ---: |
| VIA_CANDIDATA | 119.949 | 79,97% |
| CHAVE_INCOMPLETA | 27.789 | 18,53% |
| EMPATE_VIA | 1.196 | 0,80% |
| PROTOCOLO_AMBIGUO | 975 | 0,65% |
| RECUPERACAO_PARCIAL | 91 | 0,06% |
| Total | 150.000 | 100% |

Percentuais arredondados individualmente. CHAVE_INCOMPLETA indica ausência de pelo menos um componente da chave lógica de agrupamento, não invalidez do comprovante.

### Campos ausentes nos registros com chave incompleta

| Origem | Registros | Protocolo | Data | Valor | CNPJ | Centro de custo | Forma |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| TXT | 11.449 | 278 | 9.653 | 413 | 1.024 | 558 | 0 |
| Excel | 2.829 | 297 | 624 | 368 | 1.094 | 507 | 0 |
| XML | 13.511 | 311 | 11.891 | 363 | 1.012 | 492 | 0 |
| Total | 27.789 | 886 | 22.168 | 1.144 | 3.130 | 1.557 | 0 |

Um registro pode apresentar mais de um campo ausente. A data de pagamento é a principal lacuna observada (22.168 registros). O diagnóstico não distingue definitivamente ausências na origem de falhas de conversão.

### Agrupamento de vias

Foram identificados 752 grupos lógicos com múltiplos comprovantes: 154 com vias distintas, 598 com vias repetidas e nenhum com via ausente dentro desses grupos. Os registros são preservados; a classificação não comprova por si só a identidade econômica dos pagamentos.

## 4. Impacto e tratamento

| Inconsistência | Impacto potencial | Tratamento |
| --- | --- | --- |
| Data, valor ou identificação ausente | Busca por esse campo pode não localizar o comprovante. | Utilizar outros critérios disponíveis e solicitar esclarecimento quando necessário. |
| Centro de custo ou área indeterminada | Não é possível confirmar a autorização. | Manter controle de acesso e encaminhar para análise humana. |
| Vias repetidas ou protocolo ambíguo | Risco de selecionar comprovante incorreto. | Preservar evidências e evitar envio sem correspondência inequívoca. |
| Recuperação parcial | Campos disponíveis podem ser insuficientes ou incertos. | Preservar rastreabilidade e exigir revisão para liberação. |

## 5. Conclusão e recomendação

O objetivo de cobertura estrutural foi atingido: 150.000 comprovantes e 8.000 solicitações na Gold. A qualidade das informações é tratada como característica da base, sem exigir saneamento integral como condição para o case.

Recomenda-se corrigir inconsistências confirmadas nos sistemas de origem e reprocessar as camadas para refletir as correções. A solução utiliza os campos disponíveis, respeitando as restrições de segurança. A efetividade desse tratamento nas decisões do agente deve ser medida na avaliação, sem presumir que cobertura estrutural implica acurácia.

Fonte dos indicadores: logs locais de reconstrução das camadas e consultas SQL de completude e agrupamento realizadas em 15/12/2026.
