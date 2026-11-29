# quality/: answer quality per model file, measured off the phone

TL;DR: the app stops grading its own answers. We generate each model's answers once on a reference phone (the real boar-app
2.x engine through `BenchActivity`), judge them here against the frozen ruler (bench v0.4, judge.v1, two judge families),
and publish one `quality-scores.json` (format `boar-quality/1`): one row per GGUF file (catalog id + sha256) and answer
style. The app ships that file and shows the number next to the model; the user never runs a quality test.

```bash
# 1. request (counts only, no text printed)
python3 -I quality/mk_request.py --model llama-3.2-3b --style succinct --seed 42 --out req/llama3b-s42.json
# 2. on the phone (ask its owner first; screen on, no download running)
adb shell am start -n team.sopa.aoair/team.sopa.boar.bench.BenchActivity --es run eval \
  --es request64 "$(base64 -i req/llama3b-s42.json)" --ei waitmin 10
adb pull /sdcard/Android/data/team.sopa.aoair/files/eval-out eval-out/
# 3. traces (0 LLM)
python3 -I quality/traces.py eval-out/<runId>.jsonl --model-id llama-3.2-3b-instruct-q4km --out t/llama3b-s42.traces.jsonl
# 4. judges (claude = 2 Opus calls per item on the subscription; codex = r4to's ChatGPT subscription)
bash quality/judge.sh claude t/llama3b-s42.traces.jsonl j/llama3b-s42.claude.jsonl q-llama3b-s42
bash quality/judge.sh codex  t/llama3b-s42.traces.jsonl j/llama3b-s42.codex.jsonl  q-llama3b-s42
# 5. the table (fails closed if any headline item lacks both orders in any run)
python3 -I quality/table.py manifest.json --out quality-scores.json --catalog <boar-app>/android-native/app/src/main/assets/boar-data/catalog.json
# tests (golden: reproduces DEVICE-FINAL 0.167 / 0.244 from its own judgments)
python3 -m unittest quality.tests.test_quality -v
```

## What it measures

- **Set:** ruler v0.4 (`bench/v0.4/items.jsonl`, sha256 `f9ad2f2f…`), the 67 single-turn items. Headline = the 63 that are
  not V-exact anchors. The 8 multi-turn items are left out: the stock 2.x runner answers one question per row (no
  follow-ups); the lite runner's follow-up patch never went upstream. The 7 items with a device location in `context` are
  asked without it (the runner has no location field), as a user without location would ask them.
- **Judge:** judge.v1, pairwise vs the frozen reference of the same family, both A/B orders (Claude Opus vs Claude refs
  `b27eac37`; gpt-5.6-sol vs Codex refs `047cb199`). Reference text stays outside git (`BOAR_RULER_BENCH`,
  `BOAR_CODEX_REFS`).
- **Metric:** U = Σ w·(app − 1) / Σ w·(ref − 1) on the mean of correctness/completeness/usefulness (health items weight
  0.5); win only when both orders agree; 95 % percentile bootstrap over items (B 2000, seed 11); seeds pooled per item.
  Code ported from DEVICE-FINAL `m1_agg.py`; the golden test pins it to the published numbers.
- **Row:** `score`/`ciLow`/`ciHigh`/`winRate` = the Claude judge (the stricter family, ≈ 0.08–0.10 below Codex on every
  set so far); `byJudge` has every family judged, so the app can name the family next to the number.

Example (test fixture only, not for the app: LabRat/boar-lite engine, Pixel 8a, 2 seeds): Qwen3-1.7B Succinct on the 63
single-turn items = Claude 0.172 (0.133–0.215), Codex 0.255 (0.203–0.312), win-rate 0. DEVICE-FINAL's 0.165 is the 71-item
headline with multi-turn, so the two numbers are not the same quantity.

## Decisions

- D1. Quality is a property of (model file, answer style, app pipeline), not of the phone: generated once on a reference
  phone, judged here, shipped as a table. Device-to-device parity was measured (DEVICE-FINAL: phone − desktop +0.003,
  CI −0.022…+0.026), so one phone stands for all.
- D2. One row per GGUF sha256: another quant is another row, and a file with no row is "not measured" (no inference
  from a sibling quant).
- D3. Two seeds per row (the ruler spec); one judge family is never shown without its name.
- D4. Fail closed: a row is published only when every headline item has both orders judged in every run; errored
  answers are dropped by the judge with a WARN and the table then refuses the row.
- D5. Score = Claude-judge U; the Codex number rides along in `byJudge`.

## Options

- O1. Add the 8 multi-turn items by upstreaming the follow-up runner patch (boar-lite `eval/device-history` bbdf4787)
  to boar-app: rferrari's code, his call.
- O2. A cheap Haiku L1 pass before Opus to drop models that are clearly worse (L1-PROTOCOL), when the model list grows.
- O3. Refresh the table on each release whose answer pipeline changes (prompt, retrieval, packs); a pure UI release
  keeps the old rows (`pipeline` field says which build answered).

## Tasks

- [x] T1. Pipeline: `mk_request.py`, `traces.py`, `judge.sh`, `metrics.py`, `table.py` + tests (golden vs DEVICE-FINAL).
- [ ] T2. First real rows: Qwen3 1.7B, Qwen3 4B, Llama 3.2 3B, LFM2.5 8B × Succinct (+ Detailed for the default
  model) on the X6 with boar-app 2.1.0, 2 seeds each. Needs: the phone (owner's yes), ≈ 134 Opus calls + 134 Codex calls
  per model × style × seed (≈ 2.1k Opus calls for the 8 runs above), freeze the criterion first (`bx log freeze`).
- [ ] T3. Hand `quality-scores.json` to rferrari (app asset + where to show it) and bielcx (iOS). Their code, not ours.
- [ ] T4. Log every run: QUEUE row + EXPOSURES (the ruler is dev data after the first system answer).

## Port iOS (bielcx)

Nothing to measure on the iPhone: the iOS app reads the same `quality-scores.json`.

1. Bundle the file next to the catalog (`Sources/BoarModels` resources) and parse `boar-quality/1` (ignore unknown keys;
   refuse another `format`).
2. Look up by the installed file's sha256 first, then by `modelId` only for rows without a sha256; no row = "not measured
   yet".
3. Show `score` with its CI and the judge family (`judge`, or `byJudge` when showing both); add the `note`.
4. If the iOS answer pipeline differs from Android's for a model (Apple AI adapters, its own prompts), that is a separate
   `pipeline` row: run step 1–5 above with the iPhone's `scripts/eval-iphone.mjs` rows and add a converter like
   `traces.py` for its row shape. Until then, iOS shows the Android row with its `pipeline` named.

## UNKNOWN

- UNKNOWN: whether the X6 is free for ≈ 8 runs × ~20–60 min (and whose phone runs it: r4to's or rferrari's).
- UNKNOWN: Opus budget for T2 (≈ 2.1k calls); Haiku L1 first would cut it but changes the number's judge.
- UNKNOWN: whether boar-app 2.x answers the ruler differently with the style forced by the request vs the chat's own
  ShortAnswer switch (health questions answer in Succinct either way).
- UNKNOWN: the exact GGUF sha256 of Llama 3.2 3B as installed on the X6 (not in catalog.json; read it from
  bench-models.json or the downloaded file).
