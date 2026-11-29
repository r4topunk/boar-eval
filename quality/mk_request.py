#!/usr/bin/env python3
"""A boar-app 2.x device request for the ruler: the single-turn v0.4 items as an outside question set (BenchActivity, pipeline
"legacy", "questions"), one model, one answer style. Prints counts only, never item text.

usage: python3 -I quality/mk_request.py --model llama-3.2-3b --style succinct --seed 42 --out req.json
then (the phone's owner says yes first; screen on, no download running):
  adb shell am start -n team.sopa.aoair/team.sopa.boar.bench.BenchActivity --es run eval --es request64 "$(base64 -i req.json)" --ei waitmin 10
  adb pull /sdcard/Android/data/team.sopa.aoair/files/eval-out eval-out/
The seed is part of the request id only: the app samples at temperature 0.7 with its own seed, so two seeds = two runs.
"""
import argparse, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from quality import ruler  # noqa: E402


def request(model, style, seed, its):
    rid = re.sub(r"[^a-z0-9-]", "-", f"q-{model}-{style}-s{seed}".lower())[:64]
    qs = [dict(id=i["id"], query=i["turns"][0], category=i.get("family") or "v04") for i in ruler.single_turn(its)]
    req = dict(requestId=rid, pipeline="legacy", models=[model], evalSetVersion=ruler.SET_VERSION, questions=qs)
    if style:
        req["style"] = style
    return req


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("--model", required=True, help="selector: part of an installed model's id or label")
    a.add_argument("--style", default="succinct", help="personality id (succinct, detailed); '' = the app's default")
    a.add_argument("--seed", type=int, default=42)
    a.add_argument("--out", required=True)
    o = a.parse_args(argv)
    r = request(o.model, o.style or None, o.seed, ruler.items())
    Path(o.out).write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
    print(f"{r['requestId']}: {len(r['questions'])} questions, style {o.style or 'default'}, {Path(o.out).stat().st_size} bytes")


if __name__ == "__main__":
    main()
