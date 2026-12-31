# Contexto Completo do Projeto — ISLA Institutional AI Agent
*(Documento preparado para geração de apresentação em ferramentas externas como Gamma, Canva, Pitch, PowerPoint ou Google Slides)*

---

## 1. Identificação Académica (Entrega & Defesa: 15/12/2026)
- **Título do Projeto:** *ISLA Institutional AI Agent: Arquitetura Híbrida Local com Tool Calling Determinístico sobre SQL e RAG Semântico*
- **Unidade Curricular:** Inteligência Artificial e Machine Learning (2.º Ciclo — Mestrados em Engenharia Informática / Engenharia de Tecnologias e Sistemas Web)
- **Instituição:** ISLA — Instituto Politécnico de Gestão e Tecnologia (Gaia) | Ano Letivo 2026/2027
- **Docente:** Prof. Jorge Duque
- **Entregável Atual:** 1.ª Fase Intermédia — Proposta e Planeamento (20%) | **15/12/2026**
- **Próximas Fases:**
  - **2.ª Fase Intermédia — Protótipo e Validação (20%):** 05/01/2027
  - **Submissão do Trabalho Final:** 12/01/2027
  - **Apresentação e Defesa Final (60%):** 14/01/2027

---

## 2. O Problema e a Motivação
- **Informação dispersa em sistemas heterogéneos:** No ISLA Gaia, responder a questões institucionais — quer quantitativas (*"produção científica da EST nos últimos 5 anos"*, *"quantas publicações temos na Scopus?"*) quer temáticas (*"que docentes investigam inteligência artificial?"*) — exige cruzar manualmente:
  1. A **API do Portal Científico** (publicações, Scopus, Web of Science, quartis Q1–Q4, citações, Acesso Aberto, Ciência Vitae).
  2. O **Excel interno de investigadores da intranet** (escola `EST`/`ESG`, categoria `Teacher`/`Student`, grau académico, identificadores externos).
- **Limitações das abordagens simples:**
  - **LLMs isolados:** não têm acesso a dados privados atualizados e **alucinam** números, títulos e métricas.
  - **RAG vetorial clássico:** recupera apenas excertos (*top-k*), falhando contagens globais, médias, rankings e controlo de acessos granular.
  - **APIs cloud externas (ChatGPT/OpenAI/etc.):** levantam riscos de conformidade face ao **RGPD** e à **Diretiva NIS2** por expor emails institucionais, identificadores Ciência Vitae e notas internas.

---

## 3. Questão de Investigação e Objetivos Mensuráveis
- **Questão de Investigação:**
  > *Em que medida uma arquitetura híbrida baseada em LLM local on-premise, tool calling determinístico sobre SQL e RAG semântico consegue interpretar pedidos institucionais (incluindo pedidos ambíguos) e produzir respostas e relatórios exatos, rastreáveis e seguros em conformidade com o RGPD e a Diretiva NIS2?*
- **Objetivos Mensuráveis:**
  1. **100% Exatidão Numérica:** zero cálculos feitos pelo LLM; todas as contagens, KPIs e rankings são calculados em SQL/Python determinístico.
  2. **0 Fugas RBAC (Privacidade Total):** inferência 100% local (`Ollama`) + controlo de acessos por perfil (`admin`, `direction`, `faculty`, `student`) imposto no backend **antes** dos dados chegarem ao modelo.
  3. **0% Afirmações Não Fundamentadas:** ligação obrigatória a versões/hashes de *snapshots* (`reproducibility_id`) e abstenção/clarificação quando o pedido ou nome for ambíguo.
  4. **100% Cobertura Vetorial (RAG):** indexação local das publicações ativas para descoberta temática.
  5. **Aplicação Web Completa:** FastAPI + PostgreSQL 16 + React/TypeScript/Tailwind + Docker + Ollama, com exportação reproduzível em **PDF** e **Excel**.

---

## 4. Estado da Arte (4 Abordagens Comparadas)

| Abordagem | Métodos / Modelos | Dados | Pontos Fortes / Métricas | Limitações |
| :--- | :--- | :--- | :--- | :--- |
| **1. LLM Isolado (Baseline A)** | *Prompting* direto sem ferramentas | Apenas pré-treino | Fluência linguística | **0% exatidão** em dados internos; alucina números e fontes |
| **2. RAG Vetorial Clássico** *(Lewis et al., 2020)* | *Chunking* + *embeddings* + *top-k* cosseno | Texto não estruturado / JSON | Bom em descoberta textual | Recuperação parcial (*top-k*) falha contagens exatas, médias e RBAC |
| **3. Agente Monofonte** *(ReAct / Toolformer, 2023)* | *Function calling* ligado apenas a 1 API | Só API do Portal Científico | **71,4%** exatidão na fonte única | Sem orgânica interna (`EST`/`ESG`, `Teacher`/`Student`); expõe homónimos sem validação |
| **4. Arquitetura Híbrida Proposta (ISLA AI)** | **Router rápido + Tool Calling SQL + RAG local (`nomic-embed-text`) + LLM local (`qwen2.5:7b`)** | **PostgreSQL 16 (API + Excel) + Vetores L2** | **100% exatidão SQL, 0 fugas RBAC, 0% não fundamentadas, 10,50s média** | Depende da qualidade de sincronização e de GPU local (8 GB VRAM) |

---

## 5. Dados Reais e Qualidade (CRISP-DM Fases 2 e 3)
- **Fonte 1 — API do Portal Científico (`GET /api/powerbi/publications`, sync automática 12h):**
  - **6.595 registos** sincronizados, dos quais **4.581 publicações ativas** (`1991–2027`).
  - **Métricas reais:** `541` Scopus (`11,8%`), `419` Web of Science (`9,1%`), `325` Acesso Aberto (`7,1%`), `6.140` citações totais, quartis (`Q1=199`, `Q2=171`, `Q3=106`, `Q4=311`).
- **Fonte 2 — Excel da Intranet (`ISLA GAIA - Investigadores.xlsx`):**
  - **121 investigadores:** `101` Docentes (`Teacher`) e `20` Estudantes (`Student`); `58` na `EST` e `63` na `ESG`.
  - **Graus académicos:** `D` (Doutoramento) = `47`, `M` (Mestrado) = `41`, `L` (Licenciatura) = `32`, `N` = `1`.
- **Anomalias Reais Detetadas e Tratadas:**
  - `3.794` publicações ativas sem quartil (`82,8%` — sinalizadas sem confundir com não indexadas).
  - `1` publicação com ano editorial futuro (`2027`), sinalizada em `data_quality`.
  - Delimitadores mistos para múltiplos autores (`;#`, `; `, `;`).
  - Gralha no cabeçalho do Excel (`Acivo`), sufixo malformado `)` num identificador e 4 registos com IDs duplicados.
  - Lacunas de identificadores: `33` investigadores sem Ciência Vitae ID e `103` sem Scopus Author ID.
  - Códigos institucionais não documentados (`Y/N/A/O`, `D/M/L/N`) preservados no formato bruto.
- **Preparação & Cruzamento (PostgreSQL 16 — 11 tabelas):**
  - **1.721 ligações exatas** de autoria confirmadas por Ciência Vitae ID ou email institucional.
  - Associações apenas por nome (homónimos) exigem confirmação humana antes de gerar relatórios nominais.
  - **Indexação RAG:** textos estruturados por publicação + *hash* SHA-256 incremental + vetores L2 de 768 dimensões (`nomic-embed-text`).

---

## 6. Arquitetura Técnica e Método CRISP-DM
- **Stack em Docker Compose (4 contentores):**
  1. `db`: PostgreSQL 16
  2. `ollama`: inferência GPU local (NVIDIA RTX 4070 Laptop GPU, 8 GB VRAM)
  3. `backend`: Python / FastAPI + SQLAlchemy 2.0 + Alembic + ReportLab (PDF) + OpenPyXL (Excel)
  4. `frontend`: React + TypeScript + Tailwind + shadcn (`v0-ai-chat`, streaming SSE, histórico, relatórios e administração)
- **Ferramentas Estruturadas (Tool Calling):**
  - `get_scientific_production_report_data` (KPIs, evolução anual, quartis, tipos de publicação, comparação `EST` vs. `ESG`, exportação PDF/Excel)
  - `query_publications_analytics` (agrupamentos dinâmicos por ano, escola, quartil, tipo, revista, investigador ou publicação)
  - `query_researchers_directory` (filtros por escola, categoria `Teacher`/`Student`, grau `D`/`M`/`L`, IDs em falta e ordenação por H-index)
  - `find_researcher` (pesquisa por Ciência Vitae ID, email ou nome com RBAC)
  - `search_publications_semantic` (RAG vetorial local com `nomic-embed-text`)
- **Perfis de Modelos Locais (Seletor na UI):**
  - **Rápido (omissão):** `qwen2.5:7b` (~4,7 GB, 100% GPU)
  - **Médio:** `Qwen3.5-9B` GGUF Q4_K_M (~6,6 GB)
  - **Lento:** `Qwen2.5-14B-Instruct` GGUF IQ4_XS (~8,1 GB)

---

## 7. Segurança, RBAC e Matriz de Riscos
- **Privacidade (RGPD / NIS2):** execução 100% local, `LLM_ALLOW_EXTERNAL_ENDPOINTS=false`, cookies `HttpOnly; SameSite=Lax`, dados reais excluídos do GitHub (testes correm com dataset sintético).
- **RBAC no Backend (Imune a *Prompt Injection*):** `admin` e `direction` veem rankings nominais e detalhes internos; `faculty` e `student` só veem métricas agregadas ou os seus próprios dados — a filtragem ocorre em Python/SQL **antes** de o LLM receber qualquer contexto.
- **Guardrails Anti-Alucinação:** bloqueio de respostas numéricas sem ferramenta SQL válida, redirecionamento automático para motor determinístico em caso de falha do LLM e remoção de tags `<think>...</think>`.

---

## 8. Critérios de Avaliação e Resultados Experimentais
- **5 Eixos de Avaliação:** (1) Exatidão Numérica SQL (`100%`), (2) Citação de Fontes & Abstenção (`100%` / `0%` não fundamentadas), (3) Fugas RBAC (`0`), (4) Qualidade RAG (`precision@k` — a aprofundar na Fase 2), (5) Latência em GPU local.
- **Benchmark Reprodutível (10 cenários base):**

| Configuração / Modelo | Cenários OK | Latência Média | Exatidão SQL | Fontes | Ambiguidade | Fugas RBAC |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Baseline A** *(sem fontes)* | 3 / 10 | — | 0,0% | 0,0% | 50,0% | 0 |
| **Baseline B** *(só Portal API)* | 4 / 10 | — | 71,4% | 66,7% | 50,0% | 0 |
| **Determinístico puro** | 10 / 10 | 0,04s | 100,0% | 100,0% | 100,0% | 0 |
| **C + `qwen3:4b`** | 3 / 10 | 19,81s | 14,3% | 33,3% | 0,0% | 0 |
| **C + `qwen3:8b`** | 7 / 10 | 12,84s | 100,0% | 100,0% | 0,0% | 0 |
| **C + `qwen2.5:7b` (Proposto)** | **10 / 10** | **10,50s** | **100,0%** | **100,0%** | **100,0%** | **0** |

- **Benchmark Comparativo Extra (10 perguntas reais de auditoria, realizados em 15/12/2026):**
  - **`qwen2.5:7b` (Rápido):** **9/10** | **5,81s** média *(vencedor em velocidade e rigor)*
  - **`granite4.2:8b`:** 8/10 | 8,76s média *(vazou XML `<tool_call>` numa pergunta multi-passo)*
  - **`SparkLLM/Spark-X2.5-4B`:** 8/10 | 21,67s média *(3,7× mais lento; recusou ranking de `admin`)*
- **Auditoria alargada (44 perguntas reais):** suporte validado para **44/44 cenários** no perfil Rápido (`qwen2.5:7b`), incluindo comparações `EST` vs. `ESG`, listagens por investigador, diretório, e perguntas-armadilha (prémios Nobel, ano futuro 2027, privacidade de emails).
- **Testes automatizados e CI:** **43 testes `pytest`** + `ruff` + `tsc -b && vite build` no GitHub Actions.

---

## 9. Plano de Execução (Cronograma)
- **01/12/2026:** Comunicação e aprovação do tema *(Concluído)*
- **15/12/2026:** **1.ª Fase Intermédia — Proposta e Planeamento (20%)** *(Hoje — Apresentação e Defesa)*
- **05/01/2027:** **2.ª Fase Intermédia — Protótipo e Validação (20%)** — avaliação quantitativa `precision@k` do módulo RAG + comparação experimental completa `Rápido` (7B) / `Médio` (9B) / `Lento` (14B)
- **12/01/2027:** Submissão do Trabalho Final (Relatório APA 7.ª ed., código Python, `requirements.txt`, `README`, dataset sintético)
- **14/01/2027:** Apresentação e Defesa Final (60%)

---

## 10. Sugestão de Estrutura para 10 Slides (para colar no Gamma / Canva / Pitch)
1. **Capa:** ISLA Institutional AI Agent — 1.ª Fase Intermédia (15/12/2026) | UC: IA e ML | Prof. Jorge Duque
2. **O Problema:** Dados dispersos (Portal API vs. Excel) + Alucinações de LLMs + Privacidade (RGPD / NIS2)
3. **Questão de Investigação & Metas:** 100% SQL, 0 fugas RBAC, 0% não fundamentadas, 100% RAG
4. **Estado da Arte:** LLM Isolado vs. RAG Clássico vs. Agente Monofonte vs. Arquitetura Híbrida ISLA AI
5. **Dados Reais & Anomalias:** 6.595/4.581 publicações + 121 investigadores + 3.794 sem quartil + ano 2027 + 1.721 ligações exatas
6. **Arquitetura & CRISP-DM:** 6 fases CRISP-DM + SQL Tools + RAG (`nomic-embed-text`) + Ollama (`qwen2.5:7b`)
7. **Segurança, RBAC & Riscos:** Inferência 100% local + RBAC antes do LLM + *guardrail* anti-alucinação + 43 testes
8. **Critérios de Avaliação & Resultados:** Benchmark 10/10 (`qwen2.5:7b` em 10,50s vs. 4B/8B/Granite/Spark) + 44/44 cenários
9. **Cronograma:** 15/12 (Proposta) → 05/01 (RAG `precision@k` + 7B/9B/14B) → 12–14/01/2027 (Entrega & Defesa Final)
10. **Demonstração & Q&A:** Arquitetura Docker ao vivo (`PostgreSQL + FastAPI + React + Ollama`) + PDF/Excel
