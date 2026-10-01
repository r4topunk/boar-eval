# boar-eval

TL;DR: one harness that evaluates BOAR's whole answer engine end to end (a question in, a complete answer out) and gives a comparable report whether the engine runs on the Mac mini, an iPhone or an Android. Decision record: [docs/ADR-001-engine-eval-harness.md](docs/ADR-001-engine-eval-harness.md).

```
DATASET ──► ENGINE@commit behind ONE protocol ──► TRACE ──► SCORERS ──► REPORT
bench/        adapters/{desktop-node,ios-app,android-app}   packages/protocol   scorers/   harness/ → reports/
```

| Path | What |
|---|---|
| `packages/protocol` | `EvalRequest` / `EvalEvent` / `EvalTrace` (Zod, protocol 1.0.0). The only contract adapters implement |
| `adapters/desktop-node` | the engine's real `createAnswerer` in Node with native pieces shimmed; runs on the Mac mini through its heavy lock |
| `bench/` | versioned datasets (public split, safety track, gold); reference answer text stays out of git |
| `scorers/` | judge vs Opus+web, OSM venues, first aid, safety veto, truthfulness, bootstrap CIs |
| `harness/` | `run`, `report` (7 axes), `diff` (paired), `gate` (fast regression verdict) |
| `reports/` | committed markdown reports, one per run or comparison |

Seven axes, never one average: quality, truthfulness, safety, retrieval, latency, resources, stability.
Two modes: **gate** (desktop, deterministic, ~20 items + safety, ~3 min, no judge) and **full** (all public items, ≥ 2 runs, judge, per device).

Rules: the engine never imports from this repo. Held-out items never leave as text. Criteria are frozen before a run.
