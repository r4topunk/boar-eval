#!/bin/bash
# Judge one trace file on the ruler (never prints item text), as DEVICE-FINAL m1_judge.sh did:
#   claude: judge.v1, Opus, both orders vs the Claude refs (b27eac37), shard_judge.sh N 4 (resumes; fail closed)
#   codex:  judge-codex.mjs (gpt-5.6-sol on r4to's ChatGPT subscription) vs the Codex refs (047cb199), resumable
# Only the single-turn items are judged (the stock 2.x runner has no follow-ups): ids from the traces file.
# usage: quality/judge.sh claude|codex <traces.jsonl> <out.judgments.jsonl> <system-name>
# Cost: claude = 2 Opus calls per item (subscription, `claude -p`); log the run in QUEUE/EXPOSURES (bx log row/expose).
set -euo pipefail
FAM=$1; TR=$(cd "$(dirname "$2")" && pwd)/$(basename "$2"); OUT=$(mkdir -p "$(dirname "$3")" && cd "$(dirname "$3")" && pwd)/$(basename "$3"); SYS=$4
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); BE=$(dirname "$HERE")
BENCH=${BOAR_RULER_BENCH:-/Users/r4to/Script/boar/rnd/research/coordinator/arms/native-rc/work/v04/bench}
SHARD=${SHARD_JUDGE:-/Users/r4to/Script/boar/rnd/research/coordinator/arms/deepthink/tools/shard_judge.sh}
IDF="${OUT%.jsonl}.ids.txt"; python3 -I -c 'import json,sys; [print(json.loads(l)["itemId"]) for l in open(sys.argv[1]) if l.strip()]' "$TR" > "$IDF"
case $FAM in
  claude) [ "$(shasum -a 256 "$BENCH/refs/claude.jsonl" | cut -c1-16)" = b27eac37a88918ca ] || { echo "claude refs sha mismatch" >&2; exit 1; }
          BOAR_EVAL_DIR=$BE bash "$SHARD" "$TR" "$OUT" "$BENCH" "$IDF" "$SYS" 4 opus;;
  codex)  R=${BOAR_CODEX_REFS:-/Users/r4to/Script/boar/boar-eval/bench/v0.4/refs/v2/codex.jsonl}; [ "$(shasum -a 256 "$R" | cut -c1-16)" = 047cb199e2673bce ] || { echo "codex refs sha mismatch" >&2; exit 1; }
          (cd "$BE" && node harness/judge-codex.mjs --bench "$BENCH" --refs "$R" --ids "$(paste -sd, "$IDF")" --strict --traces "$TR" --out "$OUT" \
            --seed 7 --gap-ms 2000 --concurrency 2 --limit $(( 2 * $(wc -l < "$IDF") + 10 )));;
  *) echo "family must be claude or codex" >&2; exit 2;;
esac
