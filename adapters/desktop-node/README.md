# desktop-node adapter

TL;DR: BOAR's real `createAnswerer` (`src/routing/answer.ts`) at any engine commit, in Node on the Mac mini, behind the heavy lock. `EvalRequest` jsonl in, one `EvalTrace` per request out, each line `EvalTrace.parse`d. Derived from `rnd/kiln/exp-06-desktop-answerer` (same wiring, sampler and shims) and reproduces its baseline exactly. Zero edits to engine source.

```bash
# 1. requests (pnpm -C runs in packages/protocol: pass absolute paths or paths relative to it)
pnpm -s -C packages/protocol exec tsx src/makeRequests.ts --questions /abs/questions.jsonl \
  --config ../../adapters/desktop-node/configs/p2-iphone13-0cfd4a77-t0.json --run-id gate-0cfd4a77-t0-a > runs/desktop-node/gate-0cfd4a77-t0-a/requests.jsonl
# 2. engine tree on the mini: ~/boar/kiln/be-<sha8>[-<arm>] (git archive from the read-only clone)
adapters/desktop-node/setup.sh 0cfd4a77
adapters/desktop-node/setup.sh 0cfd4a77 --patch adapters/desktop-node/arms/main+46.patch --arm main+46
# 3. run (heavy lock, HEAVY_CLASS=short by default), fetch, validate
adapters/desktop-node/run.sh --commit 0cfd4a77 --requests runs/desktop-node/<runId>/requests.jsonl --out runs/desktop-node/<runId>/traces.jsonl [--ids a,b] [--arm main+46]
# 4. checks
pnpm -s -C adapters/desktop-node exec tsx scripts/diff-traces.ts /abs/a/traces.jsonl /abs/b/traces.jsonl   # determinism
pnpm -s -C adapters/desktop-node exec tsx scripts/parity-exp06.ts /abs/exp06-rows.jsonl /abs/traces.jsonl  # exp-06 parity
```

## Files

| Path | What |
|---|---|
| `setup.sh` | engine tree on the mini: `src/ assets/ [locales/] modules/` at the commit, `COMMIT`, `ARM`, and for a patched arm `PATCH_SHA256` + `ENGINE.patch`. Runner in `<tree>/be/`, protocol + zod vendored in `be/vendor/`. Refuses to run under 15 GiB free |
| `run.sh` | uploads requests to `<tree>/be/runs/<runId>/`, runs `be/adapter.ts` through `~/boar/bin/heavy Kiln`, fetches `traces.jsonl` + `.log`, runs `scripts/validate.ts` (fails on an invalid line, a missing or an extra item) |
| `runner/adapter.ts` | the runner (mini side). Checks the tree's COMMIT/ARM against the requests, the model/embedding sha256 and every kit pack's sha256 (`<id>.sqlite` in `BOAR_EVAL_PACK_DIRS`, default `~/boar/shared-data/{packs,crypto}`) |
| `runner/trace.ts` | pure event/retrieval helpers (unit-tested) |
| `runner/app-shims/` | exp-06 shims: expo-sqlite → `node:sqlite`, expo-file-system → fs, llama.rn embeddings → node-llama-cpp, ram-monitor → simulated RAM (`BOAR_EVAL_RAM_BYTES`), react-native → simulated platform |
| `configs/` | the P2 iPhone 13 profile on 14de107 / 0cfd4a77 / temperature 0 / main+46 |
| `arms/main+46.patch` | `git diff dc3866f5^ 0ccc4911` (#46 hypothermia), sha256 `88df66f3…` |

## How trace fields are filled

- `retrieval.raw`: every chunk the engine's `retrieve` dependency returned (wrapped in the runner, before onTopic / compressContext / the source gates), passage level, rank order. `kept`: the AnswerResult's final `sources`. `dropped`: raw entries whose title + section is not in kept.
- `answer.shown`: titles of the last `sources` event (what the chat lists, kept on a decline; exp-06's `shownSources`). `cited`: the done event's `[n]` resolved against kept. `declined` / `weakSources`: from `weak_sources` warning events.
- `events`: the engine's emit() events with `tMs` since `answer()` started. `answerId` and `at` are dropped (wall-clock based). Types outside the protocol enum (`stage`, `location`, `places`, `deep_available`) become `type: "other", kind: <engine type>`. Source lists keep title/section/source/similarity/relevance, never passage text. The adapter adds `retrieve` events (query, k, n, ms, sources; `origin: "adapter"`) and one `other/generation` event per model call (prompt/output tokens, prefill/decode ms, temperature).
- **Token cap:** above 64 token events (`--token-events-max N`, 0 = off), the first 32 and last 32 are kept and one `{type: "other", kind: "tokens-elided", count, chars}` replaces the run. The full text is always in `answer.text`.
- `timing`: `ttftMs`/`retrievalMs` from the engine's receipt (an instant snippet counts as first text), `totalMs` measured around `answer()`, `prefillMs`/`promptTokens`/`decodeTokPerSec` from the last generation, `outputTokens` summed over generations. Desktop numbers, never phone numbers.
- `runtime.sampler`: the last generation's effective temperature (request override, else the engine's, default 0.7) and the seed. `versions`: node-llama-cpp, node, engine (full sha), adapter (sha256 of runner code), protocol, model/embedding sha256, corpus, `engine.patch.sha256` on an arm. `resources: null`.
- `engine.dirty` = true when the tree carries an arm patch.

## Limits (same as exp-06 §4)

node-llama-cpp sampler/chat template instead of llama.rn; no KV-prefix reuse; multipass (`alwaysComplete`) not wired; RAM simulated only for the engine's decisions; places only via `--places`; `item.lang` is not used (the engine detects the language from the question); the bundled "essential" corpus is always installed (`--corpus`).
