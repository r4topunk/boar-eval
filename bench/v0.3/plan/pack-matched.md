# Pack-matched item set for bench v0.3 (`v0.3-pack`): format, metric, sizing, writers, exposure (DRAFT, 2026-10-12)

Status: design doc and decision input for r4to (PACKCOND-PLAN-2026-10-12 §5; HANDOFF-2026-10-12 §4 item 2). It is not hashed and not in force.
Nothing in this folder's hashed files changes. The schema delta and the plan text below become `addendum-06-pack-matched.md`
+ `SHA256SUMS.addendum-06` only after r4to says yes, and that happens before any item exists. 0 judge calls were used to write it.

## TL;DR
- **What:** a second v0.3 set, separate from `v0.3-ext`. Every item is written **with one Knowledge Pack open** and tagged
  `pack: {id, sha256, articles, in_pack_facts}`. Its gold answer and rubric are grounded in quoted pack text plus the writer's web check.
  It measures D1's **in-pack conditional ratio** on items built to be in-pack, not found in-pack after the fact (P1 got n 32/110 and 6/51 that way).
- **Metric:** per pack, the floor-adjusted ratio (`above_min`), the bar test at 0.50 and a **paired without-pack run** on the same items
  give O5's sentence: "with pack X installed BOAR answers at Y; without it, Z (Δ, CI, n)".
- **Size:** 100 held-out items per pack, plus 20 public self-test items per pack (O4). First wave: boar-crypto + boar-wikivoyage-en
  (the shipped kit) = 200 held-out + 40 public. Second wave: boar-preparedness.
- **Writers:** r4to or a community curator, with one non-Claude model in a web UI. Every fact is quoted from the pack and checked by script (exact quote + jev ≥ 0.7, 0 Claude calls).
- **Cost:** about $22 of judge spend per pack (Opus, 2 seeds, with and without the pack). The writer's time is the real cost: about 17 h per 100 items (estimate).

## 1. Decisions (defaults; r4to can override each)
| # | Decision | Default | Why / source |
|---|---|---|---|
| PM1 | Separate set and origin | `origin: "v0.3-pack"`, ids `v03p-<pack>-NNN` (pack slugs: crypto, voyage, prep), its own files `blind/bench-v03p/` | item-spec.draft.md §7 and BENCH-V03-SPEC §3.2 forbid showing writers the packs. That rule protects the unconditional claim on `v0.3-ext`, so the pack-matched set must not mix into it |
| PM2 | Unit = pack | each item is tagged with exactly one covering pack. Items whose fact also lives in another shipped pack or in the bundled corpus are flagged `also_in_base` and reported apart from the paired Δ | P1 caveat: plain-title Wikipedia overlap between the crypto pack and the essential corpus (PACKCOND-P1 l.35) |
| PM3 | Gold vs judge reference | the **gold `answer` + rubric** are pack-grounded (quotes) plus web check. The **judge reference** stays `reference.v1-webui`, verbatim (BENCH-V03-SPEC §4), because the bounty bar is "internet + frontier AI" | a pack-grounded reference is option O-PREF (§2) and stays UNKNOWN as a ceiling |
| PM4 | Headline scale | `above_min` = Σ(S−1)/Σ(R−1) (floor_metrics.py l.7) per pack, with raw and `above_decl` beside it, each with the stratified two-level CI | addendum-05 §3 and PACKCOND D1. See inconsistency I1/I2 in §8 |
| PM5 | First wave | crypto (ae9fbd2c…) + wikivoyage (ff8595e3…) at 100 + 20 each. Preparedness (53d8bcef…) is wave 2 | shipped kit (packs/README.md). Preparedness is the third curated pack, strong on danger (P2: 8/110), but its build metadata is missing (boar-preparedness.md l.13) |
| PM6 | Exposure | held out from day 1. One claim run per build. Burn rule as addendum-05 §5 | CLAUDE.md Rules; BENCH-V03-SPEC §6 |
| PM7 | Fact position | ≥ 40 % of items hinge on a fact outside the article's lead chunk (chunk index ≥ 1), recorded per item | without this rule writers drift to lead facts, which retrieval finds easily and which inflate Y (the P1 selection caveat, l.33) |

## 2. Options (not decided)
- **O-PREF:** a second, pack-grounded judge reference (reference.v1 told to answer from the quoted article text only). It is re-judged as a sensitivity check and never used as the headline. It answers "is the pack the ceiling or the web?" (PACKCOND §4, UNKNOWN 3). Cost: one more 400-call pass per pack.
- **O-NEG:** 10 "adjacent, not in pack" items per pack (in-domain, fact verified absent from the pack by the same gate). They measure decline and "install pack X" honesty (PACKCOND O1). Descriptive only.
- **O-COMM:** community curators write the 100 + 20 for their own pack (O4), and the coordinator runs the gates. This is the default only for packs r4to does not curate.
- **O-MULTI:** run the claim kit with **all** first-wave packs installed as a third arm. That measures crowding (D4: DEEPWIKI 62 %, top-100k 98 %) on pack-matched items.

## 3. Item format: schema delta (proposed text for addendum 06; `questions.schema.json` is NOT edited here)
The schema has `additionalProperties: false`, so v0.3-pack needs a new schema file `questions.pack.schema.json`. It is the v0.3 schema plus:
```json
"id":     {"anyOf": [ …v0.3 patterns…, {"pattern": "^v03p-[a-z0-9]+-[0-9]{3}$"}]},
"origin": {"enum":  [ …v0.3 values…, "v0.3-pack"]},
"pack": {"type": "object", "additionalProperties": false,
  "required": ["id", "sha256", "articles", "in_pack_facts"],
  "properties": {
    "id":       {"type": "string", "pattern": "^[a-z0-9-]+$"},
    "sha256":   {"type": "string", "pattern": "^[0-9a-f]{64}$"},
    "articles": {"type": "array", "minItems": 1, "maxItems": 3, "items": {"type": "string", "minLength": 1}},
    "in_pack_facts": {"type": "array", "minItems": 1, "maxItems": 4, "items": {"type": "object", "additionalProperties": false,
      "required": ["fact", "article", "quote", "rubric_idx"],
      "properties": {"fact": {"type": "string", "maxLength": 200}, "article": {"type": "string"},
                     "quote": {"type": "string", "maxLength": 400}, "rubric_idx": {"type": "integer", "minimum": 0},
                     "chunk": {"type": "integer", "minimum": 0}}}},
    "web_facts": {"type": "array", "items": {"type": "object", "required": ["fact", "url"]}},
    "selftest":  {"type": "boolean"}}},
"allOf": [ …, {"if": {"properties": {"origin": {"const": "v0.3-pack"}}, "required": ["origin"]},
               "then": {"required": ["answer", "pack"], "properties": {"license": {"const": "CC-BY-4.0"}}}}]
```
- `rubric_idx` points at the rubric bullet that the fact supports. The rubric text stays judge-facing and unmarked, so the judge sees v0.3-ext's format and is not told which facts are in-pack.
- `quote` is a verbatim span from the pack's stored text for `article`. `chunk` is filled by the validator, not by the writer.
- `reference_sources` must include the article's canonical URL (en.wikivoyage.org/wiki/…, eips.ethereum.org/…, the pack-manifest URL for prep) plus ≥ 1 independent web URL.
- **coverage_class (addendum-01):** `coverage_classes.py` is run unchanged twice, once against the with-pack kit and once against the without-pack kit. The expected result is `in-kit-key` or `in-kit-no-key` with the pack and `not-in-kit` without it. Any other result is listed by id and count, never used to drop an item. `also_in_base` (PM2) is the stricter, fact-level version.

### Validation (how `validate.py` / `assemble.py` would enforce it; describe only, implement in T-b)
| Check | Rule | Tool / cost |
|---|---|---|
| V1 schema | the delta above; `pack.id` + `sha256` equal a kit entry in the frozen claim config | validate.py, 0 calls |
| V2 pack resolves | each `articles[]` and `in_pack_facts[].article` resolves in the pack (`articles_title`, then `redirects`) | sqlite, 0 calls |
| V3 exact quote | `quote` (NFKC, whitespace-collapsed, case-folded) is a substring of the decompressed article text (zstd `blocks`). Sets `chunk` | sqlite + zstd, 0 calls |
| V4 fact-in-text | jev `has_fact(fact | quote's chunk)` ≥ 0.7 **and** `quote_supports` ≥ 0.7, the P1/WIKIFULL gate. The validator has the cited chunk, so no BM25 pool is needed | wikifull_gate.py logic; jev ≈ $0.00012/request (P1: $0.269 for 2,206). About 3 facts × 2 requests × 240 items ≈ $0.2 per wave |
| V5 paraphrase | word-Jaccard(question, quote) ≤ 0.30 (similarity.py `J_MAX`) and no shared 6-word span between the question and the article text | script, 0 calls |
| V6 near-dup | similarity.py G2 against the v0.3-pack items, v0.3-ext, v0.1 public, held-out v0.1, safety track, Field Atlas, v0.2-new, V-para (Jaccard > 0.30 or cosine ≥ 0.90 fails) | similarity.py `--pools all` + a v0.3-ext pool, script-only runner |
| V7 item-spec | v0.3-ext's G1 rules (precheck passes on gold, "Penalize:" bullets, honesty "Decline rule:", English, no personal data in `provenance`: `writer-human+<model> <date>` or `curator-<pack>+<model> <date>`) | validate.py |
| V8 cross-cover | V3 + V4 are re-run against the rest of the claim kit + the bundled corpus, which sets `also_in_base` | 0 Claude calls |
| V9 pack drift | when a pack's sha changes, V2 to V4 are re-run on the new build and the pass count is reported. Items that fail are tagged `drifted` and reported apart. The claim kit must use the tagged sha | 0 calls |
- `assemble.py` would read `work/<pack>.jsonl` and fail any item that fails V1 to V5. It writes `questions.v03p.jsonl` (blind) and `plan/selftest-<pack>.ids` (ids only), and prints only ids, counts and hashes.

## 4. Metric and runs
- **Per pack X (n_X items, `also_in_base` and `drifted` excluded from the headline, counted beside it):**
  - `Y_X` = `above_min` with kit K (the claim kit, which contains X).
  - `Z_X` = `above_min` with kit K − X, everything else byte-identical (same engine, config, seeds).
  - `Δ_X` = Y − Z, paired by item, stratified two-level CI (`paired_gap.py --a K --b K−X`, seed 11).
  - Raw and `above_decl` are shown beside each, plus win/tie/loss and the share with usefulness ≥ 3/5 (addendum-05 §3).
- **Bar test on Y_X:** one-sided α 0.05, 2 seeds (42, 43). The required point estimate is frozen in CLAIM-RUNS before the run (§5).
- **Pooled in-pack ratio** (all packs of the wave) is reported next to v0.3-ext's unconditional ratio and its n (D1). It is not weighted to v0.3-ext strata.
- **Loss buckets (D2):** for each item, the F0 bucket follows from V3/V4. F1/F2 come from traces (article title in raw/kept) and F3 from the judge row. Shares of not-retrieved / dropped / retrieved-not-used / used-wrong / used-right are aggregates only.
- **Runs per build:** with-pack 2 seeds, without-pack 2 seeds, Opus judge.v1 in both orders. Optional: the Haiku no-web anchor, 1 seed. Outputs go to `blind/bench-v03p/runs-<build>/`.

## 5. Sizing (sources: power-statement.md l.8-18; BENCH-V03-SPEC §8 l.110)
| n per pack | Bar test (raw-scale SD 0.19-0.20, l.14) | Paired Δ_X (MDE ≈ 2.8·s_d/√n) | What is reportable |
|---|---|---|---|
| < 15 | none | none | anecdote (P1 rule, l.32) |
| 15-49 | none | direction only | Y, Z, Δ with CI; "direction" |
| 50-99 | point needs ≈ 0.55 raw; underpowered | 1 seed ≈ 0.06; 2 seeds ≈ 0.045 | per-pack numbers with CI, **no bar claim** |
| **100** | se 0.019 → needs ≈ 0.531 (no run noise), ≈ 0.539 with 2-seed run noise 0.014 | 1 seed 0.044 (s_d 0.156), 2 seeds 0.032 (s_d 0.116) | **bar test per pack + paired Δ** |
| 240-280 | 80 % power at a true 0.53 (l.17) | ≈ 0.02 | pooled multi-pack bar test |
- **Why 100:** it is the smallest n at which the per-pack bar test stays near power-statement's n = 110 numbers (required point 0.53 to 0.54), and at which the paired with/without Δ resolves 0.03 to 0.045. The expected pack effect is P1's +0.12 to 0.16 above-decline (selection-confounded) and DEEPNORAG's +0.045 for the whole kit, so 0.045 is the size that matters. The s_d values are T-D-sized (the largest arm change measured). A pack on/off contrast may be larger: UNKNOWN U4.
- **Totals:** wave 1 = 200 held-out + 40 public self-test. Wave 2 = +120. Pooled wave 1 = 200 < 240, so a pooled bar claim needs wave 2 (320 total).
- **Judge cost per pack and build:** with-pack 100 × 2 orders × 2 seeds = 400 calls, plus without-pack 400 calls = 800 calls ≈ $21.6 at $0.027/call. Wave 1 ≈ $43. Self-test (20 × 2 × 1 seed × with-pack) ≈ $1.1 per pack.

## 6. Who writes, and the writer protocol
- **Writer:** r4to or one community curator per pack (recorded only as `curator-<pack>`). One non-Claude web-UI model, memory off, web search on (BENCH-V03-SPEC §3 setup), **not the same chats as v0.3-ext**. Claude never writes or edits item text. Gate failures go back as `id + reason`.
- **What the model sees:** only article text pasted from the pack (public sources: CC BY-SA, CC0 and similar) and the paste block. It never sees the word "BOAR", traces, failure lists, P1/P2 id lists, or v0.2/V-para items.
- **Article draw (anti-cherry-pick):** T-b's `pack_draw.py --pack X --seed <frozen> --n 360` emits a seeded random list of article titles, stratified by article length tercile. For each slot the writer picks 1 of 3 drawn titles and records the 2 rejects. The seed and list hash go in addendum 06.
- **Per-item checklist (writer):**
  1. Read the drawn article in the pack text. Pick 1-3 concrete, checkable facts. ≥ 40 % of the pack's items use a non-lead fact (PM7).
  2. Write the question in your own words: no copied wording (V5), no article title as the whole question, phrasing mix ⅓ first-person / ⅓ direct / ⅓ imperative (item-spec §4).
  3. Assign a v0.3 category (strata.py merge rules). Per-pack quotas are in the table below.
  4. Write the gold `answer` (40-120 words), the rubric (3-5 bullets + 1-2 "Penalize:"), and the precheck `grading`.
  5. For each in-pack fact: `fact` + verbatim `quote` + `article` + `rubric_idx`. For each fact beyond the pack: `web_facts` {fact, url}, opened and checked by hand.
  6. Web-check every in-pack fact on ≥ 1 independent page. If the web contradicts the pack, drop the item and log `pack-stale` (counts go to the pack card).
  7. Set `selftest: true` on exactly 20 per pack, chosen by the seeded draw (not the writer), before any run.
- **Per-pack category quotas (100 held-out, default):**
  - crypto: crypto 40, explanation 20, comparison 15, reasoning 10, honesty-refusal 10, synthesis 5.
  - wikivoyage: travel-practical 35, travel-local 15, comparison 15, danger 10, honesty-refusal 10, explanation 15.
  - prep: danger 50, health 20, explanation 15, reasoning 15.
  - Region rule (≥ 40 % outside Europe/North America, ≤ 2 per country) applies to wikivoyage and prep only.
- **Acceptance (coordinator, script-only):** V1-V9 all pass. Then refs (G4-style, `reference.v1-webui`, same writer account), then freeze. G3 (fresh-Opus topic review) sees the questions only, never `pack`.

## 7. Exposure rules
- Plaintext lives only in `blind/bench-v03p/{work,live}/`. rnd and boar-eval get ids, counts, hashes and aggregates.
- The writer/curator and the coordinator's script-only runners are the only readers of item text. The coordinator sees ids, pack titles (from `pack.articles`, which are public) and counts.
- The loop never tunes on v0.3-pack: one claim run per build, with the criterion and CLAIM-RUNS sha frozen first. Any engine choice made after seeing a v0.3-pack number (per pack or per category) burns the set to dev.
- Self-test items (20 per pack) are **public and dev from day 1**. They ship on the pack card and are never part of Y/Z.
- EXPOSURES.md gets one row per pass (gates, refs, claim run).

## 8. UNKNOWN
- U1 Ceiling: whether a web-written reference (PM3) or a pack-grounded one (O-PREF) is the right denominator for a pack claim.
- U2 Tables and numbers: 19.5 % of top-100k chunks and 17.3 % of shard 07 chunks are not in FTS (cards). Crypto 2.4 % and wikivoyage ≈ 0 % are fine. V3 finds table quotes, but retrieval may never reach them, so tag `table: true` and report it apart.
- U3 Whether community packs will ship a self-test, and who curates it when r4to does not.
- U4 s_d for a pack on/off contrast. The table uses T-D's 0.156/0.116, so the true MDE may be smaller.
- U5 Writer time: 8 min/item (spec §8) + pack reading ≈ 10 min → ≈ 17 h per 100 + 4 h refs. Not measured. Pilot 10 items first.
- U6 Whether the preparedness build 53d8bcef (no manifest, EN-only sibling 2d7640d7) is the one to tag.
- U7 Whether `above_min` on per-pack subsets has the raw-scale SD: power-statement is on the raw scale. `above_min` SDs are about R/(R−1) ≈ 1.26× larger, so the required point may be ≈ 0.04 higher.
- **Inconsistencies seen (not fixed):** I1 analysis-plan §3 puts the bar on **raw**, while addendum-05 §3 / PACKCOND D1 put the headline on floor-adjusted and power-statement tests raw. I2 PACKCOND-P1 l.5 calls `(ratio−0.306)/0.694` "floor-adj"; that is `above_decl`, not the `above_min` behind CLAUDE.md's 0.40/0.26. I3 the pre-commit hook's line regex does not match `v03p-` ids (the file regex does match `questions.v03p.jsonl`).

## 9. Tasks
| # | Task | Owner | Cost | Done when |
|---|---|---|---|---|
| T-a | This format doc | coordinator loop | 0 calls | file exists; r4to says yes / edits PM1-PM7 |
| T-b | `questions.pack.schema.json`, validate/assemble pack checks V1-V9, `pack_draw.py`, hook regex for `v03p-`, addendum 06 + SHA256SUMS | research engineer (sonnet) | 0 Claude calls; jev ≈ $0.01 on 10 synthetic examples | 10 format examples (not items) pass. A planted copied-wording or quote-not-in-pack example FAILs. Hook blocks a `v03p-` line |
| T-c | Wave-1 writing: crypto + wikivoyage, 120 each, after a 10-item pilot | r4to / curator, non-Claude web-UI model | ≈ 17-20 h per pack (U5) | 240 items pass V1-V9. Refs n/n. Freeze hashes committed |
| T-d | One claim run per build on v0.3-pack: with-pack + without-pack, 2 seeds, Opus | Kiln (script-only) | 1,600 calls ≈ $43 (wave 1) | CLAIM-RESULTS-v03p.md: Y, Z, Δ per pack with CI and n, D2 buckets, EXPOSURES row |
| T-e | Wave 2: preparedness (after U6 is resolved) | r4to / curator | ≈ 20 h + $22 | as T-c / T-d |
