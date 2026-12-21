---
name: docs-verification
description: Honest, change-scoped documentation and living-blog verification using branch impact discovery (just docs-impact), 4-tier fresh-reader persona cascades, non-blocking Mk.1 Eyeball advisories, and selective on-demand Full-Read sweeps.
---

# Credence Documentation Verification Skill (`docs-verification`)

Replaces blanket release-time version stamping with **honest, change-scoped documentation verification** on every branch and **selective on-demand Full-Read sweeps** at milestone boundaries.

> Composes `fresh-reader` (4-tier Top-Down Cascade Sieve + Anti-Over-Inlining) with `credence audit-docs` (`--impact`, `--verify`, `--verify-changed`, `--staleness`, `--check`).

---

## 1. 4-Tier `fresh-reader` Persona Calibration Matrix

`credence audit-docs --impact` and `--staleness` resolve each file's target `reader_level` automatically (`frontmatter.reader_level` override > category default):

| Target `reader_level` | `fresh-reader` Cascade | Default Credence Scope |
| :--- | :--- | :--- |
| **`domain-expert`** | `domain-expert` rigor pass (zero dumbing-down) | `docs/mathematics/*`, `docs/mesh-engineering/*`, `docs/security/*`, `docs/protocols/{scoring,adversarial-defense,mesh-protocol,cross-model-pareto-benchmark}.md`, and opt-in deep dives. |
| **`senior-engineer`** | `senior-engineer` | `architecture.md`, `frontend-architecture.md`, `bootstrap-seeds.md`, `deployment-cloudrun.md`, `invariants.md`, remaining `docs/protocols/*`, `docs/blueprints/*`, `docs/operations/*`, `docs/portability/*`, `docs/agentic/*`. |
| **`junior-engineer`** | `senior-engineer` → `junior-engineer` (+ code accuracy check) | `quickstart-worker.md`, `quickstart-node.md`, `operator-guide.md`, `feature-parity.md`, `tutorials/*`, `walkthroughs/*`, `cookbooks/*`, `integrations/*`, and hands-on engineering `blog/*`. |
| **`vibe-coder`** | `senior-engineer` → `junior-engineer` → `vibe-coder` (+ code accuracy check) | `intro.md`, `quickstart.md`, `quickstart-mcp.md`, `playground.md`, `sitemap.md`, `topic-index.md`, `lab-*`, and general-audience `blog/*`. |
| **`exempt`** | Automated Gate 9 + version parity only | `docs/changelog.md`, `docs/roadmap.md`. |

---

## 2. Mk.1 Eyeball Friendly Standards (Advisory, Not Brittle Hard Gates)

Surfaced as **non-blocking warnings** (exit code `0`) by `just docs-staleness` and checked during `fresh-reader` passes:
- **Reserve backticks for true code & keep whole-doc density low:** Use inline backticks only for runnable commands, CLI flags, file paths, env vars, and code symbols — never plain numbers, scores, ratios, prices, VRAM sizes, or version tags in prose. Keep prose and bullet-list inline-code density under 12% and avoid cramming 5+ code spans into a single bullet or paragraph (`backtick-heavy`).
- **Link formulas instead of repeating raw math inline:** Outside formal derivation pages (`docs/mathematics/*`, `docs/mesh-engineering/*`, `docs/protocols/scoring.md`), replace unexplained inline equations with readable plain-English names linked to the canonical Formula Reference (`/docs/mathematics/formula-reference#formula-...`). Never wrap plain units or percentages in LaTeX (`$<150\text{MB}$` → `<150 MB`, `$\ge 30\%$` → `>= 30%`) and repair unmatched `$` delimiters (`inline-formula-clutter`).
- **Avoid currency-pair `$X ... $Y` math-swallows:** `credence-docs/modules/formatters.js` parses inline `$...$` across a single line, so two bare `$` currency amounts on one line silently swallow the prose between them into `.math-inline`. Write `USD` (e.g., `0.15 USD to 0.60 USD`) or avoid pairing bare `$` signs on the same line.
- **No hardcoded doc inventory counts in landing copy:** Never boast or hardcode total guide/article/playground counts in homepage or navigation prose (keeps landing pages timeless and drift-free).
- **Anti-over-inlining:** Never stuff nested parenthetical glosses or double em-dashes into long sentences. Split into short sentences (`<= 5` lines per paragraph), collapsible `<details>` notes, or linked glosses; keep callout boxes `<= 60` words.
- **Right-shape tables:** Aim for `<= 4–5` columns and short cells (`<= 120` chars). Use subheading + bullet cards for prose comparisons, and `<details>` or linked raw JSON for 7+ metric dumps.
- **Protect the happy path:** Put the working 1-minute path above the fold on quickstarts and walkthroughs; tuck OS corner cases and internals into `<details>` or linked companion docs.
- **Zero zombie padding:** Never append generic filler sections (`## Diagnostic Verification & Invariant Enforcement`, generic 4-invariant closers) to satisfy word counts.

---

## 3. Fast Path: Branch-Scoped Verification (Every Feature / Fix PR)

1. **Discover impacted docs & blogs:** Run `just docs-impact` to see files matched by the subsystem routing map or code references alongside their target `reader_level`.
2. **Update & verify ONLY impacted files:** Edit outdated files against the branch's live code. Run `fresh-reader` cold-start read-only subagents (`invoke_subagent`) down to each edited file's target `reader_level` until zero-edit convergence.
3. **Sync release manifests & branch-edited receipts:** Run `just sync-version <X.Y.Z>`, which bumps `pyproject.toml` and calls `credence audit-docs --verify-changed --base main`. Only files edited on the branch change; `last_edited` is set strictly when a file's body `content_sha256` changed, and untouched files retain their prior `verified_version` and receipts.
4. **Stamp unchanged reviewed docs explicitly (after version bump):** If you reviewed an impacted doc and confirmed it is already accurate without body edits, run `just docs-verify docs/<path>.md` after `just sync-version <X.Y.Z>` so it advances `verified_version` to `v<X.Y.Z>` and `last_verified` without fabricating `last_edited`.

---

## 4. Selective Full-Read Path (On-Demand Corpus Sweep)

Run selectively at milestone boundaries — never as a per-PR merge blocker:

1. **Generate the sweep manifest:** Run `just docs-staleness --lens forensic` to capture per-file version lag, `reader_level`, and non-blocking Mk.1 Eyeball advisories.
2. **Shard by persona & category (zero file overlap):** Partition `docs/` and `blog/` into disjoint batches by `reader_level` (`domain-expert`, `vibe-coder`, `senior-engineer`, `junior-engineer`, living `blog/` shards).
3. **Dual verification per file:**
   - **Code ground-truth check:** Verify CLI commands/flags against `credence/cli/main.py`, model defaults against `credence/config.py` / `model_registry.py`, and recipes against `Justfile` / `just/*.just`.
   - **Calibrated `fresh-reader` pass:** Run pure cold-start read-only readers down to each file's `reader_level`, resolving genuine Mk.1 Eyeball advisories while preserving blog voice and original `date`. Record a Cumulative Triage Ledger (`ACCEPT`, `LINK`, `WON'T DO`, `ALREADY DISMISSED`).
4. **Honest re-stamp after 100% convergence:** Only after all shards converge and pass cross-family verification, run `poetry run credence audit-docs --verify-all --confirm-full-read` (which sets `last_edited` strictly on files whose body `content_sha256` actually changed) and `just check`.
