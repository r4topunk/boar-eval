"""The ruler (bench v0.4) as the quality pipeline reads it: items, judge bench (questions with weight/anchor + refs), and
which items a stock boar-app 2.x run can answer. Never prints item, reference or answer text.

Paths: the items are in this repo (bench/v0.4/items.jsonl, sha256 frozen in its SHA256SUMS). The judge bench (questions.jsonl
with rubric, weight, anchor; refs/claude.jsonl) holds reference text, so it stays outside git: BOAR_RULER_BENCH, default the
RULER-FINAL copy in boar-rnd (arms/native-rc/work/v04/bench).
"""
import hashlib, json, os
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ITEMS = REPO / "bench" / "v0.4" / "items.jsonl"
ITEMS_SHA256 = "f9ad2f2f0fc367811ea03690bc9b05e52d85b1ee5fb662600efa818587d33594"
DEFAULT_BENCH = Path("/Users/r4to/Script/boar/rnd/research/coordinator/arms/native-rc/work/v04/bench")
# The frozen reference files, by judge family (first 16 hex of sha256), as DEVICE-FINAL checks them.
# The Codex refs are untracked (reference text never goes to git): the main checkout's copy, or BOAR_CODEX_REFS.
CODEX_REFS = os.environ.get("BOAR_CODEX_REFS", "/Users/r4to/Script/boar/boar-eval/bench/v0.4/refs/v2/codex.jsonl")
REFS = {"claude": ("refs/claude.jsonl", "b27eac37a88918ca"), "codex": (CODEX_REFS, "047cb199e2673bce")}
SET_VERSION = "ruler-v0.4"


def read_jsonl(p):
    with open(p, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def bench_dir():
    return Path(os.environ.get("BOAR_RULER_BENCH", DEFAULT_BENCH))


def items(check=True):
    if check and sha256(ITEMS) != ITEMS_SHA256:
        raise SystemExit(f"{ITEMS} sha256 differs from the frozen ruler")
    return read_jsonl(ITEMS)


def single_turn(its):
    """The stock 2.x device runner answers one question per row (no follow-ups, no device location): single-turn items only."""
    return [i for i in its if len(i["turns"]) == 1]


def questions(bench=None):
    """id -> {weight, anchor, multiTurn, family, type} from the judge bench (rubric and text dropped here)."""
    q = read_jsonl(Path(bench or bench_dir()) / "questions.jsonl")
    return {r["id"]: dict(weight=r["weight"], anchor=bool(r["anchor"]), multiTurn=bool(r.get("multiTurn")), family=r.get("family"), type=r.get("type")) for r in q}


def refs_path(family, bench=None):
    rel, want = REFS[family]
    p = Path(rel) if os.path.isabs(rel) else Path(bench or bench_dir()) / rel
    got = sha256(p)[:16]
    if got != want:
        raise SystemExit(f"{family} refs sha {got} != frozen {want}")
    return p
