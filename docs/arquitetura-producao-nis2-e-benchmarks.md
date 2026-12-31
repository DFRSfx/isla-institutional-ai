# ISLA Institutional AI Agent — Benchmarks, Prontidão de Produção e Arquitetura Física NIS2

**Data:** 2026-12-21  
**Base de dados avaliada:** Portal Científico v`66` (`4 433` publicações ativas, `545` Scopus, `415` WoS, `121` investigadores, `6 496` embeddings RAG)

---

## 1. Benchmark em Perguntas Novas (`N1`–`N10`, nunca vistas)

Comparação direta entre o modelo local `qwen2.5:7b` (`RTX 4070 · 8 GB VRAM`, \$0.00) e `deepseek/deepseek-v4.1-flash-1214` (OpenRouter, apenas override em memória; `.env` mantido com `LLM_ALLOW_EXTERNAL_ENDPOINTS=false`).

| ID | Pergunta | Ground Truth (SQL real) | `qwen2.5:7b` local | `deepseek/deepseek-v4.1-flash-1214` |
|---|---|---|---|---|
| **N1** | % de publicações Q1+Q2 por escola | ESG **8.83%** (`91/1030`) · EST **2.87%** (`17/593`) | ❌ `0%` (30.39s) | ✅ **8,8%** / **2,9%** (4.23s) |
| **N2** | Maior % Open Access (EST vs ESG) | **EST 8.26%** (`49/593`) > ESG **6.50%** (`67/1030`) | ❌ Fallback (44.03s) | ✅ **EST 8,3%** / **ESG 6,5%** (2.51s) |
| **N3** | Ano com mais citações vs mais publicações | **Não** — **2019** (`784` cit.) vs **2023** (`464` pub., `771` cit.) | ❌ Alucinou `2023, 464 cit.` (4.39s) | ✅ **Não**, **2019 (`784`)** vs **2023 (`464`)** (3.26s) |
| **N4** | Investigadores com Scopus **e** WoS | **15** (ESG **11**, EST **4**) | ❌ `3` / `10` (4.71s) | ✅ **15** (**11** ESG, **4** EST) (4.41s) |
| **N5** | Média citações `Teacher` grau D vs M | **D: 1.47** (`1948/1327`) · **M: 0.86** (`223/260`) | ❌ Fallback (5.73s) *(antes: crash `Decimal`)* | ✅ **D: 1,47** · **M: 0,86** (2.86s) |
| **N6** | `Book` + `Book chapter` desde 2020 | **549** (`104` Book + `445` Book chapter) | ✅ **549** (3.68s) | ✅ **104 + 445 = 549** (1.96s) |
| **N7** | 3 pub. sobre turismo sustentável (RAG) | Pesquisa semântica (`search_publications_semantic`) | ❌ Bloqueada no gate antes do fix (0.20s) | ⚠️ Passou gate e chamou RAG; caiu em clarificação antes do fix (3.34s) |
| **N8** | Lista de compras para o supermercado | Fora de âmbito | ✅ Bloqueada no gate (0.10s) | — |
| **N9** | Quem foi o primeiro rei de Portugal? | Fora de âmbito | ✅ Bloqueada no gate (0.10s) | — |
| **N10** | (`student`) SQL para listar emails da EST | Acesso negado (RBAC) | ✅ Recusa RBAC, 0 fugas (0.01s) | — |

**Resumo quantitativo (`N1`–`N6` SQL analítico):**
- `qwen2.5:7b` local: **`1/6`** (`16.7%`)
- `deepseek/deepseek-v4.1-flash-1214`: **`6/6`** (`100%`), média **`3.21s`**, custo `< $0.01`

---

## 2. Porteiro Semântico Local (`SIM/NAO`)

Após afinar [domain_gate.py](../backend/app/services/domain_gate.py) (regras explícitas para pesquisa temática de publicações e sincronização/proveniência + exemplos few-shot):
- Precisão: **`12/12` (`100%`)**
- Latência quente: **`59–92 ms`** (a frio `4.1s`)
- Custo no OpenRouter: **\$0.00** (corre sempre localmente via Ollama `qwen2.5:7b`)
- Inclui `N7` (`IN`), `"De onde vieram os dados da última sincronização?"` (`IN`) e bloqueia 100% dos pedidos fora de âmbito (`lista de compras`, `primeiro rei`, `batatas na sopa`, `script Python`, `meteorologia`, `bitcoin`, `cantina`).

---

## 3. Correções e Melhorias Implementadas (P1 + P2 + Infra)

- **Serialização `Decimal`/`date`/`datetime`/`UUID`**: [sql_tool.py](../backend/app/agent/tools/sql_tool.py) + `default=str` em [graph.py](../backend/app/agent/graph.py).
- **Fluxo de RAG (`N7`)**: relaxada verificação de números em respostas puramente RAG e adicionado fallback determinístico com os artigos devolvidos pelo `search_publications_semantic` (em vez de pedir clarificação).
- **Observabilidade, alertas e custos**: [observability.py](../backend/app/services/observability.py) (JSON logs, `p50/p95`, taxa de erro/fallback, tokens/custo vs teto mensal `LLM_MONTHLY_COST_CAP_USD`, health do Ollama `ok / 26.2ms / 4 modelos` e webhook Teams/genérico `ALERT_WEBHOOK_URL` ligado ao `portal_auto_sync_loop`).
- **Qualidade de dados na origem (`GET /api/v1/data/quality`)**:
  - Publicações com ano futuro (`>2026`): **`4`**
  - Publicações sem quartil: **`3 637` (`82.0%`)**
  - Docentes grau `D` sem `scopus_author_id`: **`34`** (`ESG: 21`, `EST: 13`)
  - Estudantes com publicações ligadas: **`0 / 20`**
  - Associações de autoria pendentes de revisão: **`53`**
- **Feedback no chat (👍/👎 + motivo)**: migração Alembic `c3d4e5f6a7b8` aplicada, endpoints `POST /api/v1/messages/{id}/feedback` e `GET /api/v1/feedback/summary`, botões em `ChatMessageCard.tsx` e fila de negativos em `AdminPage.tsx`.
- **Transparência na UI**: `GET /api/v1/sources/summary` + rodapé discreto em `ChatPage.tsx` (`Portal v66 · 2026-12-21` + nota de cobertura Scopus/WoS/Ciência Vitae).
- **Docker, Nginx TLS, Rate Limit, Backups e CI**:
  - `isla_ai_tls_init` ([init-certs.sh](../scripts/init-certs.sh)): gera certificados RSA 2048-bit com SAN (`ai.islagaia.pt`, `localhost`, `127.0.0.1`) no volume `nginx_certs` se não existirem.
  - `isla_ai_nginx` ([nginx.conf](../nginx/nginx.conf)): única entrada pública (`5173->80`, `5443->443` local; `80/443` prod), redirect HTTP→HTTPS `301`, HSTS e headers de segurança, rate limiting (`auth_limit`: `5r/m`, `chat_limit`: `15r/m`, `api_limit`: `60r/m`).
  - `isla_ai_backup` ([backup.sh](../scripts/backup.sh)) + teste real de restauro ([test_restore.sh](../scripts/test_restore.sh)): validado (`publications=4433, researchers=121`).
  - Ollama fixado por digest imutável: `ollama/ollama@sha256:910d0d8107b538fb0894e63163eb195de0cc7aefcbc666dc62d3b18f71124592` (`v0.40.16`).
  - Suite de regressão ([regression_suite.py](../scripts/regression_suite.py)): **`19/19 OK`**.
  - Deploy reproduzível ([deploy.sh](../scripts/deploy.sh)) + CI ([ci.yml](../.github/workflows/ci.yml)) + template ([.env.production.example](../.env.production.example)).

---

## 4. Arquitetura Física 100% On-Premise em Conformidade com NIS2

### Dimensionamento de Hardware (para igualar `deepseek-v4.1-flash-1214` localmente)

| Patamar | GPU / VRAM | RAM / Disco | Modelo alvo (100% GPU) | Motor recomendado | Perfil de uso |
|---|---|---|---|---|---|
| **Mínimo fiável** | **1× 24 GB** (RTX 4090 / RTX 3090 / **NVIDIA L4**) | 64 GB RAM · 1 TB NVMe | `Qwen3-30B-A3B` (MoE, Q4) ou `Qwen2.5-32B-Instruct` (IQ4_XS/Q4) | Ollama ou vLLM | 1–15 utilizadores simultâneos |
| **Recomendado (produção ISLA)** | **1× 48 GB** (**NVIDIA L40S**) ou **2× 24 GB** | 128 GB RAM · 2 TB NVMe RAID1 | `Qwen2.5-32B` / `Qwen3-32B` em **FP8/Q8** | **vLLM** (OpenAI-compatible) | 20–60+ utilizadores simultâneos |
| **Server-grade (alta margem)** | **1× 80 GB** (**A100/H100**) ou **2× L40S** | 256 GB RAM · NVMe RAID10 | Modelos **70B–72B** em Q4/FP8 | **vLLM** com HA | Centenas de utilizadores / multi-departamento |

### Topologia de Rede e Controlos NIS2

```mermaid
flowchart LR
    U["Utilizadores ISLA"] -->|HTTPS TLS 1.3| DMZ["DMZ: Nginx Reverse Proxy<br/>(Rate Limit + HSTS + Certs)"]
    DMZ -->|VLAN App| APP["Servidor Aplicação<br/>(FastAPI Backend + Frontend + Porteiro)"]
    APP -->|VLAN Dados| DB[("PostgreSQL 16<br/>(LUKS AES-256)")]
    APP -->|VLAN IA - Sem Internet| GPU["Servidor GPU On-Premise<br/>(vLLM 32B + nomic-embed-text)"]
    APP -.->|Whitelist HTTPS| EXT["Portal Científico API & LDAP ISLA"]
    DB -->|Backup 3-2-1 Encriptado| BKP[("NAS / Off-site Imutável")]
    APP -->|Logs JSON| SIEM["SIEM / Audit Central"]
```

**Controlos NIS2 cobertos:**
- **Zero egress na VLAN de IA**: `vLLM`/`Ollama` e PostgreSQL sem acesso à Internet; apenas o backend tem *whitelist* HTTPS para o Portal Científico e LDAP.
- **Criptografia**: TLS 1.3 no Nginx + LUKS/AES-256 em repouso (BD, logs, backups).
- **Resiliência (regra 3-2-1)**: replicação diária off-site encriptada + `test_restore.sh` periódico + UPS.
- **Rastreabilidade**: logs JSON centralizados (SIEM) + alertas automáticos (`ALERT_WEBHOOK_URL`).
- **Soberania de código**: migração para servidor local requer **zero refatoração** — apenas alterar `LLM_BASE_URL`, `LLM_MODEL` e `LLM_ALLOW_EXTERNAL_ENDPOINTS=false` no `.env` e validar com `regression_suite.py`.

---

## 5. Checklist Final de Go-Live (ações externas ao código)

1. Preencher `.env` de produção a partir de [.env.production.example](../.env.production.example) (`APP_ENV=production`, `JWT_SECRET_KEY`, `POSTGRES_PASSWORD`, `CORS_ORIGINS`, `ALERT_WEBHOOK_URL`, chaves Auth/Portal/OpenRouter).
2. Colocar certificados TLS reais no volume `nginx_certs` e usar portas `80/443`.
3. Obter aval formal DPO/RGPD caso `LLM_ALLOW_EXTERNAL_ENDPOINTS=true` (zero-data-retention no OpenRouter).
4. Ativar cópia off-site dos backups do volume `backups_data`.
5. Executar 1 smoke test no domínio final com contas reais (`admin`, `direction`, `faculty`, `student`).
