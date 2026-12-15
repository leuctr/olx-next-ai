# OLX Next AI — Agente de comprovantes de pagamento

Solução desenvolvida para o [case Next AI do Grupo OLX](https://public-html-3cbcc7.netlify.app/#desafio). O objetivo é reduzir o trabalho manual do Financeiro na localização de comprovantes, respeitando as permissões de acesso e encaminhando situações não resolvidas para atendimento humano.

## 1. Visão geral

O agente interpreta solicitações em texto livre, consulta os comprovantes disponíveis e recomenda uma ação:

| Ação | Resultado |
| --- | --- |
| `enviar` | Identificar o comprovante correto e autorizado. |
| `pedir_informacao` | Solicitar esclarecimentos quando os dados não permitem identificar o pagamento. |
| `escalar` | Encaminhar casos sem correspondência, sem autorização ou que exigem análise humana. |

A aplicação gera decisões e rascunhos de resposta. Não realiza envios de documentos nem dispara mensagens em canais reais.

## 2. Arquitetura

```mermaid
flowchart TD
    A["Comprovantes XML, TXT, Excel"] --> C["Bronze"]
    B["Pedidos CSV, Slack JSON, e-mail e cadastros"] --> C
    C --> D["Silver: normalização"]
    D --> E["Gold: enriquecimento e rastreabilidade"]
    E --> F["Agente Gemini"]
    F -->|"Tool calling"| G["Consulta parametrizada + autorização"]
    G --> E
    G -->|"Evidências autorizadas"| F
    F --> H["Guardrails determinísticos"]
    H --> I["Auditoria e predições"]
    H --> J["Recomendação de atendimento humano"]
```

- **Python:** ingestão, orquestração, integração com o modelo e validação.
- **DuckDB, SQL e Parquet:** processamento analítico local, sem infraestrutura de banco externa.
- **Gemini:** interpretação semântica da solicitação e decisão baseada em evidências.
- **Tool calling:** consultas controladas por parâmetros, sem acesso do modelo a SQL livre.
- **Guardrails:** validação independente da decisão do modelo.
- **Jupyter:** exploração, diagnóstico e avaliação reproduzível.

Os arquivos em `dags/` são orquestradores Python executáveis localmente; não exigem Apache Airflow.

## 3. Organização do projeto

```text
olx-next-ai/
├── dags/
│   ├── data_pipeline.py
│   └── payment_agent_pipeline.py
├── src/
│   ├── ingestion/
│   ├── transformation/
│   │   ├── silver/
│   │   ├── gold/
│   │   └── run_models.py
│   └── agent/
│       ├── agent.py
│       ├── retrieval.py
│       ├── llm.py
│       └── guardrails.py
├── prompts/
│   └── payment_agent.xml
├── notebooks/
│   └── 11_avaliacao_agente.ipynb
├── tests/
├── docs/
│   ├── decisoes_arquitetura.md
│   ├── qualidade_dados.md
│   ├── organizacao_repositorio.md
│   ├── testes_automatizados.md
│   ├── registro_uso_ia.md
│   └── estimativa_custos.md
├── data/                     # local, não versionado
│   ├── raw/base_candidato/
│   ├── bronze/
│   ├── silver/
│   ├── gold/
│   └── olx.duckdb
├── outputs/                  # local, não versionado
├── requirements.txt
└── README.md
```

## 4. Como executar

### 4.1 Ambiente

Ambiente de desenvolvimento utilizado: Python 3.14.2, VS Code/GitHub Codespaces.

```bash
git clone https://github.com/leuctr/olx-next-ai.git
cd olx-next-ai
# Durante o desenvolvimento, utilizar a branch da implementação:
git checkout feature/silver-payments

python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

No Windows (PowerShell), a ativação do ambiente é `.venv\Scripts\Activate.ps1`.

### 4.2 Base de dados

Baixe o ZIP disponibilizado na página oficial do case. Extraia o conteúdo de forma que a estrutura local fique assim:

```text
data/raw/base_candidato/
├── comprovantes/
│   ├── xml/
│   ├── txt/
│   └── excel/
├── pedidos/
├── treino/
├── centros_de_custo.xlsx
├── dicionario_layouts.md
└── politica_atendimento.md
```

A base não acompanha este repositório. Não versione o ZIP, arquivos extraídos, banco local ou resultados de auditoria.

### 4.3 Construção das camadas

```bash
python dags/data_pipeline.py
```

O comando executa a ingestão dos formatos de entrada e, em seguida, os modelos Silver e Gold. O catálogo local é disponibilizado em `data/olx.duckdb`.

Para reconstruir somente as transformações após alterações de SQL:

```bash
python src/transformation/run_models.py silver
python src/transformation/run_models.py gold
```

### 4.4 Testes sem API

```bash
python -m unittest discover -s tests -v
```

Os testes de integração do agente utilizam DuckDB em memória e respostas simuladas do modelo. Não exigem credenciais nem consomem tokens. Cobrem autorização, ambiguidade, seleção de vias, proteção de dados bancários, busca por valores aproximados e recuperação parcial de TXT e XML. Na execução local de 15/12/2026, os 13 testes passaram em 1,060 segundo. Consulte o [relatório de testes automatizados](docs/testes_automatizados.md).

### 4.5 Configuração da API

Configure `GEMINI_API_KEY_LLM` (ou `GEMINI_API_KEY`) como variável de ambiente ou segredo do Codespaces. Não insira o valor em scripts, notebooks ou commits.

O modelo padrão da implementação é `gemini-3.5-flash-lite`; a variável opcional `GEMINI_MODEL` permite configurar outro identificador compatível com a API. Utilize a mesma configuração ao retomar uma avaliação.

A execução com o provedor externo pressupõe autorização de uso dos dados. Confira também os limites e as condições de tratamento de dados do provedor.

### 4.6 Avaliação do agente

Execute primeiro uma amostra pequena dos pedidos rotulados:

```bash
python dags/payment_agent_pipeline.py --gemini --authorized-data --treino --limit 20
```

Para avaliar os 200 pedidos do conjunto de desenvolvimento, do início:

```bash
python dags/payment_agent_pipeline.py --gemini --authorized-data --treino --limit 200
```

Caso a execução seja interrompida, retome **a mesma configuração** com:

```bash
python dags/payment_agent_pipeline.py --gemini --authorized-data --treino --limit 200 --resume
```

Alternativamente, utilize `notebooks/11_avaliacao_agente.ipynb`, selecionando o kernel do ambiente virtual. Configure `LIMIT` e `RESUME` na célula de execução. Não execute o notebook e o pipeline simultaneamente.

A execução sem retomada substitui o checkpoint da versão atual. Preserve uma cópia local se precisar comparar experimentos.

## 5. Engenharia e qualidade dos dados

A base oficial contém 150 mil registros de comprovantes e 8 mil solicitações. Os formatos de origem apresentam divergências estruturais e de representação.

| Camada | Responsabilidade |
| --- | --- |
| Raw | Preservar os arquivos fornecidos. |
| Bronze | Extrair registros, identificar origem e registrar rejeições de parsing. |
| Silver | Padronização de datas, valores, CNPJ, nomes e formas de pagamento, preservando os campos originais para garantir rastreabilidade e apoiar a interpretação dos dados pela IA. |
| Gold | Enriquecer pagamentos e solicitações com cadastros, grupos de pagamento, vias e indicadores de consistência. |

A arquitetura atual preserva todas as linhas extraídas de pagamentos, inclusive vias anteriores e chaves incompletas. O agrupamento lógico não elimina comprovantes.

Na execução inicial foram extraídos 149.909 registros de pagamentos e 8.000 solicitações. Foram identificadas 91 rejeições estruturais: 64 TXT com largura inválida, 18 TXT com estrutura inválida (12 delimitados por ponto e vírgula e 6 por pipe) e 9 XML malformados.

A ingestão foi ajustada para recuperar campos identificáveis, preservar o conteúdo original na Bronze e propagar o status `RECUPERACAO_PARCIAL` e o motivo da recuperação até a Gold. Campos indeterminados permanecem nulos; registros parcialmente recuperados exigem revisão humana para liberação do comprovante.

### Reconciliação validada em 15/12/2026

| Indicador | Inicial | Após recuperação |
| --- | ---: | ---: |
| Pagamentos na Silver | 149.909 | 150.000 |
| Pagamentos na Gold | 149.157 (V1 consolidada) | 150.000 |
| Solicitações na Gold | 8.000 | 8.000 |
| Cobertura estrutural de pagamentos na Silver | 99,94% | 100% |

As contagens de Silver e Gold foram confirmadas na execução local. A cobertura estrutural integral não implica completude ou exatidão de todos os campos: a validação individual dos 91 registros recuperados permanece pendente.

## 6. Funcionamento do agente

1. Buscar a solicitação e verificar a identificação cadastral do solicitante.
2. Fornecer ao modelo o texto, contexto temporal, área e política de atendimento.
3. Interpretar os critérios de busca e consultar a Gold por meio da ferramenta `buscar_comprovantes`.
4. Retornar somente candidatos autorizados, preservando a contagem de correspondências para não ocultar ambiguidades.
5. Permitir refinamentos de busca por fornecedor, protocolo, CNPJ, data e valor.
6. Receber a decisão estruturada do modelo e submetê-la a validação determinística.
7. Registrar a decisão original, decisão final, intervenções, consultas e consumo da API.

A busca contempla similaridade textual e tolerância explícita para valores aproximados. A política é carregada do arquivo local fornecido no case. O modelo não recebe o gabarito como contexto.

## 7. Segurança e intervenção humana

O controle de acesso é executado em código antes de retornar candidatos ao modelo e novamente antes de aprovar uma recomendação de envio.

- Folha de pagamento: acesso restrito a RH e Finanças, conforme a política.
- Demais pagamentos: acesso condicionado à área responsável.
- Identidade ou autorização não confirmada: encaminhamento para análise.
- Pagamentos ambíguos: esclarecimento antes da recomendação de envio.
- Dados bancários completos: excluídos dos campos retornados pela ferramenta.
- Respostas finais: mensagens controladas, sem alegar envio efetivo.

Inconsistências em campos opcionais não equivalem automaticamente à falta de autorização. Conflitos de identificação e de vias ainda exigem resolução segura.

O fluxo recomenda a atuação humana; a integração com filas reais de atendimento e a revisão efetiva por operadores não fazem parte da implementação atual. A conformidade integral com a política deve ser demonstrada pelos testes e resultados finais, não presumida apenas pela arquitetura.

## 8. Resultados e avaliação

O conjunto de desenvolvimento contém 200 solicitações rotuladas. Os 7.800 pedidos restantes são reservados à geração das predições finais.

A avaliação compara a decisão original do modelo e a decisão após os guardrails, medindo cobertura, acurácia por ação, correspondência de protocolo e arquivo, intervenções e consumo de tokens.

Baseline inicial (V1): 103 acertos em 195 execuções válidas (52,8%), com 15 envios completos corretos e nenhum envio em casos cujo gabarito exigia escalonamento. Foram utilizados dois modelos durante essa execução, portanto a métrica não representa uma avaliação isolada de um único modelo. Ausência de envios em casos de escalonamento não comprova, por si só, ausência de toda violação de acesso.

A avaliação V2 está em andamento. Como os 200 exemplos orientam o desenvolvimento, não constituem um conjunto de teste independente.

### Arquivos gerados

| Arquivo local | Finalidade |
| --- | --- |
| `outputs/evaluation/agent_audit.parquet` | Auditoria da V1. |
| `outputs/evaluation/evaluation_results.csv` | Comparação da V1 com o gabarito. |
| `outputs/evaluation_v2/agent_audit.parquet` | Checkpoint e auditoria da V2. |
| `outputs/evaluation_v2/evaluation_results.csv` | Métricas e comparação individual da V2. |

A entrega final deverá conter `predicoes.csv` com exatamente 7.800 pedidos únicos, excluindo o conjunto rotulado, e as colunas:

```csv
Id_pedido,acao,Protocolo,Arquivo,Justificativa,resposta_rascunho
```

**Status:** o pipeline atual possui exportação parcial; a seleção exclusiva dos 7.800 pedidos, execução integral e validação do arquivo final ainda estão pendentes. Não utilize a exportação parcial como entrega definitiva.

## 9. Consumo e escalabilidade

O provedor registra tokens de entrada e saída, número de chamadas e duração das solicitações. Há intervalo mínimo de cinco segundos entre chamadas de uma instância do provedor, novas tentativas para falhas transitórias e checkpoints para retomada.

A execução sequencial e as cotas da API são limitações para o processamento integral. A [estimativa de custos](docs/estimativa_custos.md) utiliza o consumo observado na avaliação inicial e será atualizada após a avaliação final. Os contadores locais não substituem o faturamento do provedor.

## 10. Documentação complementar

- [Organização do repositório e camadas de dados](docs/organizacao_repositorio.md)
- [Decisões de arquitetura (ADRs)](docs/decisoes_arquitetura.md)
- [Relatório de qualidade dos dados](docs/qualidade_dados.md)
- [Testes automatizados](docs/testes_automatizados.md)
- [Registro do uso de IA](docs/registro_uso_ia.md)
- [Estimativa de custos da LLM](docs/estimativa_custos.md)

## 11. Escopo e próximos passos

**Implementado:** ingestão multiformato, transformações SQL, catálogo analítico, agente com tool calling, controle de acesso, guardrails, checkpoints, auditoria e avaliação rotulada.

**Em desenvolvimento:** validação V2, validação dos campos recuperados nos 91 registros, processamento final e atualização da estimativa de custos com a avaliação final.

**Fora do escopo atual:** integração real com Slack, e-mail ou Drive; envio automático de documentos; interface de atendimento; infraestrutura de produção e monitoramento contínuo.

Antes de publicar o repositório, revisar todos os arquivos rastreados, outputs de notebooks e histórico de commits para evitar a exposição de dados e credenciais.

### Avaliação final da V3

A avaliação dos 200 pedidos rotulados com GPT-6 Luna atingiu **91,5% de acurácia da ação final (183/200)**, sem falhas de execução. Consulte o [relatório de avaliação](docs/avaliacao_acuracia.md) para a matriz de confusão, métricas de envio e consumo de tokens. A avaliação não inclui os 7.800 pedidos sem gabarito.
