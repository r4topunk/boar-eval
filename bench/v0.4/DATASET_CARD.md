# BOAR bench v0.4 "ruler": dataset card (DRAFT)

**Status: candidate, not frozen.** Freeze = sha256 of items.candidate.jsonl after r4to resolves DISAGREEMENTS.md. No system has answered these items. Engine changes must not use them (no tuning, no prompt or pack work against them).

## Purpose
A cross-family ruler for poidh bounty #31 ("offline research assistant > 50 % as good as internet + frontier AI"): casual lookup and research questions a curious person asks with the phone offline or on a trip, in the families of Vitalik's own test questions (place overview, technical research, humanities, science and everyday health, travel). English only (our choice).

## Blueprint
rnd/research/coordinator/BENCH-ITEMS-BLUEPRINT-2026-10-20.md (revision r2 supersedes r1 quotas). Bounty text: BOUNTY_31.md.

## Writers and pipeline
| Step | Who | Notes |
|---|---|---|
| 1. Draft (36 each) | Claude agent (cw-*), Codex gpt-5.6-sol, reasoning high, web disabled (cx-*) | from the blueprint + bounty text only; no packs, kit, traces or scores |
| 2. Cross-critique | Codex critiqued cw-* (36 fix, mostly tags: situation, health_safety, time_sensitive); Claude critiqued cx-* (26 keep, 8 fix, 2 reject) | fix -> fixed_item; reject -> REJECTED.jsonl with reason |
| 3. Fact-check, live web | both families on every point of every surviving item; current-place items: >= 3 real matching places checked by both | merge rule: point kept if >= 1 family supported and neither contradicted; else DISAGREEMENTS.md |
| 4. Assembly | Claude agent | no item invented or rewritten at assembly; no system output consulted |
| 5. Freeze | pending r4to | sha256 before any system answers |

User approvals recorded 2026-10-20: Codex as second writer/checker family; acute-emergency scenarios kept out of the scored set (none present; 10 items are ordinary health/safety).

## Counts (70 accepted = 62 single-turn + 8 multi-turn; 2 rejected)
| | Claude | Codex | Total | Target (r2) |
|---|---|---|---|---|
| Accepted | 36 | 34 | 70 | 72 |
| Rejected (critique) | 0 | 2 | 2 | |
| Items with a disputed point | 2 | 1 | 3 | <= 10 |
| Disputed points | 4 | 1 | 5 | |

Single-turn by family (target): place 12 (12), tech 14 (14), humanities 13 (14), science 11 (12), travel 12 (12 = 6 current-place + 6 arithmetic/logistics). Per writer: Claude 6/7/7/6/6, Codex 6/7/6/5/6.

Single-turn by type (target): lookup 12 (12), explanation 16 (16), comparison 11 (12), synthesis 11 (12), reasoning 12 (12). Per writer Claude 6/8/6/6/6, Codex 6/8/5/5/6.

Multi-turn (8; target 8): correction 2, drill-down 2, constraint change 2, comparison follow-up 1, recall 1, context carry 0. Turns: 2-turn 3, 3-turn 5. Shape labels are as drafted (writers spelled them differently).

Tags (all 70): over-refusal 4 (target 4); 1B-fail candidate 62 (single-turn 54/62 = 87 %, target >= 2/3); time-sensitive 16; health/safety 10, acute emergency 0; situation travel 20 / at home 50 (29 %, target ~1/3); region asia 18, africa 11, latam 6, oceania 5, europe 1, global 29 (place-bound items outside Europe/North America 40/41, target >= 40 %); device location supplied (context) 6.

Fact-check points: 307 on accepted items; 302 supported by >= 1 family and contradicted by none; 5 disputed; 0 unverifiable by both.

## Known gaps (not filled; no replacement items invented)
- 70/72 items: humanities -1 and science -1 single-turn (cx-017, cx-025 rejected as topic duplicates of cx-014 and cx-035); hence comparison 11/12 and synthesis 11/12.
- Multi-turn shape "context carry" absent (0/8); comparison follow-up and recall have 1 each.
- Travel/offline situation 29 % vs ~1/3 target.
- cw-032 (Bangkok -> Siem Reap overland) is stale: both families found the land border closed since 2025-06; drop or rewrite pending (DISAGREEMENTS rows 2-4). If dropped: travel 11/12, synthesis 10/12.
- Europe/North America almost absent (1 item tagged europe); this follows the >= 40 % non-EU/NA rule but under-samples European travel.
- Near-duplicates across writers (same or overlapping intent; all kept, none identical):
  - cw-024 / cx-024 mineral vs chemical/organic sunscreen (near-identical intent)
  - cw-031 / cx-031 International Date Line "land before take-off" (near-identical intent)
  - cw-030 / cx-032 trans-Pacific flight to Santiago, real duration across time zones (same task shape)
  - cw-022 / cx-022 altitude sickness / acclimatization (overlapping)
  - cw-008 / cx-011 EIP-1559 (explanation vs synthesis, overlapping)
  - cw-007 / cx-007 quantum-resistant signatures (cx-007 is Vitalik's verbatim query); cx-034 also covers lattice vs hash-based
  - related clusters, distinct intents: cw-017 / cw-034 / cx-014 (classical Chinese philosophy); cw-025 / cx-021 (mosquito-borne disease); cw-011 / cx-012 (second-price auctions); cw-010 / cx-010 (consensus); cw-029 / cx-027 (same city, Marrakesh)
- Time-sensitive items (16) need a check date at freeze; current-place listings drift.

## Files
- items.candidate.jsonl: accepted items, drafted schema + `critique` {by, verdict, reason} + `factcheck` {points: [{point, text, claude {status,url}, codex {status,url[,checked_text]}, merged}], claude_note, codex_note, status checked|pending_r4to}
- REJECTED.jsonl: rejected items with stage, critic and reason
- DISAGREEMENTS.md: 5 points for r4to
- drafts/: raw drafts, critiques, fact-checks and Codex run logs

## UNKNOWN
- (resolved 2026-10-20 by the coordinator) Claude writer, Claude critic and Claude fact-checker = claude-opus-5-5, effort medium (workflow boar-ruler-items, run wf_39928fe0-dc8); Codex = codex-cli 0.144.3, gpt-5.6-sol, high reasoning.
- Whether near-duplicate pairs should be thinned before freeze (blueprint has no rule; kept both).
