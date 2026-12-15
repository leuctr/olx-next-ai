# Evolução do agente — V1, V2 e V3

## Comparativo das versões

| Componente | V1 | V2 | V3 |
| --- | --- | --- | --- |
| Dados | Consolidação inicial dos comprovantes. | Preservação dos registros e recuperação parcial de arquivos malformados. | Normalização dos protocolos na identificação lógica dos pagamentos, preservando os valores originais. |
| Busca | Consultas iniciais com filtros mais restritivos. | Busca aproximada de fornecedores, tolerância monetária e refinamento dos critérios. | Busca de protocolos independentemente da pontuação e melhor distinção entre pagamentos e vias. |
| Prompt | Instruções iniciais de atendimento. | Contexto da solicitação, política, autorização e refinamento de consultas. | Orientações mais explícitas sobre ambiguidade, vias e uso de evidências fornecidas pelo solicitante. |
| Guardrails | Controles iniciais de segurança. | Validação mais detalhada de autorização, evidências e seleção de vias. | Aceitação de protocolos equivalentes e solicitação de esclarecimento em situações de ambiguidade comprovada, sem relaxar a autorização. |
| LLM | Gemini. | Gemini. | GPT-6 Luna na avaliação final e na produção. |

## Resultados

| Avaliação | Acurácia da ação final | Cobertura |
| --- | ---: | --- |
| V1 | 52,8% | 103 acertos em 195 execuções válidas |
| V2 | 82,5% | 165/200 |
| V3 — Gemini + GPT | 85,5% | 171/200 |
| V3 — exclusivamente GPT-6 Luna | **91,5%** | **183/200** |

A evolução observada foi de 29,7 pontos percentuais entre V1 e V2 e de 9 pontos percentuais entre V2 e V3 final, totalizando **38,7 pontos percentuais**. A V1 teve cobertura incompleta; as demais avaliações contemplaram os 200 pedidos rotulados.

## Por que a V3 apresentou melhor desempenho?

- **Normalização dos protocolos:** representações com e sem pontuação passaram a ser tratadas como equivalentes na busca e na validação. A chave lógica continua considerando os demais atributos do pagamento para evitar agrupamentos indevidos.
- **Identificação de vias:** a busca e o prompt passaram a distinguir melhor múltiplos comprovantes de múltiplos pagamentos. A seleção da via mais recente permanece sujeita aos controles de segurança.
- **Tratamento de ambiguidade:** quando as consultas comprovam a existência de pagamentos distintos, integralmente autorizados e sem truncamento, uma tentativa inadequada de envio pode ser convertida em pedido de informações, em vez de escalonamento automático.
- **Refinamento das consultas:** o prompt passou a orientar buscas pelos elementos distintivos do fornecedor e pelos critérios efetivamente fornecidos, evitando filtros inventados.
- **Mudança de modelo:** a adoção do GPT-6 Luna permitiu concluir a avaliação com 200 pedidos utilizando um único modelo, mantendo a arquitetura, as ferramentas e as regras da V3.

## Aprendizados

A V2 já atingia 82,5% antes da adoção da OpenAI, evidenciando a importância da engenharia de dados, da recuperação de evidências e da validação determinística. A melhoria não se resume à troca da LLM.

Na V3 final, o agente acertou 84% das decisões de envio, 98% das decisões de escalonamento e 100% das decisões de solicitar informações. Não houve recomendações de envio em pedidos cujo gabarito exigia outra ação. Entretanto, apenas 70 dos 100 pedidos de envio tiveram ação, protocolo e arquivo integralmente corretos.

Os guardrails preservam a segurança e registram decisões bloqueadas, permitindo investigar causas de erros e orientar melhorias futuras.

## Limitações da comparação

As versões diferem em dados, consultas, prompt, guardrails e modelo. Não foi realizado um experimento de ablação que permita atribuir uma parcela exata do ganho a cada alteração. Os 200 pedidos rotulados também orientaram as melhorias; o resultado não representa uma validação independente sobre os 7.800 pedidos sem gabarito.

## Referências

- [Avaliação de acurácia](avaliacao_acuracia.md)
- [Decisões de arquitetura](decisoes_arquitetura.md)
- [Qualidade dos dados](qualidade_dados.md)
- [Registro do uso de IA](registro_uso_ia.md)
