# Organização do repositório

O projeto está organizado por responsabilidades, separando a engenharia de dados, a execução do agente de IA, os testes e a documentação.

## 1. Estrutura de pastas

```text
olx-next-ai/
├── dags/                    # Orquestração dos pipelines
│   ├── data_pipeline.py
│   └── payment_agent_pipeline.py
├── src/
│   ├── ingestion/           # Extração dos arquivos de origem
│   ├── transformation/      # Modelos SQL e catálogo DuckDB
│   │   ├── silver/
│   │   └── gold/
│   └── agent/               # Agente, consultas e validação
│       ├── agent.py
│       ├── retrieval.py
│       ├── llm.py
│       └── guardrails.py
├── prompts/                 # Instruções do agente
├── notebooks/               # Exploração e avaliação
├── tests/                   # Testes automatizados
├── docs/                    # Documentação técnica
├── data/                    # Dados locais, não versionados
│   ├── raw/
│   ├── bronze/
│   ├── silver/
│   ├── gold/
│   └── olx.duckdb
├── outputs/                 # Resultados locais, não versionados
├── requirements.txt
└── README.md
```

## 2. Arquitetura de dados

A solução utiliza a arquitetura medalhão, que organiza os dados em camadas progressivas de tratamento e enriquecimento.

```mermaid
flowchart LR
    R["Raw<br/>Arquivos originais"] --> B["Bronze<br/>Extração"]
    B --> S["Silver<br/>Padronização"]
    S --> G["Gold<br/>Enriquecimento"]
    G --> A["Agente de IA"]
```

### Raw — Dados de origem

Armazena os arquivos fornecidos pelo case sem modificações: comprovantes XML, TXT e Excel, solicitações CSV, Slack e e-mail, cadastros e política de atendimento.

É a referência para rastreabilidade e reprocessamento.

### Bronze — Extração

Transforma os arquivos de diferentes formatos em registros estruturados, armazenados em Parquet. Preserva informações de origem, como arquivo, posição do registro e aba da planilha, quando aplicável.

Nesta camada também são tratados problemas de leitura e registrados indicadores de qualidade e recuperação parcial.

**Principais tabelas:**

- `bronze.payments_xml`, `bronze.payments_txt`, `bronze.payments_excel`: comprovantes por formato.
- `bronze.requests_csv`, `bronze.requests_slack`, `bronze.requests_email`: solicitações por canal.
- `bronze.centros_custo`, `bronze.fornecedores`, `bronze.solicitantes`: cadastros de referência.

### Silver — Padronização

Unifica os registros de diferentes fontes e padroniza datas, valores monetários, CNPJs, nomes e formas de pagamento. Preserva os campos originais relevantes para rastreabilidade e sinaliza inconsistências sem inventar informações.

| Modelo | Finalidade |
| --- | --- |
| `silver.payments` | Comprovantes unificados e padronizados. |
| `silver.requests` | Solicitações unificadas. |
| `silver.centros_custo` | Cadastro de centros de custo padronizado. |
| `silver.fornecedores` | Cadastro de fornecedores padronizado. |
| `silver.solicitantes` | Cadastro de solicitantes padronizado. |

### Gold — Dados de consumo

Enriquece os dados com informações de negócio e disponibiliza as tabelas consultadas pelo agente de IA.

| Modelo | Finalidade | Registros |
| --- | --- | ---: |
| `gold.fct_payments` | Comprovantes, fornecedores, áreas responsáveis, restrições de acesso e identificação de vias. | 150.000 |
| `gold.fct_requests` | Solicitações, canais e identificação cadastral dos solicitantes. | 8.000 |

A Gold preserva todos os comprovantes, inclusive registros incompletos e diferentes vias. A autorização de acesso é aplicada pelo código do agente antes de disponibilizar os candidatos ao modelo.

Contagens confirmadas na execução local de 15/12/2026.

## 3. Organização do agente

| Componente | Responsabilidade |
| --- | --- |
| `agent.py` | Preparar o contexto da solicitação e coordenar a execução do agente. |
| `retrieval.py` | Consultar a Gold com filtros parametrizados e controle de acesso. |
| `llm.py` | Integrar o Gemini, executar o tool calling e registrar o consumo da API. |
| `guardrails.py` | Validar a identidade, as permissões e a decisão recomendada. |
| `prompts/payment_agent.xml` | Definir instruções, regras e formato da resposta. |

## 4. Pipelines

- `dags/data_pipeline.py`: executa a ingestão e constrói as camadas Bronze, Silver e Gold.
- `dags/payment_agent_pipeline.py`: busca solicitações, executa o agente, valida decisões e registra resultados.

As camadas são armazenadas em Parquet e disponibilizadas como views no catálogo local `data/olx.duckdb`. Os pipelines são executáveis em Python, sem dependência de um servidor Airflow.

Consulte o [README](../README.md) para instruções de execução, as [decisões de arquitetura](decisoes_arquitetura.md) para as justificativas técnicas e o [relatório de qualidade](qualidade_dados.md) para os indicadores da base.
