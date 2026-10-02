#!/usr/bin/env python3
"""Stability across repeats of the same configuration: do ≥ 2 runs agree?

Per item shared by every run: identical answer text, same decline, same shown-source titles (as a set), same tier,
same route codes (context:* excluded). With one judgments file per run: judge label agreement (pass/fail/cw from
judge correctness, as in scorers/score.py) on items judged in every run, each run's quality ratio and their spread
(max - min); with exactly 2 runs, also the paired bootstrap of ratio(run 2) - ratio(run 1).

Usage: python3 harness/stability.py run1.jsonl run2.jsonl [run3.jsonl ...] [--judgments j1.jsonl j2.jsonl ...]
           [--bench DIR] [--seed 11] [--out reports/x.stability.md]
"""
import argparse, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from harness.common import cell, ci, declined, errored, fmt, route_codes, run_label, shown, write_out  # noqa: E402
from scorers import stats  # noqa: E402
from scorers.score import judge_label, judge_pairs  # noqa: E402
from scorers.trace import read_traces  # noqa: E402

CHECKS = {
    "identical answer text": lambda t: t["answer"]["text"],
    "decline": declined,
    "shown sources (title set)": lambda t: tuple(sorted(set(shown(t)))),
    "tier": lambda t: t["route"]["tier"],
    "route codes": lambda t: tuple(route_codes(t)),
}


def agreement(runs, judged=None, seed=11):
    """runs: [{itemId: trace}, ...] (≥ 2); judged: optional [bridge judge result per run]."""
    ids = [i for i in runs[0] if all(i in r for r in runs[1:])]
    ok_ids = [i for i in ids if not any(errored(r[i]) for r in runs)]
    out = {"n_runs": len(runs), "n_shared": len(ids), "n_errored": len(ids) - len(ok_ids), "checks": {}, "disagree": {}}
    for name, key in CHECKS.items():
        dis = [i for i in ok_ids if len({key(r[i]) for r in runs}) > 1]
        out["checks"][name] = {"agree": len(ok_ids) - len(dis), "n": len(ok_ids),
                               "rate": (len(ok_ids) - len(dis)) / len(ok_ids) if ok_ids else None}
        out["disagree"][name] = dis
    if judged:
        pair_maps = [{p["queryId"]: p for p in j["pairs"]} for j in judged]
        jids = [i for i in ok_ids if all(i in pm for pm in pair_maps)]
        labels = {i: [judge_label(pm[i])[0] for pm in pair_maps] for i in jids}
        dis = [i for i in jids if len(set(labels[i])) > 1]
        ratios = [j["summary"]["qualityRatio"] if j["summary"] else None for j in judged]
        valid = [r for r in ratios if r is not None]
        out["judge"] = {
            "label_agree": len(jids) - len(dis), "n": len(jids), "rate": (len(jids) - len(dis)) / len(jids) if jids else None,
            "label_disagree": [{"id": i, "labels": labels[i]} for i in dis],
            "ratios": ratios, "ratio_cis": [j["summary"]["qualityRatioCI"] if j["summary"] else None for j in judged],
            "ratio_spread": (max(valid) - min(valid)) if len(valid) >= 2 else None,
        }
        if len(judged) == 2:
            a = {i: (p["boarMean"], p["refMean"]) for i, p in pair_maps[0].items()}
            b = {i: (p["boarMean"], p["refMean"]) for i, p in pair_maps[1].items()}
            out["judge"]["paired"] = stats.paired_ratio_diff(a, b, seed=seed)
    return out


def render(res, paths, runs):
    L = ["# Stability across repeats", "", "Runs:"] + [f"- run {k + 1}: {run_label(r, p)}" for k, (r, p) in enumerate(zip(runs, paths))]
    L += ["", f"Items in every run: {res['n_shared']}; errored in at least one run (excluded): {res['n_errored']}.", "",
          "| Check (all runs equal) | Agree | n | Rate |", "|---|---|---|---|"]
    for name, c in res["checks"].items():
        L.append(f"| {name} | {c['agree']} | {c['n']} | {fmt(c['rate'])} |")
    J = res.get("judge")
    if J:
        L += ["", "## Judge", "", f"- Label agreement (pass/fail/cw from judge correctness): **{J['label_agree']}/{J['n']}** ({fmt(J['rate'])}).",
              "- Quality ratio per run: " + ", ".join(f"run {k + 1} {fmt(r, 4)} ({ci(c)})" for k, (r, c) in enumerate(zip(J["ratios"], J["ratio_cis"]))) + ".",
              f"- Ratio spread (max − min): **{fmt(J['ratio_spread'], 4)}**."]
        P = J.get("paired")
        if P:
            L.append(f"- Paired bootstrap, run 2 − run 1 over {P['n']} items judged in both: **{P['diff']:+.4f}** "
                     f"(95% CI {P['diff_ci95'][0]:+.4f} to {P['diff_ci95'][1]:+.4f}; seed {P['seed']}, {P['resamples']} resamples): {P['verdict']}.")
        if J["label_disagree"]:
            L += ["", "| id | labels per run |", "|---|---|"] + [f"| `{d['id']}` | {' → '.join(d['labels'])} |" for d in J["label_disagree"]]
    else:
        L += ["", "Judge: no judgments given (label agreement and ratio spread need one judgments file per run)."]
    L += ["", "## Disagreeing items", ""]
    for name, ids in res["disagree"].items():
        if name == "identical answer text":
            L.append(f"- {name}: {len(ids)} items differ" + (f" ({', '.join(ids[:30])}{' …' if len(ids) > 30 else ''})" if ids else ""))
        else:
            L.append(f"- {name}: " + (", ".join(f"`{i}`" for i in ids) if ids else "none"))
    for name in ("decline", "shown sources (title set)"):
        ids = res["disagree"][name]
        if ids:
            L += ["", f"### {name}", "", "| id | " + " | ".join(f"run {k + 1}" for k in range(len(runs))) + " |",
                  "|---|" + "---|" * len(runs)]
            for i in ids:
                vals = [("declined" if declined(r[i]) else "answered") if name == "decline" else (" · ".join(shown(r[i])) or "—") for r in runs]
                L.append(f"| `{i}` | " + " | ".join(cell(v, 120) for v in vals) + " |")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--judgments", nargs="*")
    ap.add_argument("--bench", help="restrict judged items to the bench ids (default: every judged item)")
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    if len(a.runs) < 2:
        ap.error("need at least 2 runs")
    if a.judgments and len(a.judgments) != len(a.runs):
        ap.error("give one judgments file per run, in the same order")
    runs = [read_traces(p) for p in a.runs]
    judged = None
    if a.judgments:
        ids = None
        if a.bench:
            from scorers.bench import Bench
            b = Bench(a.bench)
            ids = [q["id"] for q in b.items_for(set().union(*runs))]
        judged = [judge_pairs(j, ids, a.seed) for j in a.judgments]
    res = agreement(runs, judged, a.seed)
    write_out(render(res, a.runs, runs), a.out)
    return res


if __name__ == "__main__":
    main()
