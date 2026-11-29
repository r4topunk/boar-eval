#!/usr/bin/env python3
"""The quality table the app ships (assets/boar-data/quality-scores.json, format boar-quality/1): one row per model file
(catalog id + GGUF sha256) and answer style, from judged ruler runs. 0 LLM; never prints item or answer text.

Manifest (JSON), one entry per model file x style; each run = one seed on the phone:
  {"pipeline": "2.1.0", "device": "POCO X6 Pro", "entries": [
     {"modelId": "qwen3-4b-instruct-2507-q4km", "style": "succinct",
      "runs": [{"traces": "t/qwen4b-s42.traces.jsonl", "judgments": {"claude": "j/qwen4b-s42.claude.jsonl", "codex": "j/...codex.jsonl"}}]}]}
sha256 comes from the entry, else from boar-app's catalog.json / bench-models.json (--catalog, repeatable).

Score rules (docs: quality/README.md):
  headline = single-turn, non-anchor ruler items (63 of 75); an entry is published only when every headline item has both orders
  judged in every run (fail closed: no partial number); seeds pooled per item; score = the Claude-judge U (the stricter family),
  CI = percentile bootstrap; byJudge carries every family judged, so the app can show the family next to the number.

usage: python3 -I quality/table.py MANIFEST.json --out quality-scores.json [--catalog boar-app/.../catalog.json] [--date 2026-12-01]
"""
import argparse, datetime, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from quality import metrics as M, ruler  # noqa: E402

FORMAT = "boar-quality/1"
PRIMARY = "claude"
JUDGE_NAMES = {"claude": "Claude Opus, judge.v1 (pairwise vs reference, both orders)", "codex": "OpenAI gpt-5.6-sol, judge.v1 prompt"}
NOTE = "AI-judged on the BOAR ruler (v0.4, 63 single-turn questions); not clinically reviewed"


def headline_ids(qs, its):
    single = {i["id"] for i in ruler.single_turn(its)}
    return [i for i in qs if i in single and not qs[i]["anchor"]]


def catalog_shas(paths):
    out = {}
    for p in paths:
        c = json.loads(Path(p).read_text(encoding="utf-8"))
        for m in (c.get("models") if isinstance(c, dict) else c) or []:
            if m.get("id") and m.get("sha256"):
                out[m["id"]] = m["sha256"]
    return out


def entry_row(e, qs, headline, base):
    W = {i: qs[i]["weight"] for i in qs}
    ids = list(qs)
    by = {}
    for fam in sorted({f for r in e["runs"] for f in r["judgments"]}):
        seeds = []
        for r in e["runs"]:
            j = r["judgments"].get(fam)
            if not j:
                raise ValueError(f"{e['modelId']}: run {r['traces']} has no {fam} judgments (every run needs every family it reports)")
            G = M.load(base / j, base / r["traces"], ids)
            miss = [i for i in headline if i not in G]
            if miss:
                raise ValueError(f"{e['modelId']} {fam}: {len(miss)} headline items not judged in both orders in {j}: {miss[:5]}")
            seeds.append(G)
        G = M.pool(seeds) if len(seeds) > 1 else seeds[0]
        s = M.summarize(G, headline, ids, W)
        by[fam] = dict(judge=JUDGE_NAMES.get(fam, fam), score=round(s["U"], 3), ciLow=s["CI"][0], ciHigh=s["CI"][1],
                       winRate=round(s["win_rate"], 3), seeds=len(seeds))
    if PRIMARY not in by:
        raise ValueError(f"{e['modelId']}: no {PRIMARY} judgments; the table's score is the {PRIMARY} judge's")
    p = by[PRIMARY]
    return dict(modelId=e["modelId"], sha256=e.get("sha256"), style=e.get("style"), pipeline=e.get("pipeline"),
                score=p["score"], ciLow=p["ciLow"], ciHigh=p["ciHigh"], n=len(headline), winRate=p["winRate"],
                byJudge=by, note=NOTE)


def build(manifest, base, catalogs=(), date=None, bench=None):
    qs = ruler.questions(bench)
    headline = headline_ids(qs, ruler.items())
    shas = catalog_shas(catalogs)
    rows = []
    for e in manifest["entries"]:
        e = dict(e)
        e.setdefault("pipeline", manifest.get("pipeline"))
        e["sha256"] = e.get("sha256") or shas.get(e["modelId"])
        if not e["sha256"]:
            raise ValueError(f"{e['modelId']}: no sha256 (not in the catalogs; pass it in the manifest)")
        rows.append(entry_row(e, qs, headline, base))
    keys = [(r["sha256"], r["style"]) for r in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("two entries for the same model file and style")
    return dict(format=FORMAT, generatedAt=date or datetime.date.today().isoformat(), bench=f"boar-eval {ruler.SET_VERSION} (items sha256 {ruler.ITEMS_SHA256[:8]})",
                judge=JUDGE_NAMES[PRIMARY], device=manifest.get("device"), models=rows)


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("manifest")
    a.add_argument("--out", required=True)
    a.add_argument("--catalog", action="append", default=[])
    a.add_argument("--date")
    o = a.parse_args(argv)
    mp = Path(o.manifest).resolve()
    t = build(json.loads(mp.read_text(encoding="utf-8")), mp.parent, o.catalog, o.date)
    Path(o.out).write_text(json.dumps(t, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for r in t["models"]:
        fams = " · ".join(f"{f} {v['score']:.3f} ({v['ciLow']:.3f}-{v['ciHigh']:.3f}) win {v['winRate']:.2f}" for f, v in r["byJudge"].items())
        print(f"{r['modelId']} [{r['style']}] sha {r['sha256'][:8]}: {fams}")


if __name__ == "__main__":
    main()
