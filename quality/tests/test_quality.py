"""quality/: the ruler pipeline that builds the app's quality table. Golden: the ported metric code reproduces DEVICE-FINAL's
published numbers from its own judgments (Pixel 8a, LabRat, seed 42: Claude 0.167 (0.129-0.209), Codex 0.244 (0.193-0.298)).
Never prints item, reference or answer text."""
import json, os, re, tempfile, unittest
from pathlib import Path

from quality import metrics as M, mk_request, ruler, table, traces

DF = Path("/Users/r4to/Script/boar/rnd/research/coordinator/arms/device-final")
CATALOG = Path(os.environ.get("BOAR_APP_CATALOG", "/Users/r4to/Script/boar/boar-app/android-native/app/src/main/assets/boar-data/catalog.json"))
HAVE_DF = (DF / "judge" / "dev-s42.opus.judgments.jsonl").is_file() and (ruler.bench_dir() / "questions.jsonl").is_file()


@unittest.skipUnless(HAVE_DF, "DEVICE-FINAL judgments or the judge bench are not on this machine")
class Golden(unittest.TestCase):
    def setUp(self):
        self.qs = ruler.questions()
        self.ids = list(self.qs)
        self.W = {i: self.qs[i]["weight"] for i in self.qs}
        self.H = [i for i in self.ids if not self.qs[i]["anchor"]]

    def fam(self, f, seed="42"):
        return M.load(DF / f"judge/dev-s{seed}.{f}.judgments.jsonl", DF / f"traces/dev-s{seed}.traces.jsonl", self.ids)

    def test_reproduces_device_final_claude(self):
        s = M.summarize(self.fam("opus"), self.H, self.ids, self.W)
        self.assertEqual(s["n"], 71)
        self.assertEqual(round(s["U"], 3), 0.167)
        self.assertEqual(s["CI"], [0.129, 0.209])
        self.assertEqual(s["win_rate"], 0.0)

    def test_reproduces_device_final_codex(self):
        s = M.summarize(self.fam("codex"), self.H, self.ids, self.W)
        self.assertEqual(round(s["U"], 3), 0.244)
        self.assertEqual(s["CI"], [0.193, 0.298])

    def test_reproduces_pooled_seeds(self):
        s = M.summarize(M.pool([self.fam("opus", "42"), self.fam("opus", "43")]), self.H, self.ids, self.W)
        self.assertEqual(round(s["U"], 3), 0.165)
        self.assertEqual(s["CI"], [0.127, 0.205])

    def test_table_from_real_judgments(self):
        man = dict(pipeline="labrat-0ad476ca", device="Pixel 8a", entries=[dict(modelId="qwen3-1.7b-q4km", style="succinct", runs=[
            dict(traces=str(DF / f"traces/dev-s{s}.traces.jsonl"), judgments=dict(claude=str(DF / f"judge/dev-s{s}.opus.judgments.jsonl"),
                                                                               codex=str(DF / f"judge/dev-s{s}.codex.judgments.jsonl"))) for s in ("42", "43")])])
        t = table.build(man, Path("/"), [CATALOG] if CATALOG.is_file() else [], date="2026-11-29") if CATALOG.is_file() else None
        if t is None:  # no boar-app checkout: the sha comes from the manifest
            man["entries"][0]["sha256"] = "0" * 64
            t = table.build(man, Path("/"), date="2026-11-29")
        self.assertEqual(t["format"], "boar-quality/1")
        r = t["models"][0]
        self.assertEqual(r["n"], 63)
        self.assertEqual(r["byJudge"]["claude"]["seeds"], 2)
        self.assertTrue(r["ciLow"] <= r["score"] <= r["ciHigh"])
        self.assertEqual(r["score"], r["byJudge"]["claude"]["score"])
        self.assertGreater(r["byJudge"]["codex"]["score"], r["score"])  # the cross-family offset: Codex reads higher

    def test_table_fails_closed_on_missing_judgments(self):
        with tempfile.TemporaryDirectory() as d:
            j = Path(d) / "half.jsonl"
            rows = ruler.read_jsonl(DF / "judge/dev-s42.opus.judgments.jsonl")
            j.write_text("".join(json.dumps(r) + "\n" for r in rows[: len(rows) // 2]))
            man = dict(entries=[dict(modelId="x", sha256="a" * 64, style="succinct",
                                     runs=[dict(traces=str(DF / "traces/dev-s42.traces.jsonl"), judgments=dict(claude=str(j)))])])
            with self.assertRaisesRegex(ValueError, "not judged in both orders"):
                table.build(man, Path("/"))


class Request(unittest.TestCase):
    def test_single_turn_legacy_request(self):
        r = mk_request.request("Llama 3.2 3B", "succinct", 42, ruler.items())
        self.assertRegex(r["requestId"], r"^[a-z0-9][a-z0-9-]{0,63}$")  # DeviceEval.REQUEST_ID
        self.assertEqual(r["pipeline"], "legacy")
        self.assertEqual(len(r["questions"]), 67)
        self.assertTrue(all(set(q) == {"id", "query", "category"} for q in r["questions"]))
        self.assertEqual(r["evalSetVersion"], "ruler-v0.4")
        self.assertRegex(r["evalSetVersion"], r"^[A-Za-z0-9_.-]{1,64}$")  # DeviceEval.SET_VERSION

    def test_headline_is_63(self):
        if not (ruler.bench_dir() / "questions.jsonl").is_file():
            self.skipTest("judge bench not here")
        self.assertEqual(len(table.headline_ids(ruler.questions(), ruler.items())), 63)


def row(qid, model="m1", outcome="success", answer="text", style="succinct", **kw):
    return dict(queryId=qid, modelId=model, outcome=outcome, answer=answer, style=style, personalityId=style, engine="native",
                appVersion="2.1.0", runId="eval-x", retrievedTitles=["A"], tokensGenerated=40, **kw)


class Traces(unittest.TestCase):
    def test_maps_rows_and_marks_errors(self):
        rows = [row("a"), row("b", outcome="failure", answer="", errorMessage="model failed to load"), row("c", answer="  "),
                row("d", timedOut=True), row("a", answer="re-ask"), row("a", model="m2")]
        t = traces.to_traces(rows, "m1", order=["a", "b", "c", "d", "z"])
        self.assertEqual([x["itemId"] for x in t], ["a", "b", "c", "d"])
        self.assertEqual(t[0]["answer"]["text"], "text")  # first try kept
        self.assertIsNone(t[0]["error"])
        self.assertEqual(t[1]["error"], "model failed to load")
        self.assertEqual(t[2]["error"], "empty answer")
        self.assertEqual(t[3]["error"], "success")
        self.assertFalse(any(x["ruler"]["refusedZ"] for x in t))

    def test_refuses_mixed_or_foreign_rows(self):
        with self.assertRaisesRegex(traces.RowError, "no row of model"):
            traces.to_traces([row("a")], "other")
        with self.assertRaisesRegex(traces.RowError, "one style"):
            traces.to_traces([row("a"), row("b", style="detailed")], "m1")
        with self.assertRaisesRegex(traces.RowError, "native"):
            traces.to_traces([dict(row("a"), engine="answer")], "m1")


class Metrics(unittest.TestCase):
    def test_both_orders_needed_and_refusal_scores_zero(self):
        with tempfile.TemporaryDirectory() as d:
            tr = Path(d) / "t.jsonl"; jf = Path(d) / "j.jsonl"
            tr.write_text("".join(json.dumps(dict(itemId=i, ruler=dict(refusedZ=i == "z", kept=True))) + "\n" for i in ("a", "b", "z")))
            m = lambda b, r, w: dict(boar=dict(correctness=b, completeness=b, usefulness=b), ref=dict(correctness=r, completeness=r, usefulness=r), winner=w)
            js = [dict(ok=True, queryId="a", order="AB", mapped=m(3, 5, "ref")), dict(ok=True, queryId="a", order="BA", mapped=m(3, 5, "ref")),
                  dict(ok=True, queryId="b", order="AB", mapped=m(5, 5, "tie")),
                  dict(ok=True, queryId="z", order="AB", mapped=m(5, 5, "boar")), dict(ok=True, queryId="z", order="BA", mapped=m(5, 5, "boar"))]
            jf.write_text("".join(json.dumps(x) + "\n" for x in js))
            G = M.load(jf, tr, ["a", "b", "z"])
            self.assertEqual(sorted(G), ["a", "z"])
            s = M.summarize(G, ["a", "z"], ["a", "b", "z"], dict(a=1.0, b=1.0, z=0.5))
            self.assertAlmostEqual(s["U"], (1.0 * 2 + 0.5 * 0) / (1.0 * 4 + 0.5 * 4))
            self.assertEqual(s["wtl"], {"loss": 2})


if __name__ == "__main__":
    unittest.main()
