---
name: epistemic-benchmark
description: Run the synthetic fixture benchmark suite, verify Gemini 4 and 3.8 thinkingLevel calibration across FREE, ECONOMY, BALANCED, and ULTRA profiles, and audit model lifecycle freshness with just check-models.
---

# Epistemic Benchmark & Model Calibration Skill

Use this skill when evaluating epistemic calibration, benchmarking active LLM profiles, verifying `thinkingLevel` vs. `thinkingBudget` behavior, or checking model lifecycle freshness and sunset dates.

---

## 1. Core Commands

```bash
# Audit active COST_PROFILES, sunset dates, pricing parity, and harness alignment (offline)
just check-models
poetry run credence models check

# Query live Gemini API AND local `agy models` catalog to surface newly released, rotated, or retiring models
poetry run credence models check --live

# Run synthetic fixture benchmark suite and profile inspection
just benchmark
just config-verify
credence profile list

# Pre-flight dry run ($0.00 spend, zero network calls) & live multi-provider corpus tournament
# Defaults to local Antigravity CLI harness (--venue auto -> AntigravityCLIProvider at $0.00 API cost)
poetry run python -m credence.pipeline.cross_model_benchmark --dry-run --max-spend-usd 6.00
# Run multi-provider calibration corpus tournament (defaults to local Antigravity CLI at $0.00 spend)
poetry run python -m credence.pipeline.cross_model_benchmark --venue auto --max-spend-usd 6.00 --output data/benchmarks/tournament_v2_26_results.json

# Run domain-agnostic longitudinal audit replay against historical baselines (local-first --venue auto)
just replay --baseline web/credence.report/reports.json --profile balanced --dry-run
poetry run credence replay --baseline web/credence.report/reports.json --source auto --venue auto --profile balanced --model gemini-4-hydrogen --output /tmp/replay_delta.json --markdown-out /tmp/replay_delta.md

# Direct commercial API venue override (enforces fail-closed pricing + hard spend cap before every request)
poetry run python -m credence.pipeline.cross_model_benchmark --venue api --models gemini-4-hydrogen,gemini-4-neon --max-spend-usd 6.00

# Run bicameral shadow audits & federation bridge experiments
just experiment shadow-audit
just experiment federation-bridge

# Run hermetic unit & integration benchmark tests (isolated to tmp_path; never mutates data/benchmarks/)
poetry run pytest tests/unit/pipeline/test_model_registry.py tests/unit/pipeline/test_adapters.py tests/unit/pipeline/test_cost_profiles.py tests/unit/pipeline/test_cross_model_benchmark_unit.py tests/integration/test_cross_model_benchmark.py -v
```

---

## 2. Active Antigravity-Aligned Cost Profiles (Gemini 4 & Helium)

All active `COST_PROFILES` (`OFFLINE`, `FREE`, `ECONOMY`, `BALANCED`, `ULTRA`) are wired directly into `evaluate_snapshot` via `get_llm_provider(..., model_id=...)` (including real triage and ambiguity escalation routing). All LLM profiles align with Google's active Antigravity-signaled model catalog (`gemini-4-hydrogen`, `gemini-helium`, `gemini-4-neon`, `gemini-4-carbon`) and use `thinkingConfig.thinkingLevel` (`minimal` | `low` | `medium` | `high`), never combining `thinkingLevel` and `thinkingBudget` in the same request (which returns `400 Bad Request` on Gemini 4):

| Profile | Primary Model | Escalation Model | Triage Model | Thinking Level | Intended Role |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`OFFLINE`** | `offline-heuristic` | `offline-heuristic` | `offline-heuristic` | `minimal` (no LLM) | Guaranteed `$0.00` structural heuristic fallback & air-gapped runs |
| **`FREE`** | `gemini-4-hydrogen` | `gemini-4-hydrogen` | `gemini-4-hydrogen` | `minimal` | Zero-spend / free-tier smoke runs (`250k tok/day`) |
| **`ECONOMY`** | `gemini-4-hydrogen` | `gemini-4-hydrogen` | `gemini-4-hydrogen` | `low` (`minimal` triage) | High-throughput dev & sentinel screening (`$0.15/day`) |
| **`BALANCED`** | `gemini-4-hydrogen` | `gemini-4-neon` | `gemini-4-hydrogen` | `medium` (`minimal` triage) | Pareto-optimal production default with ambiguity escalation (`$0.50/day`) |
| **`ULTRA`** | `gemini-4-neon` | `gemini-4-carbon` | `gemini-4-hydrogen` | `high` (`low` triage) | Deep forensic / long-form & escalation audits (`$5.00/day`) |

### Reasoning Configuration Contract (`compute_thinking_config`)
- **Gemini 4, Helium & 3.8 (`thinking_mode = "level"`)**: Always emit `thinkingConfig: {"thinkingLevel": "..."}` and never send `thinkingBudget`. Legacy integer budgets map deterministically (`0 -> "minimal"`, `<=1024 -> "low"`, `<=4096 -> "medium"`, `>4096 -> "high"`).
- **Legacy Replay Models (`thinking_mode = "budget"`)**: Deprecated/retired models (`gemini-2.5-flash-lite`, `gemini-3.7-flash`, `gemini-3.6-flash`, `gemini-3.1-pro`, `gemini-2.0-flash-lite`, `gemini-1.5-pro`) remain in `credence/pipeline/model_registry.py` strictly for historical replay or explicit Vertex Model Garden overrides; active `COST_PROFILES` must never reference them.
- **Surface Alignment Note (Harness vs. API)**: Every active LLM model in `COST_PROFILES` declares `"antigravity-harness"` in `model_registry.py`'s `supported_surfaces` so Antigravity's model catalog (`agy models`, audited by `credence models check --live`) serves as an active freshness signal. Rotated-off harness models (`gemini-3.8-flash`, `gemini-4-argon`, `gpt-oss-120b`) and other valid API/Vertex/Ollama models remain supported via explicit CLI/env overrides, and `compute_call_cost_usd` fails closed on unpriced billable API models.

### Local-First Antigravity Execution Policy (`agy` Before Paid APIs)
- **Default to Local Harness (`--venue auto`)**: Before invoking paid external REST APIs (`--venue api`) or asking the operator to raise cloud/AI Studio billing caps, verify `agy models` and run `"antigravity-harness"` models locally through `AntigravityCLIProvider` (`$0.00` external billing). Use `just benchmark-tournament` as the standard entrypoint.
- **Catalog Rotation Override (`--model <slug>`)**: Check `agy models` before batch replays; when a profile's default model rotates off the local `agy` catalog (e.g., `gemini-3.8-flash` in Dec 2026), pass an explicit active harness model (`--model gemini-4-hydrogen`, `--model gemini-4-neon`, or `--model claude-sonnet-5-5`) with `--venue auto` or `--venue agy` to stay at `$0.00` external billing.
- **`agy --print` Flag Order Quirk**: `--print` consumes the immediately following token as the prompt; always pass `--print="<prompt>"` (with `=`) and place `--model <slug>`, `--output-format json`, and `--disable-slash-commands` separately.
- **Batch Tuning for `high` Thinking Models**: Default `--batch-size 8` works cleanly for `low`/`medium` models; drop to `--batch-size 4` (or `1`) for `high`-deliberation models like `gemini-4-carbon` to avoid 180s per-batch timeouts.

### Longitudinal Replay Regression Gate (`credence replay`)
- **Two-Stage Gate Before Catalog Resealing**:
  1. Run `just replay --baseline web/credence.report/reports.json --profile balanced --dry-run` first to audit synthetic-URL/dummy-hash filtering (including disguised sequential-hex hashes under real domains), archived DOM hit rate (`data/snapshots/` by SHA-256 + canonical URL), and API-equivalent cost.
  2. Run **Stage 1** (stratified landmark + control cohort + cross-family consensus + `compute_consensus_verdict` Galileo/rogue check), then **Stage 2** (full authentic cohort + Plan 4 `MATTR` entropy audit).
  3. **Stop-on-Regression Rule**: If any control spikes above `LOW_SUSPICION`, emitted $G < 1.00$, satire misclassifies, or single-source blotter/COI anchors drop, STOP and remediate with seam unit tests + targeted re-replay before resealing `reports.json` or `genesis_attestations.json`.
- **`v2.27.0` Empirical Replay Reference (`$0.00` external spend via `agy`)**: Post-remediation `gemini-4-hydrogen` achieved $G = 1.00$, Spearman $\rho = 0.8664$, `0/14` `SPJ-4.2` false positives, Tier A DCIs across controls (`100.0` ProPublica/NPR, `96.2` The Markup at `100%` bylines), and `42.2`/`41.4` (`SUSPICIOUS`) single-source blotter fidelity on SR-347 alongside `0.873`–`0.891` Plan 4 `MATTR` entropy (`0` false astroturf flags across `N = 74`).

### Dual-Track Open-Weights Protocol (Colab GPU / Local Ollama)
- **Always Pair Track A + Track B:** Never ship open-weights routing recommendations from synthetic Track A (`calibration_corpus_v1.json`) alone — non-reasoning `8B`–`70B` models pass synthetic smoke checks while collapsing to `5/6`–`6/6` control false positives on full-length archived journalism (`Track B`). Always run both tracks using Credence's canonical `_evaluate_model_on_corpus` and `credence replay` cohort harness.
- **Bounded Local Concurrency & KV Cache Tuning:** Start Ollama with `OLLAMA_NUM_PARALLEL=2`, `OLLAMA_FLASH_ATTENTION=1`, and `OLLAMA_KV_CACHE_TYPE=q8_0`, and wrap the provider in `_MeteredReplayProvider(provider, concurrency=2)` matching `OLLAMA_NUM_PARALLEL` so 14-cluster `asyncio.gather` bursts never hit 60-second HTTP timeouts.
- **Cross-Vendor Factory Isolation:** Preserve `resolve_compatible_model_id` across all `get_llm_provider(...)` and `resolve_role_provider(...)` paths so Gemini profile defaults never leak into single-key Ollama, Claude, OpenAI, or DeepSeek sessions.

---

## 3. Bicameral Experimentation & Controlled Independent Variables

When running cross-environment benchmarks or shadow audits, enforce the controlled variable matrix:
- **Dev Tier**: `ECONOMY` / `FREE` profile (`minimal`/`low` thinking), SQLite storage, ephemeral keypair.
- **Prod Tier**: `BALANCED` / `ULTRA` profile (`medium`/`high` thinking), PostgreSQL/S3, sovereign root Ed25519 key.
- **Pre-Flight Gate**: Run `just config-verify`, `just check-models`, and `cross_model_benchmark --dry-run` before recording official benchmark measurements to confirm zero key collision, verified profile separation, spend-cap compliance (`<= $6.00`), and zero retiring models.

---

## 4. Synthetic Fixture Calibration & Empirical Tournament Baselines

- **Synthetic Fixture Scenarios**: Ground-truth news, logical fallacy op-eds, deceptive pattern checkouts, and satire/parody articles.
- **Required Calibration Floors**: 100% verbatim citation grounding ($G = 1.00$), Poe's Law satire neutralization (`1.00` rate), and cascaded Dev-to-Prod triage filtering to preserve FinOps headroom.
- **`v2.26.0` Live Antigravity Frontier Baseline (`data/benchmarks/tournament_v2_26_results.json`, `run_mode: "live_empirical"`, synthetic LLM-labeled `N=104`, `$0.00` spend)**: `gemini-4-argon` (`medium`) and `gemini-4-hydrogen` (`low`) led at `0.7000` Detection F1, `1.0000` Precision, `1.0000` Grounding ($G$), and `1.0000` Satire Neutralization at `$0.1490` / `$0.1357` per 1k commercial API equivalent (batch-amortized P50 `batch÷8`), while `gemini-4-carbon` (`high`, `batch÷4`) demonstrated the cognitive-satiation latency wall (75,234 thinking tokens, 33.1s amortized P95, 32 timeouts). Uncredentialed models (`deepseek-r1`, `meta/llama-3.3-70b-instruct-maas`) were transparently recorded in `skipped_models` with zero extrapolated metrics.
- **`v2.32.0` Live Colab GPU Open-Weights Baseline (`data/benchmarks/tournament_v2_32_open_weights.json`, `run_mode: "live_empirical"`, Ollama `0.40.25` on `NVIDIA L4` & `NVIDIA A100-SXM4-40GB`, `$0.00` API spend)**: Dual-track evaluation across Track A (`N=104` synthetic corpus, `batch_size=1` `single_article_ms` + 24-article `batch_size=4` probe) and Track B (`N=12` real archived DOM cohort: `6` `inmaricopa.com` + `6` investigative controls). Key finding: `ollama/llama3.1:8b` (`F1=0.6667` via `P=0.5000/R=1.0000`, `Satire=0.0000`), `ollama/gemma3:27b` (`F1=0.7544`), and `ollama/llama3.3:70b-instruct-q3_K_M` (`F1=0.7091`) all collapse to `6/6` control false positives on Track B, whereas reasoning-distilled **`ollama/deepseek-r1:14b`** (`Q4_K_M`, L4) achieved the highest open-weights `RuleMicroF1=0.3784` and strongest Track B separation (`InMaricopaMean=57.72` vs. `ControlsMean=34.23`, `FP>LOW=2/6`, Spearman $\rho=0.5552$, scoring NPR `0.0 CLEAN` and The Markup `11.0 CLEAN`).
- **Retracted `v2.19.0` Projection Fixture (`data/benchmarks/model_garden_tournament_results.json`, `run_mode: "illustrative_projection"`)**: Deterministic unit-test projection authored in `v2.19.0` for cost-governance schema tests; never executed against live LLM APIs and never cited as empirical data.
