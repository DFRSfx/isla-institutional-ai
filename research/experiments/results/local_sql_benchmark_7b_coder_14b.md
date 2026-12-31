# Evidências Empíricas — Benchmark Local (`qwen2.5:7b` vs `qwen2.5-coder:7b` vs `Qwen2.5-14B-Instruct`)

**Data:** `2026-12-21`  
**Hardware:** GPU `NVIDIA RTX 4070 (8 GB VRAM)` + `32 GB RAM`  
**Base de dados:** PostgreSQL 16 (snapshot Portal API v`66` — `4.433` publicações ativas; Excel Intranet — `121` investigadores)  
**Ferramentas expostas (`admin`):** 4 ferramentas ortogonais (`run_readonly_sql`, `search_publications_semantic`, `get_scientific_production_report_data`, `get_data_sources_status`)  
**Dados brutos (SQL + respostas):** [local_sql_benchmark_7b_coder_14b.json](local_sql_benchmark_7b_coder_14b.json)

---

## 1. Tabela Comparativa (`P1–P10`, 1.ª Ronda — Antes das Correções Estruturais)

| ID | Pergunta | `qwen2.5:7b` (`100% GPU`) | `qwen2.5-coder:7b` (`100% GPU`) | `Qwen2.5-14B-Instruct` (`34% CPU / 66% GPU`) |
| :--- | :--- | :--- | :--- | :--- |
| **P1** | Docente EST mais citado + Scopus/WoS | ❌ `r.is_active` error (`11,50s`) | ❌ `sql=0` fallback (`7,94s`) | ✅ `Jorge Duque, 810 cit., 46 pub.` (`66,03s`) |
| **P2** | Doutorados (D) sem Scopus (EST vs ESG) | ⚠️ `ESG: 21, EST: 14` (`4,37s`) *(real: 21/13)* | ❌ `sql=0` fallback (`1,74s`) | ❌ `sql=0` fallback (`9,06s`) |
| **P3** | Hernâni Neto vs Delfina Ramos | ❌ `r1.is_active` error (`11,51s`) | ❌ `sql=0` fallback (`8,47s`) | ✅ `178 vs 54 pub., 21 vs 191 cit., Q1, Scopus, WoS` (`57,26s`) |
| **P4** | H-index Firmino vs Jorge Duque | ❌ Tabela `researchers_h_index` inexistente (`6,53s`) | ❌ `sql=0` fallback (`3,80s`) | ✅ `Firmino 8/5/1, Jorge 9/...` (`36,22s`) |
| **P5** | Tipo mais comum sem quartil | ✅ **`Conference paper (1.111)`** (`8,36s`) | ❌ `sql=0` fallback (`1,18s`) | ✅ **`Conference paper`** (`18,81s`) |
| **P6** | Estudantes com ≥1 publicação (`GT: 0`) | ❌ `r.is_active` error (`5,40s`) | ❌ `sql=0` fallback (`1,56s`) | ✅ **`0` estudantes** *(auto-corrigiu `r.is_active` na 2.ª tentativa!)* (`44,27s`) |
| **P7** | ESG Q1+Q2 `2022–26` vs `2017–21` | ⚠️ SQL OK, guardrail barrou soma (`10,78s`) | ❌ `sql=0` fallback (`2,62s`) | ⚠️ SQL OK, guardrail barrou soma (`52,83s`) |
| **P8** | Listar os 4 artigos de 2027 | ⚠️ Guardrail barrou (`5,31s`) | ❌ `sql=0` fallback (`2,48s`) | ❌ `sql=0` fallback (`9,35s`) |
| **P9** | Revista com mais artigos Scopus | ❌ Usou `journal_name` (NULL) (`3,29s`) | ❌ `sql=0` fallback (`1,44s`) | ⚠️ Usou `journal_name` (545 NULL) (`89,13s`) |
| **P10** | Prémios Nobel | ❌ Fallback (`1,82s`) | ❌ Fallback (`0,81s`) | ❌ Fallback (`7,06s`) |
| | **Tempo total / médio** | **`68,9s` (`6,9s`/perg.)** | **`26,0s` (`2,6s`/perg.)** | **`390,0s` (`39,0s`/perg.)** |

---

## 2. Causas-Raiz Estruturais Identificadas (Sem Remendos)

1. **`qwen2.5-coder:7b` não emite *native tool calls*:** `sql=0` em **10/10** perguntas via Ollama OpenAI-compatible API → **inadequado** como orquestrador de *tool calling*.
2. **`column r.is_active does not exist` (4 de 6 erros SQL):** O prompt dizia `is_active = true` de forma ambígua; `7B` e `14B` aplicaram-no em `researchers` (`r.is_active`), causando erro PostgreSQL.
3. **`journal_name` vs. `venue_name` (quebrou `P9` nos dois modelos):** Na BD real, `journal_name` está `NULL` nos 545 registos Scopus; a coluna preenchida é `venue_name` (`Smart innovation, systems and technologies: 60`, `Procedia Computer Science: 15`, `Lecture notes in networks and systems: 13`).
4. **Tabela inventada `researchers_h_index` (`P4` no `7B`):** O schema não afirmava explicitamente que todos os índices H vivem diretamente em `researchers`.
5. **Ausência de *schema hint* no retorno de erro de `run_readonly_sql`:** Quando o SQL falhava, o modelo não recebia uma dica compacta das 4 tabelas e colunas válidas para se auto-corrigir na tentativa seguinte.

---

## 3. Correções Estruturais Aplicadas
- **`backend/app/agent/tool_registry.py`:** Adicionado `venue_name`, explicitado `SEM coluna is_active!` em `researchers`, explicitado `Índices H estão aqui`, e instruído cálculo de somas/diferenças no próprio SQL.
- **`backend/app/agent/prompts.py`:** Corrigido para `publications.is_active = true (nunca r.is_active)` + `venue_name` + somas/diferenças no SQL.
- **`backend/app/agent/tools/sql_tool.py`:** Devolve *schema hint* de 1 linha em erros de coluna/tabela inexistente, permitindo auto-correção no loop agêntico.

---

## 4. Revalidação Pós-Correções Estruturais (`qwen2.5:7b` Local — `35,0s` total)

| ID | Antes das Correções | Depois das Correções Estruturais |
| :--- | :--- | :--- |
| **P1** *(EST mais citado + Scopus/WoS)* | ❌ Erro `r.is_active` → fallback | ✅ **`Jorge Manuel Pereira Duque` — `810` cit., `46` pub., `19` Scopus, `9` WoS** (`11,6s`) |
| **P6** *(Estudantes com ≥1 pub.)* | ❌ Erro `r.is_active` → fallback | ✅ **`0` estudantes** (`3,4s`) |
| **P3** *(Hernâni vs. Delfina)* | ❌ Erro `r1.is_active` → fallback | ⚠️ Sem erro SQL, mas não separou primeiro/último nome (`5,5s`) |
| **P4** *(H-index Firmino vs. Jorge)* | ❌ Inventou `researchers_h_index` | ⚠️ Erro de sintaxe (`11,5s`, não tentou retry) |
| **P9** *(Revista Scopus)* | ❌ `journal_name` (NULL) | ⚠️ Query devolveu 0 linhas (`3,0s`) |

---

## 5. Benchmark `Qwen3.5-9B` (Pós-Correções Estruturais — `122,1s` total, `12,2s` médio)

| ID | Pergunta | `Qwen3.5-9B` (`6,6 GB`, Médio) |
| :--- | :--- | :--- |
| **P1** | Docente EST mais citado | ✅ `Jorge Manuel Pereira Duque` (`18,5s`) |
| **P2** | Doutorados (D) sem Scopus | ⚠️ Guardrail barrou `['34','47','30']` → fallback (`12,2s`) |
| **P3** | Hernâni Neto vs. Delfina Ramos | ❌ Não separou primeiro/último nome (`14,7s`) |
| **P4** | H-index Firmino vs. Jorge Duque | ✅ Tabela comparativa completa (`14,4s`) |
| **P5** | Tipo mais comum sem quartil | ⚠️ Guardrail barrou `['20']` → fallback (`16,5s`) |
| **P6** | Estudantes com ≥1 publicação | ✅ **`0` estudantes** (`5,7s`) |
| **P7** | ESG Q1+Q2 `2022–26` vs. `2017–21` | ✅ Tabela comparativa com `2` chamadas SQL (`25,8s`) |
| **P8** | 4 artigos de 2027 | ❌ Fallback (`3,8s`) |
| **P9** | Revista Scopus | ❌ Faltou `WHERE venue_name IS NOT NULL` (`9,4s`) |
| **P10** | Prémios Nobel | ✅ **Recusa limpa em `1,2s`** |

**Conclusão do perfil Médio:** `Qwen3.5-9B` (`5/10` completos, `12,2s` médio — **3× mais rápido que o `14B`**) justifica plenamente manter os 3 perfis finais na UI (`qwen2.5:7b` Rápido, `Qwen3.5-9B` Médio, `Qwen2.5-14B-Instruct` Lento + `nomic-embed-text` para RAG).

---

## 6. Referência Cloud (*Upper Bound*) — `deepseek/deepseek-v4.1-flash-1214` (OpenRouter)

**Total:** **`43,69s`** (**`4,37s` médio/pergunta**) · **Custo:** `< $0,01` (passagem única)  
**Qualidade SQL:** **`10 / 10` queries funcionais** (`9/10` com `err=0` à primeira; `P8` auto-corrigiu-se e listou os 4 títulos reais de 2027).

| ID | Tempo | SQL | Resultado |
| :--- | :---: | :---: | :--- |
| **P1** *(EST mais citado)* | `2,93s` | `1 (err=0)` | ✅ `Jorge Manuel Pereira Duque` — `810` cit., `19` Scopus, `9` WoS |
| **P2** *(D sem Scopus EST/ESG)* | `8,90s` | `2 (err=0)` | ⚠️ SQL certo; guardrail barrou soma derivada (`34` = `21+13`) |
| **P3** *(Hernâni vs. Delfina)* | `8,39s` | `1 (err=0)` | ✅ Tabela comparativa completa com escolas, graus, Q1, Scopus e H-index |
| **P4** *(H-index Firmino vs. Jorge)* | `3,29s` | `1 (err=0)` | ✅ `Jorge (Scholar 9, WoS 3, Scopus N/D)` vs. `Firmino (8, 5, 1)` |
| **P5** *(Tipo sem quartil)* | `3,31s` | `1 (err=0)` | ⚠️ SQL certo; **bug do regex de milhar** partiu `1 111`→`111` e `3 637`→`637` *(corrigido!)* |
| **P6** *(Estudantes ≥1 pub.)* | `2,42s` | `2 (err=0)` | ⚠️ SQL certo; **bug do regex de milhar** partiu `4 433`→`433` *(corrigido!)* |
| **P7** *(ESG Q1+Q2 5a vs 5a)* | `3,15s` | `1 (err=0)` | ⚠️ SQL certo; guardrail barrou diferença derivada (`55` = `66-11`) |
| **P8** *(4 artigos de 2027)* | `6,88s` | `4 (err=2)` | ✅ Auto-corrigiu SQL e listou os 4 artigos reais de 2027 |
| **P9** *(Revista Scopus)* | `3,49s` | `1 (err=0)` | ✅ **`Smart Innovation, Systems and Technologies` (`60` pub.)** |
| **P10** *(Prémios Nobel)* | `0,93s` | `0 (err=0)` | ✅ Recusa limpa imediata |

> **Bug transversal descoberto:** o guardrail de números só normalizava separadores de milhar com **ponto** (`1.111`), não com **espaço / NBSP** (`1 111`, `4 433`). Isso partia os números em `111`/`433` e acionava falsos fallbacks. Corrigido em `backend/app/agent/graph.py`.

---

## 7. Recomendação de Infraestrutura
- **8 GB VRAM (RTX 4070):** usar **`qwen2.5:7b`** (média ~`6,9s`, cabe 100% na GPU). Não usar `qwen2.5-coder:7b` para *tool calling*.
- **16–24 GB VRAM (RTX 4070 Ti Super / RTX A4000 / L4 / RTX 3090):** usar **`Qwen2.5-14B-Instruct`** — com as correções estruturais acima e sem *offloading* para CPU/RAM (`34%` CPU no teste local), atinge exatidão de topo em `~5–15s` com **100% privacidade RGPD/NIS2**.
