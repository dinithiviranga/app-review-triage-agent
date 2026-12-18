# Architecture

> Status: v0 design (before implementation). Updated as phases land.
> Related: [Roadmap](ROADMAP.md) · [Decisions](decisions/)

---

## 1. Purpose

Mobile teams get hundreds of store reviews after every release, and the useful signal is buried in noise. **app-review-triage-agent** turns raw Play Store and App Store reviews into a short, ranked list of real problems. Each problem is linked to existing GitHub issues and the likely area of the codebase.

- **Who it's for:** mobile engineers and leads checking release health
- **Input:** an app identifier (store IDs + GitHub repo)
- **Output:** a Markdown release health report
- **First target:** [Immich](https://github.com/immich-app/immich) (open-source Flutter app)

---

## 2. System overview

```
                      ┌──────────────────────┐
                      │   CLI  (triage ...)  │
                      └──────────┬───────────┘
                                 │
   ┌─────────────────────────────▼─────────────────────────────┐
   │                    DETERMINISTIC PIPELINE                 │
   │                                                           │
   │  ┌─────────┐   ┌───────────┐   ┌──────────┐   ┌────────┐  │
   │  │  fetch  │──►│ classify  │──►│ cluster  │──►│  rank  │  │
   │  └─────────┘   └───────────┘   └──────────┘   └────────┘  │
   │   Play/App       LLM call        LLM call       pure      │
   │   Store          per batch       per batch      Python    │
   └─────────────────────────────┬─────────────────────────────┘
                                 │ top N clusters
   ┌─────────────────────────────▼─────────────────────────────┐
   │                  AGENTIC INVESTIGATION                    │
   │                                                           │
   │      ┌──────────────── agent loop ────────────────┐       │
   │      │  LLM picks tool → run → observe → repeat   │       │
   │      └───────┬───────────┬───────────┬────────────┘       │
   │              ▼           ▼           ▼                    │
   │      search_github   search_code  get_recent   write_bug  │
   │      _issues                      _commits     _report /  │
   │                                                draft_reply│
   └─────────────────────────────┬─────────────────────────────┘
                                 │ findings + traces
                      ┌──────────▼───────────┐
                      │   report (Markdown)  │
                      └──────────────────────┘

   Cross-cutting:  llm (provider layer) · cache · config · tracing
```

**Core design choice:** stages with known steps are a deterministic pipeline. Only investigation, where the right next step depends on what was found, is agentic. See [ADR-0001](decisions/).

---

## 3. Layering (clean architecture mapping)

| Layer | Modules | Flutter / clean architecture equivalent |
|---|---|---|
| Presentation | `cli`, `report` | Widgets / UI |
| Domain | `models`, `pipeline`, `agent` | Entities + use cases |
| Data | `fetch`, `github`, `llm`, `cache` | Repositories + data sources |
| Infrastructure | `config`, `tracing` | DI / environment |

**Dependency rule:** domain code depends on **interfaces** (`LLMClient`, `ReviewSource`, `CodeHost`), never on concrete providers. Concrete implementations are wired in at the CLI entry point. That's what makes swapping Gemini for Claude, or Immich for another app, a config change.

---

## 4. Components

| Module | Responsibility | Depends on | Phase |
|---|---|---|---|
| `config` | Load typed settings from `.env` | pydantic-settings | 0 |
| `models` | Domain types (§5) | pydantic | 0 |
| `fetch` | Pull reviews from stores, normalise to `Review` | httpx, google-play-scraper | 0 |
| `llm` | Provider-agnostic chat + structured output + tool calling | openai (compatible API) | 0–1 |
| `cache` | Disk cache for LLM responses and fetched data | stdlib (json/hashlib) | 1 |
| `pipeline.classify` | Review → `ClassifiedReview` (batched) | llm | 1 |
| `pipeline.cluster` | Group classified reviews into `Cluster`s | llm | 1 |
| `pipeline.rank` | Score and order clusters | pure Python | 1 |
| `github` | Read-only GitHub REST client (issues, code search, commits) | httpx | 2 |
| `agent.tools` | Tool definitions + implementations | github, llm | 2 |
| `agent.loop` | Run the tool-calling loop with guardrails | llm, tools | 2 |
| `tracing` | Record every LLM call and tool call per run | stdlib | 2 |
| `report` | Render clusters + findings to Markdown | models | 1–2 |
| `cli` | Entry point, wiring | everything | 0 |
| `evals` (top-level) | Labelled datasets + scoring scripts | pipeline, agent | 3 |

### Key interfaces

```python
class ReviewSource(Protocol):
    def fetch(self, app: AppConfig, limit: int) -> list[Review]: ...


class LLMClient(Protocol):
    def complete(self, messages: list[Message]) -> str: ...
    def structured(self, messages: list[Message], schema: type[T]) -> T: ...
    def with_tools(self, messages: list[Message], tools: list[ToolSpec]) -> LLMTurn: ...


class CodeHost(Protocol):
    def search_issues(self, repo: str, query: str) -> list[IssueRef]: ...
    def search_code(self, repo: str, query: str) -> list[CodeRef]: ...
    def recent_commits(self, repo: str, path: str, since: date) -> list[CommitRef]: ...
```

---

## 5. Data model

```
AppConfig
  name: str                    # "immich"
  play_id: str                 # "app.alextran.immich"
  app_store_id: str            # "1613945652"
  github_repo: str             # "immich-app/immich"
  code_paths: list[str]        # ["mobile/"] – narrows code search

Review                                         (Phase 0)
  id, store: Store, rating: 1–5, title?, text,
  app_version?, created_at, thumbs_up

ClassifiedReview                               (Phase 1)
  review: Review
  category: bug | crash | performance | feature_request | ux | praise | other
  sentiment: -1.0 … 1.0
  severity: low | medium | high | critical
  summary: str                 # one-line, normalised wording
  platform_hint?: str          # e.g. "Android 15", "iPhone 16"

Cluster                                        (Phase 1)
  id, label: str               # "Background backup stops after update"
  category
  review_ids: list[str]
  count, avg_rating, platforms: {android, ios}
  versions: list[str]
  score: float                 # see §6.4

Finding                                        (Phase 2)
  cluster_id
  matched_issues: list[IssueRef]   # url, title, state, confidence
  code_areas: list[CodeRef]        # path, reason, confidence
  bug_report: str                  # Markdown
  suggested_reply: str
  status: known_issue | likely_new | unclear
  trace_id

Trace                                          (Phase 2)
  id, cluster_id, steps: [ {type: llm|tool, name, input, output, tokens, ms} ]
  total_tokens, est_cost_usd, stop_reason
```

---

## 6. Data flow

### 6.1 Fetch
1. CLI resolves `AppConfig` (from `apps.toml` or built-in defaults)
2. `PlayStoreSource` and `AppStoreSource` each return `list[Review]`
3. Reviews are de-duplicated by `id` and saved to `data/raw/<app>_<store>.json` (git-ignored)

### 6.2 Classify
- Reviews are sent in **batches** (e.g. 20 per call) to save tokens and requests
- The LLM returns a list of `ClassifiedReview` validated against a Pydantic schema
- Invalid output → retry once with the validation error in the prompt → then mark `other`

### 6.3 Cluster
- Filter out `praise` and `other`
- Two-step LLM approach:
  1. Propose cluster labels from a sample of summaries
  2. Assign each review to a label (or "new")
- Later option: embeddings + similarity if LLM clustering is unstable (an ADR decides)

### 6.4 Rank
```
score = count × severity_weight × recency_weight × (6 − avg_rating) / 5
severity_weight: low 1, medium 2, high 3, critical 5
recency_weight:  1.0 for last 7 days, decaying to 0.3 at 30 days
```
Pure Python, fully unit-testable. Top N (default 5) go to the agent.

### 6.5 Investigate (agent)
For each top cluster:

```
messages = [system prompt, cluster summary + sample reviews]
loop (max 8 steps, max $0.05 per cluster):
    turn = llm.with_tools(messages, TOOLS)
    if turn.tool_calls:
        for call in turn.tool_calls:
            result = run_tool(call)        # read-only, time-limited
            trace.record(call, result)
            messages.append(tool_result(result))
    else:
        finding = parse_final_answer(turn)  # validated against Finding schema
        break
else:
    finding = Finding(status="unclear", ...)   # step limit hit
```

**Tools**

| Tool | Purpose | Side effects |
|---|---|---|
| `search_github_issues(query)` | Find existing reports | None (read-only) |
| `search_code(query)` | Find files related to the complaint, scoped to `code_paths` | None |
| `get_recent_commits(path, since)` | What changed recently in that area | None |
| `write_bug_report(...)` | Format a structured bug report | None (returns text) |
| `draft_reply(...)` | Draft a user-facing store reply | None (returns text) |

### 6.6 Report
`examples/<app>-<date>.md` with:
- Summary (reviews analysed, date range, rating distribution by version)
- Top clusters table
- Per cluster: finding status, matched issues, likely code areas, bug report, sample quotes (short, anonymised)
- Run stats: tokens, estimated cost, model used

---

## 7. Cross-cutting concerns

### LLM provider layer
- One `OpenAICompatibleClient` covers Gemini, Groq and others via `base_url`
- Provider and model come from `.env`: switching is a config change
- Every call goes through the cache and tracing layers

### Caching
- Key = hash(model + messages + schema/tools)
- Stored in `data/cache/` (git-ignored)
- Why: free-tier limits, reproducible evals, faster iteration

### Rate limits and retries
- Exponential backoff on 429/5xx (max 3 retries)
- Configurable delay between calls for free tiers

### Configuration
| Variable | Purpose |
|---|---|
| `LLM_BASE_URL` | Provider endpoint |
| `LLM_API_KEY` | Provider key |
| `LLM_MODEL` | Model name |
| `GITHUB_TOKEN` | Fine-grained, public repos, read-only |
| `MAX_AGENT_STEPS` | Default 8 |
| `MAX_COST_PER_RUN_USD` | Default 0.50 |

### Observability
- Every run writes `data/traces/<run_id>.json`
- `triage trace <run_id>` prints a readable step-by-step view (useful for debugging and demos)

### Security and privacy
- Secrets only in `.env` (git-ignored); `.env.example` committed
- GitHub token is read-only; **no tool writes to third-party repos**
- Raw reviews never committed; reports use short, anonymised quotes (no usernames)
- Prompt-injection awareness: review text and issue text are **untrusted data**. They're placed in clearly delimited blocks, and no tool has write power, so a malicious review can't cause harm

---

## 8. Testing strategy

| Level | What | How |
|---|---|---|
| Unit | Parsers, ranking, report rendering | pytest, fixtures, no network |
| Contract | LLM output schemas | Recorded responses from `data/cache` replayed in tests |
| Agent | Loop control (step limit, cost limit, tool errors) | Fake `LLMClient` that returns scripted turns |
| Eval | Quality of classification and issue matching | `evals/` scripts against hand-labelled data (Phase 3) |

CI runs unit, contract and agent tests on every push. Evals run manually, or on a small fixed sample in CI.

---

## 9. Project layout

```
app-review-triage-agent/
├── src/review_triage/
│   ├── config.py
│   ├── models.py
│   ├── fetch/          # play_store.py, app_store.py
│   ├── llm/            # base.py (Protocol), openai_compat.py
│   ├── cache.py
│   ├── pipeline/       # classify.py, cluster.py, rank.py
│   ├── github/         # client.py
│   ├── agent/          # loop.py, tools.py, prompts.py, guardrails.py
│   ├── tracing.py
│   ├── report/         # markdown.py
│   └── cli.py
├── evals/
├── tests/
├── docs/
│   ├── ROADMAP.md
│   ├── architecture.md
│   └── decisions/
├── examples/
├── .env.example
└── README.md
```

---

## 10. Non-goals (v1)

- Writing to third-party repos (no issue creation on Immich)
- Web UI or mobile frontend
- Exact root-cause detection (reviews don't contain stack traces)
- Real-time or streaming ingestion
- Multi-language reviews (English only in v1)

---

## 11. Constraints and known limitations

- **Free-tier rate limits** shape the design: batching, caching, request delays
- **App Store feed** returns only recent reviews (~500 per country)
- **Store scraping** is unofficial: keep volumes small, cache locally
- **Code areas are "likely", not certain.** Precision comes mainly from issue matching
- **LLM non-determinism:** temperature 0, cached responses and schema validation reduce it but don't remove it

---

## 12. Open design questions

| Question | Decide by | Options |
|---|---|---|
| Clustering method | Phase 1 | LLM two-step vs embeddings + similarity |
| Agent output format | Phase 2 | Final JSON answer vs a dedicated `submit_finding` tool |
| Use an agent SDK? | After Phase 2 | Keep hand-written vs Claude Agent SDK / OpenAI Agents SDK / PydanticAI |
| Second app | Phase 4 | Signal, Wikipedia, Bitwarden |
