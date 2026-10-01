# AGENTS.md (boar-eval)

- Contract first: anything an adapter writes must parse with `packages/protocol` `EvalTrace`. Scorers read traces only.
- Engine under test lives in `rferrari/boar-app` (baseline: `main`). Never edit it from here; build engine trees with `git archive <sha>` into the Mac mini (`r4toMacMini:~/boar/kiln/…`).
- The checkout `/Users/r4to/Script/boar/boar-app` belongs to another session: read-only (`git show/archive/grep`), never switch its branch. Use worktrees under `/Users/r4to/Script/boar/wt/` if you need one.
- Mac mini: CPU-heavy jobs only through `~/boar/bin/heavy <owner> <cmd>`; keep ≥ 15 GiB free disk; remote shell is fish, wrap commands in `bash -lc '…'`.
- Never commit reference answer text (`bench/**/refs/*.jsonl`) or held-out item text.
- Language: code, docs and commits in English.
