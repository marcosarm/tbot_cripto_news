# Research Audit Status

Generated from local artifacts on 2026-07-02.

This document records the latest versioned snapshot of the local research audit. The underlying `runs/` artifacts are intentionally ignored by git, so this file captures the decision-relevant state without promoting any signal.

## Boundary

- Mode: `research_only`
- Real trading: `false`
- Promotion claim: `false`
- Paper/live approval: none

## Audit Inputs

- Command: `python -m tbot_cripto_news.cli build-research-audit`
- Scanned path: `runs/**/comparison*.json`
- JSON artifact: `runs/research_audit/research_audit.json`
- Markdown artifact: `runs/research_audit/research_audit.md`
- Audit hash: `457a777cd2a3eef1c9ab1536dd104951dbb2aee898fee6be031f718b93b07096`
- Thresholds: `min_baseline_runs=30`, `near_miss_percentile=0.85`

## Totals

| Metric | Value |
| --- | ---: |
| `comparison_files_scanned` | 7 |
| `comparison_files_skipped` | 0 |
| `comparisons` | 7 |
| `formal_research_ready_true` | 0 |
| `beats_all_baselines_true` | 1 |
| `weak_beats_all_baselines_true` | 1 |
| `near_miss_candidates` | 2 |

## Current Reading

No candidate is promotable by this audit.

The only `beats_all_baselines=true` result is `XRPUSDC long hold=900 delay=0`, but it is weak because the baseline has only 1 run. It should not be used as strategy evidence.

The strongest useful research queue item is `XRPUSDC long hold=900 delay=0` against the pre-announcement 48-run baseline:

| Symbol | Direction | Hold s | Baseline runs | Percentile | Beats all baselines |
| --- | --- | ---: | ---: | ---: | --- |
| `XRPUSDC` | `long` | 900 | 48 | 0.8958 | `false` |

This is a near-miss, not a winning strategy. It is worth expanding only because it is above the baseline mean and close enough to justify broader replication.

## Main Blockers

| Blocker | Count |
| --- | ---: |
| Baseline sample is deterministic and small; expand before judging edge. | 7 |
| Cross-pair and short-side comparisons are still required. | 7 |
| Only one official event has been compared. | 7 |
| `formal_research_ready=false` | 7 |
| `beats_all_baselines=false` | 6 |
| `baseline_runs below min_baseline_runs=30` | 4 |
| `near_miss_percentile>=0.85` | 2 |

## Next Research Step

Use the audit queue to expand independent validation for the near-miss instead of repeating weak baselines.

Recommended next increment:

1. Build a broader pre-announcement or adjacent-window baseline for `XRPUSDC long hold=900 delay=0`.
2. Keep the same event ID, symbol, direction, hold, fees, and `btengine` execution settings.
3. Re-run `compare-btengine-baseline`.
4. Re-run `build-research-audit`.
5. Keep the result `research_only` unless it beats stronger baselines and replication blockers are cleared.

