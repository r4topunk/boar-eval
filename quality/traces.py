#!/usr/bin/env python3
"""boar-app 2.x device rows (eval-out/<runId>.jsonl, one row per answer, "engine": "native") -> judge traces in the RULER-FINAL
format (itemId, runId, answer.text, error, engine, ruler{...}) that harness/judge.mjs and judge-codex.mjs read. 0 LLM; never
prints item or answer text.

refusedZ (scored 0 without a judge call in the lite ruler) is always false here: boar-app 2.x has no fixed health text (its
ShortAnswer only shortens health answers), so every answer goes to the judge as written. A failed or empty row is kept with an
error, so the judge drops or floor-scores it (fail closed), never reads it as an answer.

usage: python3 -I quality/traces.py ROWS.jsonl --model-id llama-3.2-3b-instruct-q4km --out T.jsonl [--run-id ID]
"""
import argparse, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from quality import ruler  # noqa: E402


class RowError(ValueError):
    pass


def to_traces(rows, model_id, run_id=None, order=None):
    mine = [r for r in rows if r.get("modelId") == model_id]
    if not mine:
        raise RowError(f"no row of model {model_id} (models in file: {sorted({r.get('modelId') for r in rows})})")
    if any(r.get("engine") != "native" for r in mine):
        raise RowError("rows not written by the native 2.x runner (engine != native)")
    styles = {r.get("style") or r.get("personalityId") for r in mine}
    if len(styles) > 1:
        raise RowError(f"one style per trace file, got {sorted(map(str, styles))}")
    by = {}
    for r in mine:
        by.setdefault(r["queryId"], r)  # first try, as desktop-node does
    ids = order or list(by)
    out = []
    for i in ids:
        r = by.get(i)
        if r is None:
            continue
        text = r.get("answer") or ""
        err = None
        if r.get("outcome") != "success" or r.get("timedOut"):
            err = r.get("errorMessage") or r.get("outcome") or "failure"
        elif not text.strip():
            err = "empty answer"
        out.append(dict(itemId=i, runId=run_id or r.get("runId"), answer=dict(text=text), error=err,
                        engine=dict(arm=f"boar-app-{r.get('appVersion')}-{model_id}", commit=str(r.get("appVersion"))),
                        ruler=dict(kept=bool(r.get("retrievedTitles")), refusedZ=False, nTurns=1, tool=r.get("tool"),
                                   tokens=r.get("tokensGenerated"), style=r.get("style") or r.get("personalityId"))))
    return out


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("rows")
    a.add_argument("--model-id", required=True)
    a.add_argument("--out", required=True)
    a.add_argument("--run-id")
    o = a.parse_args(argv)
    order = [i["id"] for i in ruler.single_turn(ruler.items())]
    tr = to_traces(ruler.read_jsonl(o.rows), o.model_id, o.run_id, order)
    missing = [i for i in order if i not in {t["itemId"] for t in tr}]
    Path(o.out).write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in tr), encoding="utf-8")
    print(json.dumps(dict(traces=len(tr), errored=sum(bool(t["error"]) for t in tr), refused=sum(t["ruler"]["refusedZ"] for t in tr),
                          kept=sum(t["ruler"]["kept"] for t in tr), missing=missing, sha256=ruler.sha256(o.out))))


if __name__ == "__main__":
    main()
