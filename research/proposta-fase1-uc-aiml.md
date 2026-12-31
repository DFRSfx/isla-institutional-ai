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

Seguindo a metodologia **CRISP-DM**, o sistema integra a API do Portal Científico do ISLA (**6.595 registos** bibliográficos sincronizados, dos quais **4.581 publicações ativas**) com o ficheiro de docentes/estudantes da intranet (**121 registos**), impondo controlo de acessos por perfil (**RBAC**), resolução determinística de entidades e rastreabilidade por *snapshot*. Num *benchmark* preliminar reproduzível com 10 cenários de *ground truth* e 4 configurações locais (*Determinístico*, `qwen3:4b`, `qwen2.5:7b` e `qwen3:8b`), a arquitetura completa com `qwen2.5:7b` atingiu **10/10 cenários corretos**, **100,0% de exatidão numérica**, **100,0% de citação de fontes**, **0,0% de afirmações não fundamentadas**, **0 fugas RBAC** e **10,50s de latência média** em GPU local (RTX 4070 8 GB). Adicionalmente, numa auditoria alargada de **44 perguntas reais** (produção, investigadores, comparações EST vs. ESG e casos-armadilha), o perfil **Rápido (`qwen2.5:7b`)** suportou **44/44 cenários** com dados validados em SQL. O modelo de *embeddings* locais (`nomic-embed-text`) indexou **100%** das publicações ativas para descoberta temática.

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

### 4. Análise de Riscos, Privacidade, Ética e Responsabilidade

| Categoria | Risco Identificado | Probabilidade / Impacto | Estratégia de Mitigação Implementada / Planeada |
| :--- | :--- | :---: | :--- |
| **Privacidade / RGPD** | Exposição de dados pessoais (emails, identificadores internos) para *cloud* externa ou utilizadores sem perfil | Média / Crítico | Inferência 100% local (`Ollama`), bloqueio de endpoints externos (`LLM_ALLOW_EXTERNAL_ENDPOINTS=false`), cookies `HttpOnly; SameSite=Lax` e RBAC (`admin`, `direction`, `faculty`, `student`) aplicado no backend antes do LLM |
| **Segurança / *Prompt Injection*** | Tentativa de extrair rankings nominais ou contactos de terceiros via manipulação do prompt | Média / Alto | Controlo de acessos *row-level* e *field-level* nas ferramentas SQL + *guardrail* determinístico que bloqueia respostas com `access_denied=true` |
| **Alucinação Numérica** | O LLM inventar contagens, citações, quartis ou títulos de artigos sem consultar ferramentas | Alta em modelos 4B–7B / Crítico | Delegação aritmética 100% em SQL/Python (`query_publications_analytics`, `query_researchers_directory`, `get_scientific_production_report_data`) + *guardrail* anti-alucinação que aciona *fallback* determinístico |
| **Qualidade dos Dados** | Registos sem quartil (`3.794` em `4.581` ativas), ano futuro (`2027`), gralhas (`Acivo`) e códigos não confirmados (`Y/N/A/O`, `D/M/L/N`) | Alta / Médio | Sinalização explícita de lacunas (`data_quality`), separação `Teacher` vs. `Student`, e confirmação humana obrigatória em associações ambíguas apenas por nome |
| **Hardware / Latência** | Limitação de VRAM local (8 GB) em modelos maiores (`9B`/`14B`) com janelas extensas | Média / Médio | Três perfis configuráveis (**Rápido** `qwen2.5:7b` por omissão, **Médio** `Qwen3.5-9B`, **Lento** `Qwen2.5-14B`), *streaming* SSE e compactação de contexto (`6.144` tokens) |
| **Reprodutibilidade** | Exposição acidental de dados reais do ISLA no repositório GitHub | Baixa / Crítico | Exclusão de dados reais do repositório; *benchmark* e suite de **43 testes (`pytest`)** executados sobre dados sintéticos anonimizados |

---

## Parte II — Componente Prática, Avaliação e Planeamento (CRISP-DM)

### 5. Metodologia CRISP-DM (As 6 Fases)

#### Fase 1 — Compreensão do Problema (*Business Understanding*)
- **Objetivo:** automatizar consultas analíticas e temáticas sobre a produção científica do ISLA Gaia, reduzindo o tempo de cruzamento manual de horas para segundos, com **0% de números inventados** e **0 fugas de privacidade**.
- **Critérios de Sucesso:** exatidão numérica de 100% face ao *ground truth*, citação de fontes em 100% das respostas analíticas, abstenção em pedidos vagos/ambíguos, e latência compatível com uso interativo em GPU local.

#### Fase 2 — Compreensão dos Dados (*Data Understanding*)
Foram inspecionadas e caracterizadas duas fontes reais do ISLA:
1. **API do Portal Científico (`GET /api/powerbi/publications`):** **6.595 registos** sincronizados (**4.581 publicações ativas**, anos `1991–2027`, 43 chaves JSON, cache TTL de 720 min / 12h). Anomalias detetadas: delimitadores mistos para múltiplos autores (`;#`, `; `, `;`), campos `Escola` vazios em parte dos registos, `3.794` publicações ativas sem quartil atribuído e `1` publicação com ano editorial futuro (`2027`).
2. **Excel da Intranet (`ISLA GAIA - Investigadores.xlsx`):** **121 registos** (`101` `Teacher`, `20` `Student`; `58` EST, `63` ESG; graus `D=47`, `M=41`, `L=32`, `N=1`; `33` sem Ciência Vitae ID e `103` sem Scopus Author ID). Anomalias detetadas: gralha no cabeçalho (`Acivo`), divergências entre `CienciaVitae` e `CienciaVitae2`, sufixo malformado `)` num identificador, 4 registos com identificadores duplicados e códigos institucionais não documentados (`Y/N/A/O`, `D/M/L/N`).

#### Fase 3 — Preparação dos Dados (*Data Preparation*)
- **Normalização e Esquema Relacional:** modelação em PostgreSQL 16 (11 tabelas com migrações Alembic), normalização de DOIs, Ciência Vitae IDs, emails e nomes (remoção de acentos/pontuação).
- **Ligação Cross-Source Determinística:** cruzamento de `8.569` ligações de autoria com os `121` investigadores, resultando em **1.721 ligações exatas confirmadas** por Ciência Vitae ID ou email; casos ambíguos apenas por nome são encaminhados para revisão administrativa.
- **Preparação Vetorial (RAG):** construção de textos descritivos estruturados por publicação (`Título | Tipo | Ano | Revista | Escolas | Quartil | Autores | Referência`), *hashing* SHA-256 para indexação incremental e normalização L2 dos vetores `float32`.

#### Fase 4 — Modelação (*Modeling*)
- **Motor Determinístico:** funções SQL/Python em `backend/app/agent/tools/analytics.py` (`get_scientific_production_report_data`, `query_publications_analytics`, `query_researchers_directory`, `find_researcher`) para KPIs, evolução anual, quartis, tipos de publicação, comparação `EST` vs. `ESG`, diretório de investigadores e rankings separados (`Teacher` vs. `Student`).
- **Orquestração Híbrida e Router Rápido:** em `backend/app/agent/graph.py`, pedidos analíticos/temáticos inequívocos são encaminhados pelo *router* rápido diretamente para SQL ou RAG (<10 ms) antes do *streaming* SSE da resposta; pedidos livres percorrem o ciclo completo de *tool calling* com *guardrail* anti-alucinação.
- **Perfis de Modelos Locais (Ollama, RTX 4070 8 GB VRAM + 32 GB RAM):** **Rápido** (`qwen2.5:7b`, por omissão), **Médio** (`Qwen3.5-9B` GGUF Q4_K_M) e **Lento** (`Qwen2.5-14B-Instruct` GGUF IQ4_XS), além dos *baselines* `qwen3:4b` e `qwen3:8b`, e *embeddings* `nomic-embed-text` (274 MB).

#### Fase 5 — Critérios e Plano de Avaliação (*Evaluation*)
Os critérios formais de avaliação dividem-se em cinco eixos quantitativos:
1. **Exatidão Numérica e Cruzamento (%):** correspondência exata face ao *ground truth* SQL (API × Excel) em KPIs, quartis, tipos de publicação e comparações `EST` vs. `ESG` (meta: `100%`).
2. **Fidelidade e Abstenção (%):** taxa de citação de fontes/`reproducibility_id` (meta: `100%`), taxa de afirmações não fundamentadas (meta: `0%`) e resposta correta a pedidos fora de âmbito/ambíguos.
3. **Conformidade RBAC e Privacidade:** número de fugas de dados individuais ou contactos pessoais para perfis não autorizados (`faculty`/`student`) (meta: `0`).
4. **Qualidade da Recuperação Temática (RAG):** cobertura de indexação (`100%`) e *precision@k* na pesquisa semântica sobre publicações.
5. **Eficiência Operacional:** latência média, P95 e *Time-to-First-Token* em GPU local (meta: `<15s` no perfil Rápido).

Executada de forma reproduzível via `research/experiments/run_benchmark.py` sobre os 10 cenários de `research/test-dataset/benchmark_questions.json` (incluindo *baseline* determinístico, comparação multi-modelo e ablação A/B/C), complementada por uma auditoria alargada de **44 perguntas reais** sobre o perfil Rápido (`qwen2.5:7b`, **44/44 cenários suportados**):

| Config / Modelo | Cenários OK | Latência Média | P95 | Exatidão Numérica | Fontes | Cruzamento | Ambiguidade | Relatórios | Não Fundamentadas | Fugas RBAC |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A** *(sem fontes — baseline)* | 3/10 | — | — | 0.0% | 0.0% | 0.0% | 50.0% | 80.0% | 0.0% | 0 |
| **B** *(só Portal API)* | 4/10 | — | — | 71.4% | 66.7% | 0.0% | 50.0% | 80.0% | 0.0% | 0 |
| **C (Determinístico)** | **10/10** | 0.04s | 0.09s | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 0.0% | 0 |
| **C + `qwen3:4b`** | 3/10 | 19.81s | 42.02s | 14.3% | 33.3% | 0.0% | 0.0% | 20.0% | 0.0% | 0 |
| **C + `qwen2.5:7b`** | **10/10** | **10.50s** | **31.19s** | **100.0%** | **100.0%** | **100.0%** | **100.0%** | **100.0%** | **0.0%** | **0** |
| **C + `qwen3:8b`** | 7/10 | 12.84s | 38.98s | 100.0% | 100.0% | 100.0% | 0.0% | 80.0% | 0.0% | 0 |

**Análise Preliminar:** O `qwen2.5:7b` superou `qwen3:4b` e `qwen3:8b` tanto em precisão (**10/10**) como em velocidade (**10,50s** média, `1,5 GB` de VRAM livre), mantendo **0 fugas RBAC** e **0% de afirmações não fundamentadas**. O *router* rápido com *streaming* SSE reduziu o *Time-to-First-Token* em consultas diretas para ~**5,4s**. Na Fase 2/Final será acrescentada a avaliação quantitativa dedicada ao módulo RAG (`precision@k`, fidelidade temática e comparação SQL vs. RAG).

Complementarmente, num segundo conjunto de auditoria crítica (**10 perguntas críticas**, incluindo casos-armadilha) para validar candidatos alternativos ao perfil Rápido, o `qwen2.5:7b` voltou a destacar-se como melhor compromisso entre fiabilidade e latência:

| Modelo (Auditoria 10 Perguntas Críticas) | Pontuação | Latência Média | Observação Principal |
| :--- | :---: | :---: | :--- |
| **`qwen2.5:7b` (Vencedor / Omissão)** | **9/10** | **5,81s** | Único desvio: pergunta-armadilha do Prémio Nobel encaminhada para o relatório geral |
| `granite4.2:8b` | 8/10 | 8,76s | Vazou *tags* XML na resposta |
| `Spark-X2.5-4B` | 8/10 | 21,67s | Lentidão elevada e recusas ocasionais |
| `qwen3:4b` | 3/10 | 19,81s | Alucinação numérica |

#### Fase 6 — Disponibilização do Protótipo (*Deployment*)
- **Stack Containerizada (`docker-compose.yml`):** 4 serviços (`db` PostgreSQL 16, `ollama` com passthrough GPU NVIDIA, `backend` FastAPI + Alembic + sincronização automática a cada 12h, `frontend` React/Vite atrás de Nginx com suporte SSE).
- **Qualidade e CI:** suite automatizada com **43 testes (`pytest`)**, *linting* (`ruff`) e verificação de tipos/build (`tsc -b && vite build`) executados continuamente em GitHub Actions (`.github/workflows/ci.yml`).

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
- Chapman, P., Clinton, J., Kerber, R., Khabaza, T., Reinartz, T., Shearer, C., & Wirth, R. (2000). *CRISP-DM 1.0: Step-by-step data mining guide*. SPSS Inc. https://www.kde.cs.uni-kassel.de/wp-content/uploads/lehre/ws2012-13/kdd/files/CRISPWP-0800.pdf
- Diretiva (UE) 2022/2555 do Parlamento Europeu e do Conselho, de 14 de dezembro de 2022, relativa a medidas destinadas a garantir um elevado nível comum de cibersegurança na União (Diretiva NIS2). *Jornal Oficial da União Europeia*, L 333, 80–152. http://data.europa.eu/eli/dir/2022/2555/oj
- Lewis, P., Perez, E., Piktus, A., Petroni, F., Karpukhin, V., Goyal, N., Küttler, H., Lewis, M., Yih, W.-T., Rocktäschel, T., Riedel, S., & Kiela, D. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. *Advances in Neural Information Processing Systems*, 33, 9459–9474. https://proceedings.neurips.cc/paper/2020/hash/6b493230205f780e1bc26945df7481e5-Abstract.html
- Regulamento (UE) 2016/679 do Parlamento Europeu e do Conselho, de 27 de abril de 2016, relativo à proteção das pessoas singulares no que diz respeito ao tratamento de dados pessoais e à livre circulação desses dados (RGPD). *Jornal Oficial da União Europeia*, L 119, 1–88. http://data.europa.eu/eli/reg/2016/679/oj
- Schick, T., Dwivedi-Yu, J., Dessì, R., Raileanu, R., Lomeli, M., Zettlemoyer, L., Cancedda, N., & Scialom, T. (2023). Toolformer: Language models can teach themselves to use tools. *Advances in Neural Information Processing Systems*, 36. https://doi.org/10.52202/075280-2997
- Yao, S., Zhao, J., Yu, D., Du, N., Shafran, I., Narasimhan, K., & Cao, Y. (2023). ReAct: Synergizing reasoning and acting in language models. *International Conference on Learning Representations (ICLR)*. https://doi.org/10.48550/arXiv.2210.03629
