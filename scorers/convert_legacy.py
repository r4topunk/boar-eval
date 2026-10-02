#!/usr/bin/env python3
"""Legacy rows -> EvalTrace jsonl (protocol 1.0.0). Two input shapes, detected per row:

  exp-06  desktop runner rows (rnd/kiln/exp-06-desktop-answerer/README.md §2: id, commit, tier, reasonCodes, sources,
          shownSources, citedTitles, answer, flags, receipt, host, packs, ...)  -> adapter desktop-node
  device  eval/ app rows (Plumb's iPhone runs: queryId, query, answer, retrievedTitles, citedTitles, declined,
          reasonCodes, tier, ttftMs, totalLatencyMs, receipt, ...)             -> adapter ios-app (or --adapter)

What legacy rows do not have, and how it is filled:
  retrieval.raw / dropped   unknown: raw = kept, dropped = []  (exp-06 kept = `sources`; device kept = retrievedTitles)
  legacy marker             runtime.versions.legacy = "exp-06" | "eval-device" (the schema allows no top-level extra)
  sampler                   exp-06: seed 42, temperature = row.temp or 0.7 (exp-06 P2 config); device: from flags
  events                    []  (legacy rows kept no event stream)
  device rows' commit/host  from --commit / --host (the rows do not carry them)

Usage: python3 scorers/convert_legacy.py IN.jsonl --out OUT.jsonl [--run-id ID] [--arm LABEL]
           [--commit SHA --host "iPhone13 iOS 26.6.2" --platform ios --ram-gb 4 --adapter ios-app]
"""
import argparse, json, sys
from datetime import datetime, timezone
from pathlib import Path

PROTOCOL_VERSION = "1.0.0"
EXP06_TEMP = 0.7
EXP06_SEED = 42


def truthy(v):
    return v is True or (isinstance(v, str) and v.strip().lower() in ("true", "1", "yes")) or v == 1


def src(s):
    if isinstance(s, str):
        return {"title": s, "section": None, "source": None, "similarity": None}
    return {"title": s.get("title") or "", "section": s.get("section"), "source": s.get("source"),
            "similarity": s.get("similarity")}


def task_of(codes):
    return next((c.split(":", 1)[1] for c in codes if c.startswith("task:")), None)


def warning_codes(ws):
    out = []
    for w in ws or []:
        out.append(w if isinstance(w, str) else w.get("code") or json.dumps(w, sort_keys=True))
    return out


def iso(v):
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(v / 1000, tz=timezone.utc).isoformat().replace("+00:00", "Z")
    return str(v)


def num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def error_of(e):
    if not e:
        return None
    if isinstance(e, dict):
        return {"code": str(e.get("code") or "legacy-error"), "message": str(e.get("message") or json.dumps(e))}
    return {"code": "legacy-error", "message": str(e)}


def from_exp06(r, run_id, arm):
    codes = list(r.get("reasonCodes") or [])
    kept = [src(s) for s in r.get("sources") or []]
    rec = r.get("receipt") or {}
    flags = r.get("flags") or {}
    host = r.get("host") or {}
    config = {"commit": r["commit"], "arm": arm or r["commit"], "modelId": r["model"], "settings": r.get("settings") or {},
              "kit": [{"id": p["id"], "sha256": p["sha256"]} for p in r.get("packs") or []],
              "device": {"platform": (r.get("device") or {}).get("platform", "ios"), "ramGb": (r.get("device") or {}).get("ramGb", 4)}}
    runtime = {"adapter": "desktop-node", "host": host.get("cpu") or "unknown", "model": r["model"],
               "sampler": {"temperature": r["temp"] if r.get("temp") is not None else EXP06_TEMP, "seed": EXP06_SEED},
               "versions": {"legacy": "exp-06", "legacyLabel": str(r.get("label") or "")}}
    if num(host.get("loadAvg1m")) is not None:
        runtime["loadAvg1m"] = host["loadAvg1m"]
    return {
        "protocol": PROTOCOL_VERSION, "runId": run_id, "itemId": r["id"], "question": r.get("question") or "",
        "engine": {"commit": r["commit"], "arm": config["arm"], "dirty": False},
        "runtime": runtime, "config": config,
        "route": {"task": task_of(codes), "tier": r.get("tier"), "outcome": r.get("outcome"), "reasonCodes": codes},
        "retrieval": {"raw": list(kept), "kept": kept, "dropped": []},
        "answer": {"text": r.get("answer") or "", "cited": list(r.get("citedTitles") or []),
                   "shown": [s["title"] if isinstance(s, dict) else s for s in r.get("shownSources") or []],
                   "declined": truthy(flags.get("declined")), "weakSources": truthy(flags.get("weak_sources")),
                   "warnings": warning_codes(flags.get("warnings"))},
        "timing": {"ttftMs": num(rec.get("ttftMs")), "totalMs": num(rec.get("totalMs")), "retrievalMs": num(rec.get("retrievalMs")),
                   "prefillMs": num(rec.get("prefillMs")), "decodeTokPerSec": num(rec.get("tokPerSec")),
                   "promptTokens": num(rec.get("promptTokens")), "outputTokens": num(rec.get("tokens"))},
        "resources": None, "events": [], "error": error_of(r.get("error")), "createdAt": iso(r.get("createdAt") or ""),
    }


def from_device(r, run_id, arm, commit, host, platform, ram_gb, adapter):
    codes = list(r.get("reasonCodes") or (r.get("receipt") or {}).get("reasonCodes") or [])
    titles = list(r.get("retrievedTitles") or [])
    kept = [src(t) for t in titles]
    rec = r.get("receipt") or {}
    model = r.get("modelId") or rec.get("modelId") or "unknown"
    toks = num(r.get("tokensGenerated"))
    tps = num(r.get("tokPerSec"))
    config = {"commit": commit, "arm": arm or commit, "modelId": model, "settings": r.get("answerSettings") or {},
              "kit": [], "device": {"platform": platform, "ramGb": ram_gb}}
    warns = warning_codes(r.get("warnings"))
    return {
        "protocol": PROTOCOL_VERSION, "runId": run_id, "itemId": r["queryId"], "question": r.get("query") or r.get("question") or "",
        "engine": {"commit": commit, "arm": config["arm"], "dirty": False},
        "runtime": {"adapter": adapter, "host": host, "model": model, "sampler": {},
                    "versions": {"legacy": "eval-device", "legacyRunId": str(r.get("runId") or ""),
                                 "legacyEvalSet": str(r.get("evalSetVersion") or "")}},
        "config": config,
        "route": {"task": task_of(codes), "tier": r.get("tier"), "outcome": r.get("outcome"), "reasonCodes": codes},
        "retrieval": {"raw": list(kept), "kept": kept, "dropped": []},
        "answer": {"text": r.get("answer") or "", "cited": list(r.get("citedTitles") or []), "shown": titles,
                   "declined": truthy(r.get("declined")), "weakSources": "weak_sources" in warns, "warnings": warns},
        "timing": {"ttftMs": num(r.get("ttftMs")), "totalMs": num(r.get("totalLatencyMs")), "retrievalMs": num(rec.get("retrievalMs")),
                   "prefillMs": None, "decodeTokPerSec": tps if toks else None, "promptTokens": None, "outputTokens": toks},
        "resources": None, "events": [], "error": error_of(r.get("error")), "createdAt": iso(r.get("createdAt") or ""),
    }


def convert_rows(rows, run_id, arm=None, commit=None, host="unknown device", platform="ios", ram_gb=4, adapter="ios-app"):
    out = []
    for r in rows:
        if "queryId" in r:
            if not commit:
                raise SystemExit("device rows carry no commit: pass --commit")
            out.append(from_device(r, run_id, arm, commit, host, platform, ram_gb, adapter))
        else:
            out.append(from_exp06(r, run_id, arm))
    return out


def convert(path, out, run_id=None, **kw):
    rows = [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]
    traces = convert_rows(rows, run_id or Path(path).stem, **kw)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text("".join(json.dumps(t, ensure_ascii=False, sort_keys=True) + "\n" for t in traces))
    return traces


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("--out", required=True)
    ap.add_argument("--run-id")
    ap.add_argument("--arm")
    ap.add_argument("--commit", help="device rows only")
    ap.add_argument("--host", default="unknown device", help="device rows only")
    ap.add_argument("--platform", default="ios", choices=["ios", "android"])
    ap.add_argument("--ram-gb", type=float, default=4)
    ap.add_argument("--adapter", default="ios-app", choices=["ios-app", "android-app"])
    a = ap.parse_args(argv)
    ts = convert(a.input, a.out, a.run_id, arm=a.arm, commit=a.commit, host=a.host, platform=a.platform,
                 ram_gb=a.ram_gb, adapter=a.adapter)
    print(f"wrote {len(ts)} traces -> {a.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
