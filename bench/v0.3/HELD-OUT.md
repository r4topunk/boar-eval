# v0.3 is held out: plaintext is not here

The question file and the reference answers live in `/Users/r4to/Script/boar/blind/bench-v03/live/v0.3/` (same layout as this folder: `questions.v03.jsonl`, `refs/{raw/, todo.txt, web__*.new.jsonl, refs.jsonl}`). Writer drafts live in `blind/bench-v03/work/`. Researchers never read `blind/`. This folder keeps the hashes (`SHA256SUMS.items`, `COMBINED-FREEZE.sha256`), the plan, the refs MANIFEST, and the code.

L3 (confirm-only) and claim runs are started by the coordinator with `--bench /Users/r4to/Script/boar/blind/bench-v03/live/v0.3`; their outputs go to `blind/bench-v03/runs-*`, never to `runs/`.

Unlike v0.2 (plaintext committed in `d8154b6` before its ignore rule existed), the v0.3 `.gitignore` entries and the pre-commit hook (`tools/hooks/pre-commit`) were in place on 2026-10-07, before any v0.3 item existed (spec R1–R3). No v0.3 plaintext goes into any git repo, private ones included: only hashes, ids and numbers.
