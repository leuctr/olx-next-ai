# Registro do uso de IA

## Ferramentas utilizadas

| Ferramenta | Aplicação |
| --- | --- |
| ChatGPT | Apoio à implementação de código Python e SQL, revisão de parsers, testes automatizados, análise de resultados e documentação. |
| Gemini | Interpretação das solicitações de comprovantes, consultas via tool calling e geração de decisões e rascunhos de resposta. |

| OpenAI (GPT-6 Luna) | Provedor final do agente, utilizado para a avaliação dos 200 pedidos e geração das 7.800 predições. |

## Decisões técnicas e participação da IA

As decisões arquiteturais foram conduzidas pelo candidato. A IA foi utilizada como ferramenta de apoio à implementação, discussão técnica e revisão, e não como responsável autônoma pelo projeto.

| Tema | Origem e decisão |
| --- | --- |
| Arquitetura Bronze, Silver e Gold | Proposta pelo candidato para separar extração, padronização e enriquecimento. A IA apoiou a implementação. |
| Separação dos pipelines | Definida pelo candidato para distinguir o processamento de dados da execução do agente. |
| Fluxo do agente | A proposta inicial da IA foi rejeitada. O candidato definiu o fluxo de busca da solicitação, interpretação e consulta pelo agente, validação determinística, persistência e exportação. |
| Tool calling | Escolha defendida pelo candidato para permitir que o modelo consulte evidências conforme a interpretação de cada solicitação. |
| Consolidação da Gold | A consolidação antecipada foi questionada pelo candidato e revisada para preservar todas as vias e registros. |
| Registros malformados | O candidato rejeitou a exclusão de registros por problemas de qualidade. A IA apoiou a recuperação parcial e a preservação da rastreabilidade. |
| Escopo do saneamento | O candidato rejeitou o aprofundamento desnecessário das inconsistências cadastrais, priorizando a documentação, o tratamento operacional e a recomendação de correção na origem. |
| Implementação e testes | Código e cenários de teste desenvolvidos com apoio do ChatGPT, executados e acompanhados pelo candidato no Codespaces. |
| Avaliação do agente | Análise colaborativa dos resultados, com identificação de problemas de recuperação, contexto de autorização e validação das decisões. |
| Frequência de execução e projeção de custos | Proposta pelo candidato: três execuções diárias, às 09h, 13h30 e 16h, com 1.000 solicitações por lote. A IA apoiou apenas o cálculo e a documentação da estimativa em dólares e reais. |

| Migração de provedor | Após limitações de cota do Gemini, candidato autorizou a integração OpenAI e validou a execução. A IA apoiou o adaptador, paralelismo, checkpoints e controle preventivo de custos. |

## Exemplos de instruções durante o desenvolvimento

Trechos representativos das solicitações do candidato ao ChatGPT:

- "a gold tem que receber todos os dados" — direcionamento para preservar registros mesmo diante de inconsistências.
- "não foque em trocar de modelo, preciso entender as melhorias" — priorização da investigação de contexto, recuperação e regras de decisão.
- "a correção normalmente é feita na fonte e reprocessado para refletir" — definição do limite de saneamento e recomendação de tratamento na origem.

O prompt operacional do agente está versionado em [prompts/payment_agent.xml](../prompts/payment_agent.xml). Ele estabelece a função do agente, o contexto da solicitação, as regras de consulta e segurança e o contrato de resposta estruturada.

## Revisão e validação

O candidato executou os pipelines e os testes no ambiente local, acompanhou a avaliação dos pedidos rotulados e direcionou os ajustes a partir dos resultados. A recuperação dos registros foi confirmada pela contagem de 150.000 comprovantes na Silver e na Gold. Os 16 testes automatizados passaram na execução de 15/12/2026, utilizando dados sintéticos e respostas simuladas do modelo.

A avaliação de desempenho da LLM é uma etapa distinta dos testes automatizados. O gabarito dos 200 pedidos é utilizado para avaliação, não como contexto do agente.

O uso de IA acelerou a implementação e a documentação, mantendo as decisões técnicas, a definição do escopo e a validação sob responsabilidade do candidato.

A versão final com GPT-6 Luna atingiu 91,5% de acurácia da ação nos 200 pedidos rotulados. A produção gerou os 7.800 pedidos não rotulados; não há gabarito para medir sua acurácia.

## Referências

- [Decisões de arquitetura](decisoes_arquitetura.md)
- [Relatório de qualidade dos dados](qualidade_dados.md)
- [Testes automatizados](testes_automatizados.md)
