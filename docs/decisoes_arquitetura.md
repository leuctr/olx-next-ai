# Decisões de arquitetura

Este documento registra as escolhas da solução para o case OLX Next AI, suas justificativas, alternativas possíveis e consequências. As alternativas abaixo são comparações de desenho arquitetural, não resultados de benchmarks executados.

## ADR-01 — Processamento analítico local com DuckDB e Parquet

**Decisão:** utilizar Python, SQL, DuckDB e arquivos Parquet para ingestão, transformação e consulta dos comprovantes.

**Justificativa:** o volume do case (150 mil registros de comprovantes e 8 mil solicitações) permite uma solução analítica local, reproduzível e sem dependência de provisionamento de banco de dados.

**Alternativas:** PostgreSQL com serviço dedicado; data warehouse gerenciado; processamento exclusivamente em memória com pandas.

**Consequências:** menor complexidade operacional e facilidade de inspeção via SQL. DuckDB possui restrições de concorrência entre processos leitores e escritores; a reconstrução das camadas não deve ocorrer durante a avaliação do agente. Em produção, a escolha deve ser reavaliada conforme concorrência, disponibilidade e volume.

## ADR-02 — Separação em Bronze, Silver e Gold

**Decisão:** preservar os arquivos originais na Raw, extrair os registros na Bronze, normalizar na Silver e enriquecer na Gold.

**Justificativa:** separar problemas de parsing, padronização e regras de negócio, permitindo rastrear cada comprovante até arquivo, aba e posição de origem.

**Alternativas:** tratar diretamente os arquivos de origem a cada solicitação; manter uma única tabela já transformada.

**Consequências:** maior rastreabilidade, possibilidade de reprocessamento e testes por camada, ao custo de etapas e armazenamento adicionais.

## ADR-03 — Preservação de registros e vias

**Decisão:** manter uma linha por comprovante na Gold. O identificador lógico do pagamento agrupa vias relacionadas sem eliminar os registros de origem. Campos originais coexistem com campos normalizados.

**Justificativa:** inconsistências de qualidade não devem causar perda silenciosa de evidências. A consolidação antecipada da primeira versão reduziu o número de linhas disponíveis para consulta. A recuperação de registros TXT e XML malformados permite manter também evidências parciais.

**Alternativas:** deduplicar definitivamente pela chave do pagamento; descartar registros incompletos; armazenar apenas os campos normalizados.

**Consequências:** as contagens locais de Silver e Gold foram reconciliadas em 150.000 comprovantes em 15/12/2026. A completude e exatidão dos campos recuperados ainda exigem validação. Registros parcialmente recuperados são sinalizados e não têm autorização automática; seu conteúdo bruto permanece na Bronze, fora da resposta da ferramenta ao modelo. Agrupamentos e seleção de via devem ser validados para evitar confundir pagamentos distintos.

## ADR-04 — Tool calling para recuperação de comprovantes

**Decisão:** disponibilizar ao modelo uma ferramenta de busca parametrizada sobre a Gold, com filtros de protocolo, fornecedor, CNPJ, data e valor.

**Justificativa:** a interpretação da linguagem natural é responsabilidade da IA; a recuperação dos registros financeiros utiliza dados estruturados. A ferramenta permite refinamento, similaridade de nomes e tolerância explícita de valores aproximados, sem permitir SQL livre.

**Alternativas:** RAG baseado em embeddings de todos os comprovantes; text-to-SQL irrestrito; regras fixas para interpretar todas as solicitações.

**Consequências:** controle sobre consultas, acesso e evidências retornadas. A recuperação depende da qualidade dos filtros e da normalização. A similaridade textual não garante correspondência correta, e a busca pode omitir registros com campos nulos. Os limites de candidatos e rodadas evitam consultas excessivas, mas podem exigir esclarecimento ou escalonamento.

## ADR-05 — Separação entre decisão semântica e segurança determinística

**Decisão:** utilizar o Gemini para interpretar pedidos, realizar consultas e propor a ação; aplicar autorização em código antes de expor candidatos e validar novamente a recomendação de envio.

**Justificativa:** o modelo agrega capacidade de interpretação, mas não deve ser a autoridade final sobre permissões financeiras. A autorização utiliza a identificação cadastral, a área responsável e as restrições da política de atendimento.

**Alternativas:** delegar todas as regras ao prompt; substituir a interpretação do modelo por uma árvore de decisão inteiramente fixa.

**Consequências:** maior previsibilidade das verificações de acesso, com possibilidade de falsos bloqueios. A política é carregada do arquivo fornecido no case. Identidade ou autorização não confirmada, conflitos de vias e correspondências não inequívocas exigem tratamento seguro. A conformidade integral depende dos testes e da avaliação final; a arquitetura não representa garantia absoluta contra erros.

## ADR-06 — Agente único com intervenção humana recomendada

**Decisão:** um agente com tool calling, seguido de validação determinística, recomenda enviar, pedir informação ou escalar.

**Justificativa:** o problema possui um fluxo delimitado, que não exige uma arquitetura multiagente. Situações ambíguas ou sem autorização não precisam ser resolvidas por inferência.

**Alternativas:** múltiplos agentes especializados; chatbot integrado a Slack e e-mail; automação direta de envio.

**Consequências:** menos componentes, menor complexidade de depuração e clareza de responsabilidades. O sistema produz recomendações e rascunhos; não envia documentos nem integra uma fila humana real. Uma implantação operacional exigiria integração, gestão de identidade, controle de acesso aos arquivos e monitoramento.

## ADR-07 — Orquestração Python e checkpoints

**Decisão:** separar o pipeline de dados do pipeline do agente em orquestradores Python executáveis localmente. Persistir a auditoria após cada pedido e permitir retomada das avaliações rotuladas.

**Justificativa:** reconstruir dados e executar inferência têm ciclos e custos diferentes. Checkpoints reduzem reprocessamento após falhas de API ou interrupções.

**Alternativas:** Airflow ou outro orquestrador externo; notebook monolítico; execução sem persistência intermediária.

**Consequências:** baixo custo de infraestrutura e execução reproduzível. A solução não possui agendamento, processamento distribuído ou garantia de retomada consistente entre versões diferentes. O intervalo mínimo entre chamadas e as tentativas de recuperação de falhas reduzem pressão sobre a API, mas não eliminam cotas. A estratégia de processamento dos 7.800 pedidos finais ainda precisa ser concluída.

## ADR-08 — Avaliação rotulada e auditoria

**Decisão:** comparar decisões originais e finais com os 200 pedidos rotulados, registrando intervenções, referências de comprovantes, consumo e duração.

**Justificativa:** distinguir erros de interpretação, recuperação e validação, além de medir o efeito dos guardrails.

**Alternativas:** inspeção manual de poucos exemplos; medir somente a ação final; enviar o gabarito como contexto do agente.

**Consequências:** permite comparação de versões e análise de falhas sem disponibilizar o gabarito ao modelo. Os 200 exemplos são utilizados no desenvolvimento e não constituem teste independente. A avaliação inicial misturou modelos, portanto não é uma comparação isolada de modelos. Resultados finais e testes adicionais permanecem pendentes.

## Referências internas

- [README](../README.md)
- [Pipeline de dados](../dags/data_pipeline.py)
- [Pipeline do agente](../dags/payment_agent_pipeline.py)
- [Consulta parametrizada](../src/agent/retrieval.py)
- [Guardrails](../src/agent/guardrails.py)
- [Prompt do agente](../prompts/payment_agent.xml)
- [Testes de integração](../tests/test_agent_integration.py)
