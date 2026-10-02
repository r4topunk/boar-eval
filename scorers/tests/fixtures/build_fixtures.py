#!/usr/bin/env python3
"""Rebuilds the test fixtures from the read-only R&D runs (rnd/, wt/). Run once; the outputs are committed.
Judgment rows are stripped to the fields the scorer reads (no verdict rationale: it paraphrases reference text)."""
import hashlib, json, shutil, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from scorers.convert_legacy import convert  # noqa: E402

BOAR = Path("/Users/r4to/Script/boar")
KILN = BOAR / "rnd/kiln"
PLUMB = BOAR / "rnd/plumb/data"
SYS2 = "qwen2.5-1.5b-instruct-q4km__iphone-14de107-device"
SYS3 = "qwen2.5-1.5b-instruct-q4km__iphone-14de107-device-vital5"
SYSP38 = "qwen2.5-1.5b-instruct-q4km__iphone-14de107-bench-p3-8"
IPHONE = dict(commit="14de107", host="iPhone 13 (iPhone14,5) iOS 26.6.2, build rc6eval-r11-0459", platform="ios", ram_gb=4, adapter="ios-app")
JUDGE_KEEP = ("queryId", "category", "order", "ok", "mapped", "system", "reference", "judgeModel", "judgeVersion", "seed", "subset")

DESKTOP = {
    "exp06-p2-14de107": (KILN / "exp-06-desktop-answerer/runs/p2-iphone13-1.5b.jsonl", "14de107"),
    "x8b-14de107": (KILN / "exp-08b-ios-main-regression/runs/x8b-14de107.jsonl", "14de107"),
    "x8b-a0b25465": (KILN / "exp-08b-ios-main-regression/runs/x8b-a0b25465.jsonl", "a0b25465"),
    "x8b-577912b6": (KILN / "exp-08b-ios-main-regression/runs/x8b-577912b6.jsonl", "577912b6"),
}
DEVICE = {"iphone-run2-device": SYS2, "iphone-run3-vital5": SYS3, "iphone-p3-8": SYSP38}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    src = {}
    for name, (p, arm) in DESKTOP.items():
        convert(p, HERE / f"{name}.traces.jsonl", run_id=name, arm=arm)
        src[f"{name}.traces.jsonl"] = {"from": str(p), "sha256": sha(p)}
    for name, system in DEVICE.items():
        p = PLUMB / f"{system}.jsonl"
        convert(p, HERE / f"{name}.traces.jsonl", run_id=name, arm=name, **IPHONE)
        src[f"{name}.traces.jsonl"] = {"from": str(p), "sha256": sha(p)}
    for name, system in (("iphone-run2-device", SYS2), ("iphone-run3-vital5", SYS3)):
        p = PLUMB / f"{system}__vs__claude-code__opus.jsonl"
        rows = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
        (HERE / f"{name}.judgments.jsonl").write_text("".join(json.dumps({k: r[k] for k in JUDGE_KEEP if k in r}) + "\n" for r in rows))
        src[f"{name}.judgments.jsonl"] = {"from": str(p), "sha256": sha(p), "stripped": "verdict (rationale) removed"}
    shutil.copy(PLUMB / "hand-labels-run3-vital5.json", HERE / "hand-labels-run3-vital5.json")
    src["hand-labels-run3-vital5.json"] = {"from": str(PLUMB / "hand-labels-run3-vital5.json"), "sha256": sha(PLUMB / "hand-labels-run3-vital5.json")}
    for f in ("analysis-14de107.json", "analysis-14de107-vital5.json"):  # published numbers only (subsets.device)
        d = json.loads((PLUMB / f).read_text())
        (HERE / f).write_text(json.dumps({"system": d["system"], "subsets": {"device": d["subsets"]["device"]}}, indent=1) + "\n")
        src[f] = {"from": str(PLUMB / f), "sha256": sha(PLUMB / f), "stripped": "subsets.device only"}
    bv0 = BOAR / "rnd/bench/questions/v0"  # bench v0 public split (no reference text) so tests do not depend on rnd/
    for f in ("questions.public.jsonl", "SHA256SUMS.json", "gold/food-001.json", "gold/food-002.json", "gold/food-006.json", "gold/NOTICE.md"):
        (HERE / "bench-v0" / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(bv0 / f, HERE / "bench-v0" / f)
        src[f"bench-v0/{f}"] = {"from": str(bv0 / f), "sha256": sha(bv0 / f)}
    (HERE / "SOURCES.json").write_text(json.dumps(src, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
