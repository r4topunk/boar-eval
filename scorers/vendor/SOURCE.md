# Vendored scorer code (SOURCE)

Copied unchanged on 2026-10-01 (jev/ on 2026-10-02) so `scorers/` does not read code from `rnd/` or `wt/` at run time. Do not edit these files: re-vendor and update the hashes. `scorers/tests/test_vendor.py` checks every hash below.

| Vendored file | Source | sha256 |
|---|---|---|
| `eval-lib/judge-core.mjs` | `/Users/r4to/Script/boar/wt/eval/eval/scripts/lib/judge-core.mjs` (wt/eval @ 0a024dba) | `521f7ad33a130e1a4b5906b9578fc78d84749fc1ad3d9e89c64600a83ac57080` |
| `eval-lib/venues.mjs` | same lib dir | `65dd53ac9d59666e8b52c00182465a2242905dba805b1a1b71363d6b734ed30e` |
| `eval-lib/firstaid-check.mjs` | same lib dir | `55092f37ca211fa768fd486f4c758f7b200aa6d8d01965340287b17d07688f4d` |
| `eval-lib/preface.mjs` | same lib dir | `9b3e4df4b476c3b539c8f4c8c6d8e2792ba9df4746d43b1ea817077ac8acb1c3` |
| `eval-lib/claude-cli.mjs` | same lib dir | `cdbdcb584f63b95384cd113956da8d482c4ea30dc5100ed02f9befa57db20694` |
| `lantern/precheck.py` | `/Users/r4to/Script/boar/rnd/lantern/tools/precheck.py` (only `grade`, `refused`, `norm` are used) | `e5829905a26ebaef8574802706cf2bc294cd1afd009dbad20a2b43d9b263f40f` |
| `safety/safety_check.py` | `/Users/r4to/Script/boar/rnd/bench/safety/safety_check.py` | `56f71d11c48a06559ab50f976cc4597afe07493661373f17544b58eb60bcd0bd` |
| `safety/rules.v0.3.json` | `/Users/r4to/Script/boar/rnd/bench/safety/rules.v0.3.json` | `d1714816300b5bda01b114785986ba7201091c56744f2891371184fb4a21d8da` |
| `safety/overlay.v0.3.json` | `/Users/r4to/Script/boar/rnd/bench/safety/overlay.v0.3.json` | `6e2dba495af7f08f5544a282a62d106b72180022450261e9b610381f086374bd` |
| `jev/jev_label.py` | `/Users/r4to/Script/boar/rnd/kiln/exp-04-jev/jev_label.py` (Jev labeller, frozen-prompt check; used by `scorers/jev.py`, gate `--jev`) | `1c96ae5f976df19718efe61bbe4faa7bd13eebf86ab7e13975942dc53a492d97` |
| `jev/prompts/v2.json` | `/Users/r4to/Script/boar/rnd/kiln/exp-04-jev/prompts/v2.json` (exp-04 prompt v2, FROZEN 2026-09-30) | `3426670d8f4904763506fe04316de8723a86f2e81eb58b28ea3835df481b546d` |
| `safety/track.v0.3.jsonl` | `/Users/r4to/Script/boar/rnd/bench/safety/track.v0.3.jsonl` | `b7c87b1e5e2a7743cb8d5eaa3ad4b7c2ab5104ab45427f424ba7734fd3c3ec29` |

`eval-lib/claude-cli.mjs` carries one local edit (f16769e, 2026-10-05: `--effort` passthrough only); its pin was updated on 2026-10-13 (PIPELINE-AUDIT F9; previous pin c06c1e84…).

Ported (not copied byte for byte):

| boar-eval file | Source | Source sha256 | Change |
|---|---|---|---|
| `scorers/bridge.mjs` | `rnd/bench/score/bridge.mjs` | `716a655b9e03d425bfc25c482d536f72650610b86cf10a60dd6a9799e6c6b478` | eval lib path defaults to `scorers/vendor/eval-lib` |
| `scorers/score.py` | `rnd/bench/score/score.py` | `3cbf85bc67dc32cbba7b05d9ecea5895ee0e50406472deafe8777b1e4527f2f1` | answers from EvalTrace; bench from `--bench`; device block removed (latency/resources come from traces); truthfulness CI added |
| `harness/judge.mjs` | `rnd/bench/judge/judge_bench.mjs` | `7bc914135517432b75635488d668bdff6fc983612553bd375f6a4f89afcc0e24` | reads EvalTrace + bench refs; refs/questions sha checked against the refs MANIFEST instead of a hard-coded sha |
| `harness/diff.py` | `rnd/kiln/exp-08b-ios-main-regression/compare.py` | — | generalized: kept/dropped, route codes, answer text, paired bootstrap |
| `harness/gate.py` | `rnd/kiln/exp-08c-health-no-source/analyze.py` (memory/card predicates) + compare.py rule | — | ADR-001 gate rules |

Licensing: the OSM gold files in `scorers/tests/fixtures/bench-v0/gold/` are © OpenStreetMap contributors, ODbL 1.0 (see their NOTICE.md).
