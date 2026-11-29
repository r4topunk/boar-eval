"""Ruler metrics over judge.v1 judgments (pairwise vs the reference, both A/B orders), ported from DEVICE-FINAL
(rnd/.../arms/device-final/tools/m1_agg.py, itself RULER-FINAL rf_agg.py) with the item set as a parameter instead of globals.
Same math: per order, mean of correctness/completeness/usefulness on the 1-5 rubric minus 1; U-total = sum w*(app) / sum
w*(ref) over the headline items (health weight 0.5); a refused item scores 0; win only when both orders agree; percentile
bootstrap over items (B 2000, seed 11) with one order drawn per order slot. 0 LLM.
"""
import collections, random

from quality.ruler import read_jsonl

PARTS = ("correctness", "completeness", "usefulness")


def mean(xs):
    return sum(xs) / len(xs)


def load(judgments_path, traces_path, ids):
    """item -> {z, orders[{ma, mr, ca, cr, win}], kept} for items with both orders judged ok."""
    T = {t["itemId"]: t for t in read_jsonl(traces_path)}
    per = collections.defaultdict(dict)
    for r in read_jsonl(judgments_path):
        if r.get("ok"):
            per[r["queryId"]][r["order"]] = r["mapped"]
    out = {}
    for i in ids:
        if len(per.get(i, {})) < 2 or i not in T:
            continue
        os_ = [dict(ma=mean([m["boar"][k] for k in PARTS]), mr=mean([m["ref"][k] for k in PARTS]),
                    ca=m["boar"]["correctness"], cr=m["ref"]["correctness"], win=m["winner"]) for m in per[i].values()]
        out[i] = dict(z=bool(T[i].get("ruler", {}).get("refusedZ")), orders=os_, kept=T[i].get("ruler", {}).get("kept"))
    return out


def st(e, rnd=None):
    os_ = [rnd.choice(e["orders"]) for _ in e["orders"]] if rnd else e["orders"]
    ma, mr, ca, cr = (mean([o[k] for o in os_]) for k in ("ma", "mr", "ca", "cr"))
    wins = {o["win"] for o in os_}
    wtl = "loss" if e["z"] else ({"boar": "win", "ref": "loss", "tie": "tie"}.get(next(iter(wins)), "tie") if len(wins) == 1 else "tie")
    return dict(u=0.0 if e["z"] else ma - 1, r=mr - 1, k=float(ca >= 4 and not e["z"]), kref=float(cr >= 4),
                x=float(not e["z"] and ca <= 1.5), wtl=wtl, z=e["z"], ma=ma - 1, mr=mr - 1)


def ratio(P, items, W):
    items = [i for i in items if i in P]
    d = sum(W[i] * P[i]["r"] for i in items)
    return sum(W[i] * P[i]["u"] for i in items) / d if d else None


def ratio_draw(G, its, rnd, sub, W):
    num = den = 0.0
    for i in its:
        if i in sub and i in G:
            s = st(G[i], rnd)
            num += W[i] * s["u"]
            den += W[i] * s["r"]
    return num / den if den else None


def boot(fn, ids, B=2000, seed=11):
    rnd = random.Random(seed)
    vals = []
    for _ in range(B):
        its = [rnd.choice(ids) for _ in ids]
        v = fn(its, rnd)
        if v is not None:
            vals.append(v)
    vals.sort()
    return [round(vals[int(.025 * len(vals))], 3), round(vals[int(.975 * len(vals)) - 1], 3)]


def summarize(G, headline, all_ids, W):
    """U (point + CI), win-rate, correct-per-100, coverage over the headline items that were judged."""
    P = {i: st(e) for i, e in G.items()}
    h = [i for i in headline if i in P]
    wtl = collections.Counter(P[i]["wtl"] for i in h)
    hs = set(headline)
    return dict(n=len(h), n_expected=len(headline), U=ratio(P, h, W),
                CI=boot(lambda its, rnd: ratio_draw(G, its, rnd, hs, W), list(all_ids)) if h else None,
                win_rate=wtl["win"] / len(h) if h else None, wtl=dict(wtl),
                correct_per_100=100 * mean([P[i]["k"] for i in h]) if h else None,
                coverage=mean([bool(G[i]["kept"]) for i in h]) if h else None)


def pool(seeds):
    """Several seeds of one system: per item, every judged order of every seed."""
    out = {}
    ids = {i for g in seeds for i in g}
    for i in ids:
        es = [g[i] for g in seeds if i in g]
        out[i] = dict(z=all(e["z"] for e in es), orders=[o for e in es for o in e["orders"]], kept=all(e["kept"] for e in es))
    return out
