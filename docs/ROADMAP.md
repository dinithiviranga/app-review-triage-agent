# Roadmap

> Related: [Architecture](architecture.md) · [Decisions](decisions/)

---

## 1. Problem

Mobile teams receive hundreds of store reviews after every release. The useful signal ("backup broke in v2.4 on Android 15") is buried in noise ("love it!", "5 stars"). Reviews are rarely read systematically, and they are rarely connected to known GitHub issues.

## 2. What the agent does

Given an app, the agent:

1. Fetches recent Play Store and App Store reviews
2. Classifies each review (bug, crash, feature request, praise, other) with sentiment and severity
3. Groups similar complaints into issue clusters
4. Ranks the clusters by impact
5. For the top clusters, decides which tools to use to:
   - search the app's GitHub issues for an existing report
   - identify the likely area of the codebase involved
   - write a structured bug report and draft a user-facing reply
6. Produces a release health report in Markdown

**First target: [Immich](https://github.com/immich-app/immich).** It's an open-source Flutter app with public code and issues, and its frequent releases produce review spikes worth analysing.

---

## 3. Scope

### In scope (v1)
- Immich (Android and iOS reviews)
- CLI: `triage fetch`, `triage run`
- Markdown report output
- Read-only GitHub access (issues, code search, commits)
- A hand-labelled evaluation set

### Out of scope (v1)
- Creating issues on third-party repositories
- Web UI or mobile frontend
- Exact root-cause detection
- Multiple apps (see Phase 4)

### Known limitation
Reviews don't contain stack traces. The agent identifies **existing issues and likely code areas**, not exact bugs.

---

## 4. Design principles

- **Pipeline first, agent where needed.** Stages with known steps (fetch, classify, cluster, rank) are deterministic. Only the investigation step, where the next step depends on what was found, is agentic.
- **Hand-written agent loop.** The loop is implemented directly before evaluating any agent SDK, so its behaviour is fully visible and testable.
- **Provider-agnostic LLM layer.** The model provider is a configuration setting, which makes it possible to compare models on quality and cost.
- **Read-only by default.** No tool can write to external systems.
- **Measured, not assumed.** Quality is tracked with evals, not anecdotes.

---

## 5. Tech stack

| Concern | Choice |
|---|---|
| Language | Python 3.12+ |
| Packaging | `uv` |
| Play Store reviews | `google-play-scraper` |
| App Store reviews | Apple customer reviews RSS feed |
| LLM client | OpenAI-compatible API (Gemini, Groq, others via `base_url`) |
| Structured output | Pydantic |
| GitHub | REST API via `httpx` (read-only token) |
| CLI | Typer |
| Tests / lint | pytest, ruff |
| CI | GitHub Actions |
| Stretch | TypeScript MCP server |

---

## 6. Phases

Each phase ends with a tagged release.

### Phase 0: Setup and data fetch → `v0.0`
- Project scaffolding, CI
- Architecture docs and ADRs
- Fetch Immich reviews from both stores
- First LLM call smoke test
- Confirm review volume

### Phase 1: LLM pipeline → `v0.1`
- Provider layer with structured output
- Batched classification with retries and rate-limit handling
- Clustering and ranking
- Markdown report v1 (top clusters with example quotes)

**Exit:** one command produces a readable report of the top issue clusters.

### Phase 2: Tools and agent loop → `v0.2`
- Tools: `search_github_issues`, `search_code`, `get_recent_commits`, `write_bug_report`, `draft_reply`
- Agent loop with guardrails (max steps, max cost, read-only)
- Per-cluster traces
- Report v2 with matched issues and likely code areas

**Exit:** top clusters are linked to existing issues or flagged as likely new, with a trace explaining why.

### Phase 3: Evaluation and polish → `v1.0`
- Hand-labelled classification set (~100 reviews) and accuracy score
- Issue-matching hit rate on ~10 clusters
- Model comparison: quality vs cost
- Eval scorecard in CI on a small fixed sample
- README with demo, architecture, results and limitations

**Exit:** the README explains what the agent does, how well it works, and why it's built this way.

### Phase 4: Extensions (optional)
| Option | Adds |
|---|---|
| TypeScript MCP server | Use the triage tools from MCP-compatible clients |
| Second app (e.g. Signal, Wikipedia) | Shows the agent generalises |
| Scheduled runs | Weekly report via GitHub Actions |
| Agent SDK comparison | Hand-written loop vs SDK |

---

## 7. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Low review volume for the target app | Check counts in Phase 0; fall back to a second app |
| Free-tier rate limits | Batching, local response cache, request delays |
| Store feed changes or limits | Small volumes, local caching |
| Vague code-area findings | Prioritise issue matching; label code areas as "likely" |
| Scope creep | Extensions only after `v1.0` |

---

## 8. v1.0 success criteria

- [ ] CI passing
- [ ] One command produces a release health report
- [ ] Clusters linked to real GitHub issues, with traces
- [ ] Eval scorecard: classification accuracy and issue-match hit rate
- [ ] Model comparison table (quality vs cost)
- [ ] Complete README with demo and limitations
