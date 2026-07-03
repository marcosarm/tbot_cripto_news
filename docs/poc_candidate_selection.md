# POC Candidate Selection

Generated at: 2026-06-24

## Decision

Use `XRPUSDC` as the first real POC candidate.

The best first event is the official Binance zero-fee spot promotion for `BNB/USDC`, `ADA/USDC`, `TRX/USDC`, and `XRP/USDC`:

- Source: https://www.binance.com/en/support/announcement/detail/62a6eb8ae962461abea07b371ee51b9d
- Published at: `2025-08-05 08:00 UTC`
- Event window: `2025-08-12 00:00 UTC` through `2025-10-11 23:59 UTC`
- Candidate trade timestamp for the first btengine replay: `2025-08-12T00:00:00Z`
- Trade venue for POC: `binance_spot`
- Symbol: `XRPUSDC`
- Initial hypothesis: volatility / liquidity regime change, tested both long and short around event start.

This is a POC selection, not a promoted strategy. A single event only validates the pipeline and can produce a case study; it does not prove edge.

## Why XRPUSDC

`XRPUSDC` has the best balance between official dated news, local market-data coverage, and likely sensitivity to exchange-specific news.

Reasons:

- The Binance announcement has a precise publication timestamp and a precise event start timestamp.
- The pair is directly affected in the announcement, not inferred from a broader ecosystem event.
- Local spot data exists at the event start with trades, orderbook, ticker, and taker_flow.
- XRP is smaller and usually more news-sensitive than BTC/ETH/BNB, while still liquid enough to replay without obscure-data issues.
- XRP also has project-level official sources through XRPL pages and release/change material, giving a path to expand beyond exchange announcements.

Main caveat:

- The Binance promotion applied to VIP 2-9 users and Spot Liquidity Providers, so the mechanism is more likely spread/liquidity/volume than a broad retail-fee shock. The POC should test volatility and directional response, but should not assume a bullish-only thesis.

## Candidate Matrix

| Candidate | Official dated news | Local spot coverage | Local futures coverage | News sensitivity | POC fit |
| --- | --- | --- | --- | --- | --- |
| `XRPUSDC` | Strong: Binance official dated promotion; XRPL official/community dated blog data exists | Strong: trades/orderbook/ticker/taker_flow from 2025-07-01 to 2026-06-07 | Usable for simpler trade/orderbook replays through 2025-12-02, but missing mark/ticker/book_depth/taker_flow | Medium/high | Best |
| `DOGEUSDC` | Medium: Dogecoin Foundation RSS is dated, but sparse; fewer precise exchange events found in the first pass | Strong: trades/orderbook/ticker/taker_flow from 2025-07-01 to 2026-06-07 | Similar to XRP futures: trades/orderbook, but missing auxiliary futures streams | High | Good backup |
| `BNBUSDC` | Strong: BNB Chain blog and Binance ecosystem announcements | Strong: trades/orderbook/ticker/taker_flow from 2025-07-01 to 2026-06-07 | Better than XRP/DOGE for orderbook date range, but still missing key futures auxiliary streams | Medium | Backup, but less clean because Binance/BNB are tightly coupled |

## Local Market Data Checks

Coverage root used by btengine local runtime:

- `C:\4mti\projetos\data\hftdata`

Snapshot coverage:

| Exchange | Symbol | Dataset | Days | First day | Last day |
| --- | --- | ---: | ---: | --- | --- |
| `binance_spot` | `XRPUSDC` | trades | 342 | 2025-07-01 | 2026-06-07 |
| `binance_spot` | `XRPUSDC` | orderbook | 336 | 2025-07-01 | 2026-06-07 |
| `binance_spot` | `XRPUSDC` | ticker | 340 | 2025-07-01 | 2026-06-07 |
| `binance_spot` | `XRPUSDC` | taker_flow | 342 | 2025-07-01 | 2026-06-07 |
| `binance_spot` | `DOGEUSDC` | trades | 342 | 2025-07-01 | 2026-06-07 |
| `binance_spot` | `DOGEUSDC` | orderbook | 334 | 2025-07-01 | 2026-06-07 |
| `binance_spot` | `DOGEUSDC` | ticker | 340 | 2025-07-01 | 2026-06-07 |
| `binance_spot` | `DOGEUSDC` | taker_flow | 342 | 2025-07-01 | 2026-06-07 |
| `binance_spot` | `BNBUSDC` | trades | 342 | 2025-07-01 | 2026-06-07 |
| `binance_spot` | `BNBUSDC` | orderbook | 338 | 2025-07-01 | 2026-06-07 |
| `binance_spot` | `BNBUSDC` | ticker | 340 | 2025-07-01 | 2026-06-07 |
| `binance_spot` | `BNBUSDC` | taker_flow | 342 | 2025-07-01 | 2026-06-07 |
| `binance_futures` | `XRPUSDC` | trades | 336 | 2025-07-01 | 2026-06-01 |
| `binance_futures` | `XRPUSDC` | orderbook | 155 | 2025-07-01 | 2025-12-02 |
| `binance_futures` | `DOGEUSDC` | trades | 336 | 2025-07-01 | 2026-06-01 |
| `binance_futures` | `DOGEUSDC` | orderbook | 155 | 2025-07-01 | 2025-12-02 |
| `binance_futures` | `BNBUSDC` | trades | 342 | 2025-07-01 | 2026-06-07 |
| `binance_futures` | `BNBUSDC` | orderbook | 329 | 2025-07-01 | 2026-06-07 |

Event-date checks for `2025-08-12`:

| Exchange | Symbol | Available datasets |
| --- | --- | --- |
| `binance_spot` | `XRPUSDC` | trades, 8 orderbook hourly files, ticker, taker_flow |
| `binance_spot` | `DOGEUSDC` | trades, 8 orderbook hourly files, ticker, taker_flow |
| `binance_spot` | `BNBUSDC` | trades, 24 orderbook hourly files, ticker, taker_flow |
| `binance_futures` | `XRPUSDC` | trades, 24 orderbook hourly files |
| `binance_futures` | `DOGEUSDC` | trades, 24 orderbook hourly files |
| `binance_futures` | `BNBUSDC` | trades, 24 orderbook hourly files |

The first POC should use `binance_spot` because the source event is a spot-fee event and spot has stronger auxiliary data.

## Smoke Result

Command class:

```powershell
python C:\4mti\projetos\btengine\scripts\run_backtest_entry_exit.py --exchange binance_spot --day 2025-08-12 --symbol XRPUSDC --hours 0-0 --direction long --qty 10 --enter-offset-s 0 --hold-s 900 --include-ticker --include-taker-flow --strict-book
```

Result files:

- `runs\candidate_selection_xrpusdc_20250812_spot_smoke\fills.csv`
- `runs\candidate_selection_xrpusdc_20250812_spot_smoke\equity.csv`

Observed fills:

| Time UTC | Side | Qty | Price | Fee USDT |
| --- | --- | ---: | ---: | ---: |
| 2025-08-12T00:01:45.135Z | buy | 10.0 | 3.14 | 0.015700 |
| 2025-08-12T00:15:00.034Z | sell | 10.0 | 3.1416 | 0.015708 |

Net PnL for this single long/15m smoke was `-0.015408 USDT` after fees. This is a process smoke only.

## Harvested Event and btengine Matrix

The Binance announcement has now been collected through the public Binance CMS article API and stored as a real normalized `NewsEvent`, not only as a manual seed:

- Events JSONL: `data/raw/binance_xrpusdc_zero_fee_events.jsonl`
- Dataset manifest: `data/processed/binance_xrpusdc_zero_fee_manifest.json`
- Dataset report: `data/processed/binance_xrpusdc_zero_fee_report.md`
- Event ID: `da11fa64b7ac173a199289310275dcfac866ad4df60adfe1f8030ab7a514db2a`
- Published at: `2025-08-05T08:00:17.834000+00:00`
- Event time: `2025-08-12T00:00:00+00:00`
- Assets extracted: `ADA`, `BNB`, `TRX`, `XRP`

The first consolidated `btengine` diagnostic matrix for `XRPUSDC` used:

- Exchange: `binance_spot`
- Direction: `long`
- Quantity: `10 XRP`
- Entry: event start, `2025-08-12T00:00:00Z`
- Entry/exit order type: market
- Holds: `60`, `300`, `900`, `3600`, `14400` seconds
- Summary JSON: `runs/binance_xrpusdc_zero_fee_matrix/summary.json`
- Report: `runs/binance_xrpusdc_zero_fee_matrix/report.md`

| Hold s | Entry | Exit | Gross USDT | Fees USDT | Net USDT | Net bps |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 60 | 3.13100000 | 3.13570000 | 0.047000 | 0.031334 | 0.015667 | 5.0037 |
| 300 | 3.13100000 | 3.13720000 | 0.062000 | 0.031341 | 0.030659 | 9.7921 |
| 900 | 3.13100000 | 3.14160000 | 0.106000 | 0.031363 | 0.074637 | 23.8381 |
| 3600 | 3.13100000 | 3.14820000 | 0.172000 | 0.031396 | 0.140604 | 44.9071 |
| 14400 | 3.13100000 | 3.14860000 | 0.176000 | 0.031398 | 0.144602 | 46.1840 |

This matrix confirms the pipeline works on a harvested official event with local historical market data. It still does not prove an edge because it is one event, one direction, and no baseline.

## Same-Day Baseline

A first deterministic same-day baseline was added to avoid treating normal intraday movement as news impact:

- Baseline event file: `data/raw/baseline_xrpusdc_same_day_available_hours_events.jsonl`
- Baseline run directory: `runs/baseline_xrpusdc_same_day_available_hours_900s`
- Baseline summary: `runs/baseline_xrpusdc_same_day_available_hours_900s/summary.json`
- Baseline comparison: `runs/baseline_xrpusdc_same_day_available_hours_900s/comparison_900s.json`
- Control times: `2025-08-12T01:00:00Z` through `2025-08-12T07:00:00Z`, hourly
- Horizon compared: `900s`

| Time UTC | Net USDT | Net bps |
| --- | ---: | ---: |
| 2025-08-12T01:00:00Z | -0.023487 | -7.4602 |
| 2025-08-12T02:00:00Z | 0.015345 | 4.8509 |
| 2025-08-12T03:00:00Z | -0.130568 | -41.2966 |
| 2025-08-12T04:00:00Z | 0.030482 | 9.6808 |
| 2025-08-12T05:00:00Z | -0.109592 | -34.6470 |
| 2025-08-12T06:00:00Z | -0.210331 | -66.9416 |
| 2025-08-12T07:00:00Z | 0.095496 | 30.3729 |

The event run at `2025-08-12T00:00:00Z` had `0.074637 USDT` net PnL over `900s`, versus a baseline mean of `-0.047522 USDT`. It ranked `2` out of `8` when combined with the seven controls and did not beat all baselines because the `07:00 UTC` control did better.

Interpretation: the event is better than this small same-day baseline average, but it is not exceptional enough to claim an edge. This is useful diagnostic evidence, not strategy validation.

## Pre-Announcement Baseline

A larger deterministic baseline was added using equivalent early-UTC hours before the Binance announcement was published. This avoids contaminating controls with the post-announcement/pre-event period:

- Baseline event file: `data/raw/baseline_xrpusdc_pre_announcement_7d_00_07_events.jsonl`
- Baseline run directory: `runs/baseline_xrpusdc_pre_announcement_7d_00_07_900s`
- Baseline summary: `runs/baseline_xrpusdc_pre_announcement_7d_00_07_900s/summary.json`
- Baseline comparison: `runs/baseline_xrpusdc_pre_announcement_7d_00_07_900s/comparison_900s.json`
- Control window: `2025-07-29T00:00:00Z` through `2025-08-04T07:00:00Z`
- UTC hours used: `00:00` through `07:00`
- Controls executed: `56`
- Controls with valid net PnL: `48`
- Controls ignored without net PnL: `8`
- Horizon compared: `900s`

| Metric | Value |
| --- | ---: |
| Event net USDT | 0.074637 |
| Event net bps | 23.8381 |
| Baseline mean USDT | -0.048019 |
| Baseline median USDT | -0.045077 |
| Baseline max USDT | 0.218771 |
| Baseline min USDT | -0.406686 |
| Event delta vs mean USDT | 0.122656 |
| Event rank, 1 is best | 6 |
| Event percentile including equal | 0.8958 |
| Beats all baselines | false |

Top controls that beat the event:

| Time UTC | Net USDT | Net bps |
| --- | ---: | ---: |
| 2025-07-29T03:00:00Z | 0.218771 | 70.3353 |
| 2025-08-01T02:00:00Z | 0.170042 | 56.9502 |
| 2025-07-29T00:00:00Z | 0.146667 | 46.9425 |
| 2025-07-29T02:00:00Z | 0.125755 | 40.3486 |
| 2025-08-03T02:00:00Z | 0.119927 | 42.8326 |

Interpretation: the event remains above the average of a larger pre-announcement baseline, but still does not beat all pre-announcement controls. This strengthens the view that the event response is mildly positive but not exceptional enough for promotion.

## Cross-Pair Replication

The same official zero-fee event was replayed for all directly affected spot pairs at the `900s` horizon:

- Cross-pair summary: `runs/cross_pair_zero_fee_900s/summary.json`
- Cross-pair report: `runs/cross_pair_zero_fee_900s/report.md`

| Symbol | Status | Event Net USDT | Event bps | Baseline Runs | Baseline Mean USDT | Baseline Max USDT | Rank | Beats All |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| ADAUSDC | event_no_fills | | | 0 | | | | |
| BNBUSDC | compared | -6.343978 | -7.8760 | 7 | -5.401030 | 21.857618 | 4 | false |
| TRXUSDC | event_no_fills | | | 0 | | | | |
| XRPUSDC | compared | 0.074637 | 23.8381 | 7 | -0.047522 | 0.095496 | 2 | false |

Interpretation:

- `XRPUSDC` remains the only mildly interesting long/900s diagnostic case, but it did not beat all same-day controls.
- `BNBUSDC` did not show useful event response; it ranked mid-pack against same-day controls and was negative after fees.
- `ADAUSDC` and `TRXUSDC` produced no fills at the event timestamp in this local replay configuration, so they cannot support the thesis from this run.

Cross-pair result: `0` of `2` comparable symbols beat all baselines, and `2` of `4` affected symbols had no event fills. This weakens the directional long thesis for this single event.

## Direction Comparison

The `XRPUSDC` event was also replayed as an explicit `short` using the same `900s` horizon and the same seven same-day control times:

- Short event summary: `runs/binance_xrpusdc_zero_fee_short_900s/summary.json`
- Short baseline summary: `runs/baseline_xrpusdc_same_day_available_hours_short_900s/summary.json`
- Short comparison: `runs/baseline_xrpusdc_same_day_available_hours_short_900s/comparison_900s.json`
- Direction comparison: `runs/xrpusdc_direction_comparison_900s/summary.json`
- Direction report: `runs/xrpusdc_direction_comparison_900s/report.md`

| Symbol | Direction | Event Net USDT | Event bps | Baseline Runs | Baseline Mean USDT | Delta vs Mean | Rank | Percentile | Beats All |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| XRPUSDC | long | 0.074637 | 23.8381 | 7 | -0.047522 | 0.122159 | 2 | 0.8571 | false |
| XRPUSDC | short | -0.154356 | -49.3243 | 7 | -0.017522 | -0.136833 | 7 | 0.1429 | false |

Interpretation: the explicit short test is worse than long and worse than its baseline mean. For this event/horizon, short is not a rescue path. Long remains the better diagnostic direction, but it still does not beat all same-day controls.

## Source Backfill Plan

Implement this before treating the event set as formal research data:

1. Add a Binance announcement backfill collector for historical Telegram support links and official support pages.
2. Preserve raw HTML/text payload, `source_url`, `published_at`, `event_time`, and hash.
3. Extract pairs and assets from announcement text.
4. Create real `NewsEvent` rows for `XRP`, `BNB`, `ADA`, and `TRX` from the Binance zero-fee announcement.
5. Run a btengine matrix for `XRPUSDC`: long/short, offsets `0/60/300s`, holds `5/15/60/240m`. `[initial long/short 900s diagnostic done: short worse, long not promoted]`
6. Compare against larger baseline timestamp sets inside the same day/week and against the other affected pairs. `[pre-announcement 56-control baseline and initial same-day cross-pair diagnostic done: not promoted]`

## Formal Gate

Do not promote any signal from this step unless all of these are true:

- The event came from harvested raw historical source payload, not manual seed.
- The backtest manifest references exact event IDs and exact market-data paths.
- The result beats random-time baselines after fees.
- The same rule does not depend on a single event.
- Spot and futures results are reported separately.
