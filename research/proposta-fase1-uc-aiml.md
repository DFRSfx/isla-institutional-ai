# Proposta de Projeto Aplicado (1.ª Fase Intermédia) — ISLA Institutional AI Agent

**Unidade Curricular:** Inteligência Artificial e Machine Learning (2.º Ciclo — Mestrados em Engenharia Informática / Engenharia de Tecnologias e Sistemas Web)  
**Instituição:** ISLA — Instituto Politécnico de Gestão e Tecnologia (Gaia) | Ano Letivo 2026/2027  
**Docente:** Prof. Jorge Duque  
**Tipo de Trabalho:** Projeto aplicado (Individual)  
**Entregável:** 1.ª Fase Intermédia — Proposta e Planeamento (20%) | Data: **15/12/2026**  
**Tema:** Proposta alternativa enquadrada nos eixos *LLM, Tool Calling, Engenharia de Prompts, RAG e IA Generativa* (ligação direta aos Temas 10 e 16)

---

## Parte I — Componente Teórica e Fundamentação

### Resumo
As instituições de ensino superior mantêm informação científica e administrativa dispersa por sistemas heterogéneos, dificultando a produção de análises fiáveis, auditáveis e conformes com exigências de privacidade. Este projeto propõe o **ISLA Institutional AI Agent**, uma arquitetura híbrida em Python que combina **Modelos de Linguagem Locais (LLM *on-premise*)**, ***tool calling* determinístico sobre SQL/PostgreSQL** e **Retrieval-Augmented Generation (RAG) semântico local** para responder em linguagem natural a questões sobre a produção científica institucional.

Seguindo a metodologia **CRISP-DM**, o sistema integra a API do Portal Científico do ISLA (6.496 registos bibliográficos) com o ficheiro de docentes/estudantes da intranet (121 registos), impondo controlo de acessos por perfil (**RBAC**), resolução determinística de entidades e rastreabilidade por *snapshot*. Num *benchmark* preliminar reproduzível com 10 cenários de *ground truth* e 4 configurações locais (*Determinístico*, `qwen3:4b`, `qwen2.5:7b` e `qwen3:8b`), a arquitetura completa com `qwen2.5:7b` atingiu **10/10 cenários corretos**, **100,0% de exatidão numérica**, **100,0% de citação de fontes**, **0,0% de afirmações não fundamentadas**, **0 fugas RBAC** e **10,50s de latência média** em GPU local (RTX 4070 8 GB). O modelo de *embeddings* locais (`nomic-embed-text`) indexou **100% (6.496/6.496)** das publicações em 91,1s para descoberta temática.

**Palavras-chave:** Agentes LLM; *Tool Calling*; *Retrieval-Augmented Generation* (RAG); CRISP-DM; Privacidade e RBAC.

---

### 1. Introdução
- **Contexto e Motivação:** No ISLA Gaia, responder a perguntas institucionais frequentes — quer quantitativas (*"produção científica da EST nos últimos cinco anos, docentes mais produtivos e evolução anual"*) quer temáticas (*"que docentes investigam inteligência artificial na educação?"*) — exige cruzar manualmente a API do Portal Científico (Scopus, WoS, Ciência Vitae, citações, quartis) com folhas Excel internas da intranet (escola, categoria `Teacher`/`Student`, grau académico). Este processo manual é lento, propenso a inconsistências de identificadores e difícil de auditar.
- **Problema de Investigação:** Modelos de linguagem isolados alucinam números, não têm acesso a dados privados atualizados e não garantem controlo de acessos (*row-level* e *field-level* RBAC). Por outro lado, o RAG vetorial clássico falha em agregações exatas e contagens sobre tabelas extensas.
- **Questão de Investigação:** *Em que medida uma arquitetura híbrida baseada em LLM local on-premise, tool calling determinístico sobre SQL e RAG semântico consegue interpretar pedidos institucionais (incluindo pedidos ambíguos) e produzir respostas e relatórios exatos, rastreáveis e seguros em conformidade com o RGPD e a Diretiva NIS2?*
- **Objetivos Mensuráveis:**
  1. **Exatidão numérica (100%):** eliminar cálculos aritméticos realizados pelo LLM, delegando-os integralmente em SQL/Python determinístico.
  2. **Segurança e Privacidade (0 fugas RBAC):** aplicar autorização por perfil (`admin`, `direction`, `faculty`, `student`) no backend antes de qualquer dado chegar ao modelo, executando inferência 100% local.
  3. **Rastreabilidade e Abstenção (0% afirmações não fundamentadas):** associar cada resposta a versões/hashes de *snapshots* e exigir clarificação quando o pedido ou o nome do docente for ambíguo.
  4. **Descoberta Temática (100% cobertura vetorial):** indexar as publicações sincronizadas com *embeddings* locais para pesquisa semântica por tópico.
  5. **Aplicação em EI / ETSW:** disponibilizar uma aplicação web completa (FastAPI + PostgreSQL 16 + React/TypeScript + Docker + Ollama) com exportação reproduzível em PDF e Excel (7 folhas).

---

### 2. Estado da Arte e Comparação de Abordagens
A revisão bibliográfica detalhada encontra-se em [revisao-bibliografica-inicial.md](literature-review/revisao-bibliografica-inicial.md), articulando *Tool-Augmented LLMs* (**ReAct**, Yao et al., 2023; **Toolformer**, Schick et al., 2023), **RAG** (Lewis et al., 2020), desambiguação de autores em bibliometria e conformidade europeia (**RGPD** e **Diretiva NIS2**).

| Abordagem | Métodos / Modelos | Dados Utilizados | Métricas Principais | Limitações Identificadas |
| :--- | :--- | :--- | :--- | :--- |
| **1. LLM Isolado (Paramétrico)** | Prompting direto sem ferramentas externas (Baseline A) | Apenas conhecimento pré-treinado | Exatidão numérica (`0%` em dados internos), alucinação | Sem acesso a dados privados/recentes; inventa métricas e fontes |
| **2. RAG Vetorial Clássico** | *Chunking* + *embeddings* + top-*k* cosseno (Lewis et al., 2020) | Texto não estruturado / fragmentos JSON | Recuperação (*recall@k*), fidelidade, latência | Recuperação parcial (top-*k*) falha contagens exatas (ex.: 73 publicações), médias e RBAC granular |
| **3. Agente Monofonte (*Tool Calling*)** | ReAct / *Function Calling* ligado a 1 API externa (Baseline B) | Apenas API do Portal Científico | Exatidão na fonte única (`71,4%`), uso de ferramentas | Sem atributos orgânicos internos (`Teacher`/`Student`, grau, escola local); expõe nomes não validados |
| **4. Arquitetura Híbrida Proposta (ISLA AI)** | **Router rápido + *Tool Calling* SQL + RAG local (`nomic-embed-text`) + LLM local (`qwen2.5:7b`)** | **PostgreSQL 16 (API Portal + Excel Intranet) + *embeddings* locais** | **100% exatidão SQL, 0 fugas RBAC, 0% não fundamentadas, 10,50s latência média** | Depende da qualidade de sincronização das fontes e de capacidade GPU/VRAM local (8 GB) |

---

### 3. Enquadramento Técnico e Ligação à UC
O projeto mobiliza diretamente os conteúdos de **Inteligência Artificial e Machine Learning**:
- **Representação Semântica e *Embeddings*:** geração de vetores densos L2-normalizados (768 dimensões via `nomic-embed-text`) e cálculo de similaridade por produto interno/cosseno em espaço vetorial para recuperação temática (RAG).
- **Modelos Generativos (*Transformers* / LLMs) e *Tool Calling*:** avaliação comparativa de arquiteturas e escalas de parâmetros (`qwen3:4b`, `qwen2.5:7b`, `qwen3:8b`) em tarefas estruturadas de seleção de ferramentas, síntese em português europeu e abstenção.
- **Engenharia de Prompts e Guardrails:** definição de *system prompts* restritivos, compactação de contexto para janelas de 6.144 tokens, remoção de blocos de raciocínio (`<think>`) e bloqueio automático de respostas numéricas sem suporte de ferramenta SQL.
- **Avaliação Experimental Rigorosa:** comparação controlada face a *baselines* com separação estrita de dados sintéticos reprodutíveis vs. dados reais de produção.

---

### 4. Riscos, Privacidade, Ética e Responsabilidade
- **Privacidade e RGPD:** os registos de docentes incluem emails institucionais, identificadores Ciência Vitae, classificações e observações internas. Todo o armazenamento reside em PostgreSQL local, a comunicação usa cookies `HttpOnly; SameSite=Lax`, e o sistema bloqueia por defeito (`LLM_ALLOW_EXTERNAL_ENDPOINTS=false`) qualquer envio de dados para APIs *cloud* externas.
- **Controlo de Acessos (RBAC) e *Prompt Injection*:** a autorização (`admin`, `direction`, `faculty`, `student`) é imposta no backend e nas queries SQL **antes** de os dados chegarem ao LLM, tornando inócuas tentativas de *prompt injection* para aceder a dados de terceiros.
- **Enviesamento e Lacunas de Dados:** o sistema distingue explicitamente `Teacher`, `Student` e categorias por confirmar, e reporta automaticamente anomalias dos dados reais (ex.: publicações sem quartil, anos editoriais futuros como `2027`, códigos `Y/N/A/O` e `D/M/L/N` não confirmados), evitando conclusões enviesadas.
- **Explicabilidade e Transparência:** cada resposta exibe um rasto colapsável das etapas executadas, o ID de reprodutibilidade e as versões/datas exatas das fontes utilizadas.
- **Reprodutibilidade sem Exposição de Dados Reais:** os dados reais do ISLA não são incluídos no repositório público GitHub; o *benchmark* e os testes automatizados correm integralmente sobre dados sintéticos anonimizados.

---

## Parte II — Componente Prática, Avaliação e Planeamento (CRISP-DM)

### 5. Metodologia CRISP-DM (As 6 Fases)

#### Fase 1 — Compreensão do Problema (*Business Understanding*)
- **Objetivo:** automatizar consultas analíticas e temáticas sobre a produção científica do ISLA Gaia, reduzindo o tempo de cruzamento manual de horas para segundos, com **0% de números inventados** e **0 fugas de privacidade**.
- **Critérios de Sucesso:** exatidão numérica de 100% face ao *ground truth*, citação de fontes em 100% das respostas analíticas, abstenção em pedidos vagos/ambíguos, e latência compatível com uso interativo em GPU local.

#### Fase 2 — Compreensão dos Dados (*Data Understanding*)
Foram inspecionadas e caracterizadas duas fontes reais do ISLA:
1. **API do Portal Científico (`GET /api/powerbi/publications`):** **6.496 publicações** (anos `1991–2027`, 43 chaves JSON, cache TTL de 720 min / 12h). Anomalias detetadas: delimitadores mistos para múltiplos autores (`;#`, `; `, `;`), campos `Escola` vazios em parte dos registos, valores `ISSN`/`handle` extensos (>64 chars) e publicações com ano futuro (`2027`).
2. **Excel da Intranet (`ISLA GAIA - Investigadores.xlsx`):** **121 registos** (101 `Teacher`, 20 `Student`, 16 colunas). Anomalias detetadas: gralha no cabeçalho (`Acivo`), divergências entre `CienciaVitae` e `CienciaVitae2`, sufixo malformado `)` num identificador, 4 registos com identificadores duplicados e códigos institucionais não documentados (`Y/N/A/O`, `D/M/L/N`).

#### Fase 3 — Preparação dos Dados (*Data Preparation*)
- **Normalização e Esquema Relacional:** modelação em PostgreSQL 16 (11 tabelas com migrações Alembic), normalização de DOIs, Ciência Vitae IDs, emails e nomes (remoção de acentos/pontuação).
- **Ligação Cross-Source Determinística:** cruzamento de `8.569` ligações de autoria com os `121` investigadores, resultando em **1.721 ligações exatas confirmadas** por Ciência Vitae ID ou email; casos ambíguos apenas por nome são encaminhados para revisão administrativa.
- **Preparação Vetorial (RAG):** construção de textos descritivos estruturados por publicação (`Título | Tipo | Ano | Revista | Escolas | Quartil | Autores | Referência`), *hashing* SHA-256 para indexação incremental e normalização L2 dos vetores `float32`.

#### Fase 4 — Modelação (*Modeling*)
- **Motor Determinístico:** funções SQL/Python em `backend/app/agent/tools/analytics.py` para KPIs, evolução anual, quartis, comparação interanual e rankings separados (`Teacher` vs. `Student`).
- **Orquestração Híbrida e Router Rápido:** em `backend/app/agent/graph.py`, pedidos analíticos/temáticos inequívocos são encaminhados pelo *router* rápido diretamente para SQL ou RAG (<10 ms) antes do *streaming* SSE da resposta; pedidos livres ou ambíguos percorrem o ciclo completo de *tool calling* com guardrail anti-alucinação.
- **Modelos Locais Avaliados (Ollama, RTX 4070 8 GB VRAM + 32 GB RAM):** `qwen3:4b` (2,5 GB), `qwen2.5:7b` (5,0 GB, `OLLAMA_CONTEXT_LENGTH=6144`, `temperature=0.0`, `max_tokens=900`), `qwen3:8b` (5,6 GB) e *embeddings* `nomic-embed-text` (274 MB).

#### Fase 5 — Avaliação (*Evaluation*)
Executada de forma reproduzível via `research/experiments/run_benchmark.py` sobre os 10 cenários de `research/test-dataset/benchmark_questions.json` (incluindo *baseline* determinístico, comparação multi-modelo e ablação A/B/C):

| Config / Modelo | Cenários OK | Latência Média | P95 | Exatidão Numérica | Fontes | Cruzamento | Ambiguidade | Relatórios | Não Fundamentadas | Fugas RBAC |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A** *(sem fontes — baseline)* | 3/10 | — | — | 0.0% | 0.0% | 0.0% | 50.0% | 80.0% | 0.0% | 0 |
| **B** *(só Portal API)* | 4/10 | — | — | 71.4% | 66.7% | 0.0% | 50.0% | 80.0% | 0.0% | 0 |
| **C (Determinístico)** | **10/10** | 0.04s | 0.09s | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 0.0% | 0 |
| **C + `qwen3:4b`** | 3/10 | 19.81s | 42.02s | 14.3% | 33.3% | 0.0% | 0.0% | 20.0% | 0.0% | 0 |
| **C + `qwen2.5:7b`** | **10/10** | **10.50s** | **31.19s** | **100.0%** | **100.0%** | **100.0%** | **100.0%** | **100.0%** | **0.0%** | **0** |
| **C + `qwen3:8b`** | 7/10 | 12.84s | 38.98s | 100.0% | 100.0% | 100.0% | 0.0% | 80.0% | 0.0% | 0 |

**Análise Preliminar:** O `qwen2.5:7b` superou `qwen3:4b` e `qwen3:8b` tanto em precisão (**10/10**) como em velocidade (**10,50s** média, `1,5 GB` de VRAM livre), mantendo **0 fugas RBAC** e **0% de afirmações não fundamentadas**. O *router* rápido com *streaming* SSE reduziu o *Time-to-First-Token* em consultas diretas para ~**5,4s**. Na Fase 2/Final será acrescentada a avaliação quantitativa dedicada ao módulo RAG (`precision@k`, fidelidade temática e comparação SQL vs. RAG).

#### Fase 6 — Disponibilização do Protótipo (*Deployment*)
- **Stack Containerizada (`docker-compose.yml`):** 4 serviços (`db` PostgreSQL 16, `ollama` com passthrough GPU NVIDIA, `backend` FastAPI + Alembic + sincronização automática a cada 12h, `frontend` React/Vite atrás de Nginx com suporte SSE).
- **Qualidade e CI:** suite automatizada com **37 testes (`pytest`)**, *linting* (`ruff`) e verificação de tipos/build (`tsc -b && vite build`) executados continuamente em GitHub Actions (`.github/workflows/ci.yml`).

---

### 6. Cronograma Alinhado com a UC

| Marco | Data Limite | Peso | Entregáveis e Estado |
| :--- | :---: | :---: | :--- |
| **Comunicação do Tema ao Docente** | **01/12/2026** | — | Envio de e-mail a `jorge.duque@islagaia.pt` para aprovação do tema alternativo |
| **1.ª Fase Intermédia — Proposta e Planeamento** | **15/12/2026** | 20% | Proposta estruturada (CRISP-DM, estado da arte, riscos, plano experimental) + apresentação e defesa |
| **2.ª Fase Intermédia — Protótipo e Validação** | **05/01/2027** | 20% | Relatório de progresso, código Python executável, *baselines*, métricas preliminares + defesa |
| **Submissão do Trabalho Final** | **12/01/2027** | — | Relatório técnico-científico final (APA 7.ª ed.), código Python, `requirements.txt`, `README` e dataset sintético |
| **Apresentação e Defesa Final** | **14/01/2027** | 60% | Demonstração ao vivo da solução concluída, discussão crítica, ética e resultados experimentais |

---

### 7. Referências Bibliográficas (APA 7.ª Edição)
- Chapman, P., Clinton, J., Kerber, R., Khabaza, T., Reinartz, T., Shearer, C., & Wirth, R. (2000). *CRISP-DM 1.0: Step-by-step data mining guide*. SPSS Inc.
- Diretiva (UE) 2022/2555 do Parlamento Europeu e do Conselho, de 14 de dezembro de 2022, relativa a medidas destinadas a garantir um elevado nível comum de cibersegurança na União (Diretiva NIS2). *Jornal Oficial da União Europeia*, L 333, 80–152.
- Lewis, P., Perez, E., Piktus, A., Petroni, F., Karpukhin, V., Goyal, N., Küttler, H., Lewis, M., Yih, W.-T., Rocktäschel, T., Riedel, S., & Kiela, D. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. *Advances in Neural Information Processing Systems*, 33, 9459–9474.
- Regulamento (UE) 2016/679 do Parlamento Europeu e do Conselho, de 27 de abril de 2016, relativo à proteção das pessoas singulares no que diz respeito ao tratamento de dados pessoais e à livre circulação desses dados (RGPD). *Jornal Oficial da União Europeia*, L 119, 1–88.
- Schick, T., Dwivedi-Yu, J., Dessì, R., Raileanu, R., Lomeli, M., Zettlemoyer, L., Cancedda, N., & Scialom, T. (2023). Toolformer: Language models can teach themselves to use tools. *Advances in Neural Information Processing Systems*, 36.
- Yao, S., Zhao, J., Yu, D., Du, N., Shafran, I., Narasimhan, K., & Cao, Y. (2023). ReAct: Synergizing reasoning and acting in language models. *International Conference on Learning Representations (ICLR)*.
