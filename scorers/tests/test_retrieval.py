"""Retrieval axis: recall@k on retrieval.raw and on-topic gold dropped, or 'no gold'."""
import json, tempfile, unittest
from pathlib import Path

from scorers.tests.helpers import BENCH_V0, load, synth
from scorers.bench import Bench
from scorers.retrieval import score_retrieval
from scorers.tests.helpers import FIXTURES_OK, FIXTURES_MSG
import unittest as _ut
if not FIXTURES_OK:
    raise _ut.SkipTest(FIXTURES_MSG)

ref = lambda t, s=None: {"title": t, "section": s, "source": None, "similarity": None}


class Retrieval(unittest.TestCase):
    def test_no_gold_on_bench_v0(self):
        r = score_retrieval(load("x8b-577912b6.traces.jsonl"), Bench(BENCH_V0).gold_sources())
        self.assertEqual(r["status"], "no gold")
        self.assertEqual(r["line"], "no gold: 0/54 traced items have gold source titles")
        self.assertEqual(r["descriptive"]["legacy_traces"], 54)

    def test_recall_and_dropped(self):
        a = synth("q1", "x")
        a["retrieval"] = {"raw": [ref("Snakebite"), ref("Thailand"), ref("Hiking")], "kept": [ref("Snakebite")], "dropped": [ref("Thailand"), ref("Hiking")]}
        b = synth("q2", "y")
        b["retrieval"] = {"raw": [ref("Andes"), ref("Altitude sickness", "Treatment")], "kept": [ref("Andes")], "dropped": [ref("Altitude sickness", "Treatment")]}
        c = synth("q3", "z")  # no gold for q3
        gold = {"q1": ["snakebite", "First aid"], "q2": ["Altitude sickness#Treatment"]}
        r = score_retrieval({"q1": a, "q2": b, "q3": c}, gold, k=5)
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["n_gold_items"], 2)
        self.assertAlmostEqual(r["recall_at_k"], (0.5 + 1.0) / 2)
        self.assertEqual(r["on_topic_gold_dropped"], [{"id": "q2", "gold_dropped": ["Altitude sickness#Treatment"]}])
        self.assertEqual(score_retrieval({"q2": b}, gold, k=1)["recall_at_k"], 0.0)  # gold is raw[1], outside k=1

    def test_gold_from_bench_item_field(self):
        with tempfile.TemporaryDirectory() as d:
            q = json.loads((BENCH_V0 / "questions.public.jsonl").read_text().splitlines()[0])
            q["gold_sources"] = ["Mozi"]
            q["frozen_label"] = True
            (Path(d) / "questions.public.jsonl").write_text(json.dumps(q) + "\n")
            b = Bench(d)
            self.assertEqual(b.gold_sources(), {q["id"]: ["Mozi"]})
            self.assertEqual(b.frozen_ids(), {q["id"]})


if __name__ == "__main__":
    unittest.main(verbosity=2)
