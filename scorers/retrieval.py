"""Retrieval axis (deterministic). With gold source titles for an item:
  recall@k        |gold ∩ titles(retrieval.raw[:k])| / |gold|  (raw = what the retriever returned, before the gates)
  on-topic drop   a gold title present in retrieval.dropped and absent from retrieval.kept (the engine threw away
                  the right source)
Items without gold are counted as "no gold" and never scored. The descriptive part (raw/kept/dropped sizes,
items with shown sources) is reported for every item: it needs no gold.
Titles match case-insensitively after trimming; a gold entry "Title#Section" also requires the section."""
import re
from scorers import stats

DEFAULT_K = 5


def _norm(s):
    return " ".join(str(s or "").split()).casefold()


# Pack titles carry their library as a prefix ("Wikivoyage: Singapore", "ethereum.org: Gas", "Ethereum EIPs/ERCs:
# EIP-1559"); built-in corpus and Wikipedia titles don't. A bare gold title matches the article in any library; a
# prefixed gold title ("Wikivoyage: Singapore") requires that library.
_LIB = re.compile(r"^[^:]{2,40}:\s+")


def _bare(t):
    return _LIB.sub("", str(t or ""), count=1)


def _match(gold, ref):
    title, _, section = gold.partition("#")
    ref_title = ref.get("title")
    if _norm(title) != _norm(ref_title) and (_LIB.match(title) or _norm(title) != _norm(_bare(ref_title))):
        return False
    return not section or _norm(section) == _norm(ref.get("section"))


def _hit(gold, refs):
    return any(_match(gold, r) for r in refs)


def score_retrieval(traces, gold, k=DEFAULT_K, seed=11):
    """traces: {itemId: EvalTrace}; gold: {itemId: [title, ...]}."""
    per_item, recalls, dropped_gold = [], [], []
    for qid, t in traces.items():
        g = gold.get(qid)
        if not g:
            continue
        raw, kept, dropped = t["retrieval"]["raw"], t["retrieval"]["kept"], t["retrieval"]["dropped"]
        found = [x for x in g if _hit(x, raw[:k])]
        lost = [x for x in g if _hit(x, dropped) and not _hit(x, kept)]
        rec = len(found) / len(g)
        recalls.append(rec)
        if lost:
            dropped_gold.append({"id": qid, "gold_dropped": lost})
        per_item.append({"id": qid, "recall": rec, "found": found, "gold": g, "gold_dropped": lost})
    n_traces = len(traces)
    legacy = sum(1 for t in traces.values() if t["runtime"].get("versions", {}).get("legacy"))
    desc = {
        "n_traces": n_traces,
        "items_with_shown_sources": sum(1 for t in traces.values() if t["answer"]["shown"]),
        "raw_mean": stats.mean(len(t["retrieval"]["raw"]) for t in traces.values()) if n_traces else None,
        "kept_mean": stats.mean(len(t["retrieval"]["kept"]) for t in traces.values()) if n_traces else None,
        "dropped_total": sum(len(t["retrieval"]["dropped"]) for t in traces.values()),
        "legacy_traces": legacy,
    }
    if not recalls:
        return {"status": "no gold", "k": k, "n_gold_items": 0, "n_traces": n_traces, "descriptive": desc,
                "line": f"no gold: 0/{n_traces} traced items have gold source titles"}
    return {
        "status": "ok", "k": k, "n_gold_items": len(recalls), "n_traces": n_traces,
        "recall_at_k": stats.mean(recalls), "recall_at_k_ci95": stats.bootstrap_ci(recalls, stats.mean, seed=seed),
        "n_on_topic_gold_dropped": len(dropped_gold), "on_topic_gold_dropped": dropped_gold,
        "items": per_item, "descriptive": desc,
        "line": f"recall@{k} {stats.mean(recalls):.2f} over {len(recalls)} items with gold; "
                f"on-topic gold dropped in {len(dropped_gold)}",
    }
