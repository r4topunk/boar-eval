# v0.2 is held out: plaintext is not here

The question file and the reference answers live in `/Users/r4to/Script/boar/blind/bench-v02/live/v0.2/` (same layout as this folder). Researchers never read `blind/`. This folder keeps the hashes (`SHA256SUMS.items`, `COMBINED-FREEZE.sha256`), the plan, and the code.

L3 (confirm-only) runs are started by the coordinator with `--bench /Users/r4to/Script/boar/blind/bench-v02/live/v0.2`; their outputs go to `blind/bench-v02/runs-*`, never to `runs/`.

Moved 2026-10-03 after a researcher's trace scan printed one v0.2 item from `runs/e3/` (v02-honesty-refusal-A05, treated as seen).
