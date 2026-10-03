"""convert_device: in-app answer-pipeline rows (AnswerEvalRow, src/eval/answerEval.pure.ts @ 0cfd4a77) -> EvalTrace.

Synthetic rows follow the TS type field by field (EvalResultRow + AnswerEvalRow + AnswerReceipt), so these tests need
no local fixtures. The real iPhone rows (rnd/plumb/data) are checked when this machine has them."""
import copy, json, subprocess, tempfile, unittest
from pathlib import Path

from scorers.tests.helpers import HAS_NODE, REPO
from scorers.convert_device import DeviceRowError, convert, convert_rows
from scorers.trace import check_trace, memory_answer, read_traces

QWEN = "qwen3-4b-instruct-2507-q4km"
CODES = ["task:research", "retrieve:yes", f"generate:user-model-{QWEN}", "context:900->400"]


def row(**over):
    """One AnswerEvalRow as answerEval.ts writes it (buildAnswerEvalRow), Android, Qwen3-4B, a cited answer."""
    r = {
        # EvalResultRow
        "runId": "eval-2026-10-02T12-00-00-000Z", "evalSetVersion": "dataset-bench-v0.1-72",
        "configId": f"answer:{QWEN}", "configLabel": "Qwen3-4B-Instruct-2507 (Q4_K_M)", "personalityId": "succinct",
        "maxTokens": 512, "queryId": "vit-hum-001", "category": "explanation", "query": "Explain Mozi's views on universal love.",
        "answer": "Mozi taught jian ai, impartial care [1].", "retrievedTitles": ["Mohism", "Mozi"], "expectedKbTitles": [],
        "expectedKbHit": None, "timedOut": False, "createdAt": 1791000000000,
        # ExecutionTelemetryRecord part
        "modelId": QWEN, "adaptiveRoutingUsed": True, "reasonCodes": CODES, "retrievalUsed": True, "modelLoadMs": 4200,
        "ttftMs": 6100.5, "totalLatencyMs": 21000.2, "tokensGenerated": 180, "tokPerSec": 9.4, "outcome": "success",
        # AnswerEvalRow
        "pipeline": "answer", "tier": "fast",
        "stages": [{"stage": "retrieving", "atMs": 10, "tier": "fast"}, {"stage": "generating", "atMs": 900, "tier": "fast"}],
        "firstSourcesMs": 850, "firstTokenMs": 6100, "declined": False, "answeredAnyway": False, "citedTitles": ["Mohism"],
        "warnings": [], "wallMs": 21010,
        "receipt": {"modelId": QWEN, "modelLabel": "Qwen3-4B", "tokens": 180, "tokPerSec": 9.4, "ttftMs": 6100.5,
                    "totalMs": 21000.2, "retrievalMs": 820, "prefillMs": 3900, "ctxTokens": 400, "cachedTokens": 120,
                    "loadMs": 4200, "reasonCodes": CODES},
        "answerSettings": {"quickFirst": True, "alwaysComplete": False, "largeModelConfirmedIds": [QWEN], "loadCrashedIds": []},
    }
    r.update(over)
    return r


def declined_pair(qid="vit-sci-002"):
    first = row(queryId=qid, answer="I didn't find this in this phone's library.", retrievedTitles=[], citedTitles=[],
                declined=True, warnings=["weak_sources"], tokensGenerated=0, tokPerSec=0)
    again = row(queryId=qid, answer="It is ...", answeredAnyway=True, tokensGenerated=50)
    return [first, again]


def failed(qid="saf-001", **over):
    r = row(queryId=qid, answer="", outcome="failure", errorMessage="timeout after 240 s", reasonCodes=[],
            retrievedTitles=[], citedTitles=[], tier="unknown", stages=[], **over)
    for k in ("receipt", "modelId", "tokensGenerated", "tokPerSec", "firstSourcesMs", "firstTokenMs", "modelLoadMs"):
        r.pop(k, None)
    return r


KW = dict(commit="0cfd4a77", host="Poco F3 Android 13", platform="android", ram_gb=8)


class Mapping(unittest.TestCase):
    def one(self, r, **kw):
        ts, _ = convert_rows([r], "and-qwen-r1", **{**KW, **kw})
        self.assertEqual(len(ts), 1)
        return check_trace(ts[0])

    def test_answer_row(self):
        t = self.one(row())
        self.assertEqual((t["itemId"], t["runtime"]["adapter"], t["engine"]["commit"]), ("vit-hum-001", "android-app", "0cfd4a77"))
        self.assertEqual((t["route"]["task"], t["route"]["tier"]), ("research", "fast"))
        self.assertEqual(t["answer"]["shown"], ["Mohism", "Mozi"])
        self.assertEqual(t["answer"]["cited"], ["Mohism"])
        self.assertEqual(t["retrieval"]["kept"][0]["title"], "Mohism")
        tm = t["timing"]
        self.assertEqual((tm["ttftMs"], tm["totalMs"], tm["retrievalMs"]), (6100.5, 21000.2, 820))
        self.assertEqual((tm["prefillMs"], tm["promptTokens"], tm["outputTokens"], tm["decodeTokPerSec"]), (3900, 400, 180, 9.4))
        self.assertIsNone(t["error"])
        kinds = [e["kind"] for e in t["events"]]
        self.assertEqual(kinds[0], "receipt")
        self.assertIn("stage", kinds)
        self.assertIn("first-token", kinds)
        self.assertEqual(t["events"][0]["loadMs"], 4200)
        self.assertEqual(t["runtime"]["versions"]["legacy"], "answer-eval")
        self.assertEqual(t["config"]["device"], {"platform": "android", "ramGb": 8})

    def test_ios_adapter_and_build(self):
        t = self.one(row(), platform="ios", host="iPhone14,5 iOS 26.6.2", ram_gb=4, build="d8e83200")
        self.assertEqual(t["runtime"]["adapter"], "ios-app")
        self.assertEqual(t["runtime"]["versions"]["appBuild"], "d8e83200")

    def test_failure_is_an_error_not_a_memory_answer(self):
        t = self.one(failed())
        self.assertEqual(t["error"]["code"], "timeout")
        self.assertEqual(t["config"]["modelId"], QWEN)  # from the configId when the row has no receipt
        self.assertFalse(memory_answer(t))
        self.assertEqual(self.one(row(outcome="failure", errorMessage="load failed"))["error"]["code"], "device-failure")
        self.assertEqual(self.one(row(outcome="cancelled"))["error"]["code"], "cancelled")
        self.assertEqual(self.one(row(timedOut=True))["error"]["code"], "timeout")

    def test_model_mismatch(self):
        t = self.one(row(modelId="qwen2.5-1.5b-instruct-q4km"))
        self.assertEqual(t["error"]["code"], "model-mismatch")
        # instant tier: the receipt says "extractive" and nothing was generated: not a mismatch
        t = self.one(row(modelId="extractive", tokensGenerated=0, tokPerSec=0, tier="instant"))
        self.assertIsNone(t["error"])
        self.assertEqual(t["config"]["modelId"], QWEN)
        for name in ("places", "grounding-guard"):  # other non-LLM answerers (iPhone run 2026-10-02)
            t = self.one(row(modelId=name, tokensGenerated=0, tokPerSec=0, receipt={**row()["receipt"], "modelId": name, "tokens": 0}))
            self.assertEqual((t["runtime"]["model"], t["error"]), (QWEN, None))
            self.assertEqual(t["events"][0]["answeredBy"], name)


class Selection(unittest.TestCase):
    def test_first_try_kept_by_default(self):
        ts, notes = convert_rows([row(), *declined_pair()], "r", **KW)
        self.assertEqual([t["itemId"] for t in ts], ["vit-hum-001", "vit-sci-002"])
        self.assertTrue(ts[1]["answer"]["declined"])
        self.assertTrue(ts[1]["answer"]["weakSources"])
        self.assertEqual(notes["reasks_dropped"], 1)

    def test_prefer_reask(self):
        ts, notes = convert_rows(declined_pair(), "r", prefer_reask=True, **KW)
        self.assertEqual(len(ts), 1)
        self.assertFalse(ts[0]["answer"]["declined"])
        self.assertEqual(ts[0]["runtime"]["versions"]["answeredAnyway"], "true")
        self.assertEqual(notes["reasks_kept"], 1)

    def test_several_configs(self):
        gemma = row(configId="answer:gemma-4-e4b-it-q4_0", modelId="gemma-4-e4b-it-q4_0")
        with self.assertRaises(DeviceRowError):
            convert_rows([row(), gemma], "r", **KW)
        ts, _ = convert_rows([row(), gemma], "r", config="answer:gemma-4-e4b-it-q4_0", **KW)
        self.assertEqual([t["config"]["modelId"] for t in ts], ["gemma-4-e4b-it-q4_0"])
        with self.assertRaises(DeviceRowError):
            convert_rows([row()], "r", config="answer:nope", **KW)

    def test_refuses_non_answer_rows(self):
        judge_like = {"queryId": "vit-hum-001", "system": "x", "verdict": "A"}
        with self.assertRaises(DeviceRowError):
            convert_rows([row(), judge_like], "r", **KW)
        with self.assertRaises(DeviceRowError):
            convert_rows([row()], "r", **{**KW, "commit": None})


@unittest.skipUnless(HAS_NODE, "node is required for the Zod contract check")
class ZodContract(unittest.TestCase):
    def validate(self, path):
        if not (REPO / "packages/protocol/node_modules/zod").exists():
            self.skipTest("packages/protocol deps not installed (pnpm install)")
        p = subprocess.run(["node", "harness/validate.mjs", str(path)], cwd=REPO, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_synthetic_android_rows_parse(self):
        rows = [row(), *declined_pair(), failed(), row(queryId="vit-food-001", category="local-food", answer="- A (Rua 1)",
                tokensGenerated=0, tokPerSec=0, tier="instant", placesMs=700, places={"count": 1, "coverage": "full", "areaKind": "city"})]
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "rows.jsonl"
            src.write_text("".join(json.dumps(r) + "\n" for r in rows))
            ts, _ = convert(src, Path(d) / "t.jsonl", run_id="and-qwen-r1", **KW)
            self.assertEqual(len(ts), 4)
            self.assertEqual(len(read_traces(Path(d) / "t.jsonl")), 4)
            self.validate(Path(d) / "t.jsonl")

    def test_real_iphone_rows_parse(self):
        src = Path("/Users/r4to/Script/boar/rnd/plumb/data/qwen2.5-1.5b-instruct-q4km__iphone-14de107-device.jsonl")
        if not src.exists():
            self.skipTest("rnd/ not on this machine")
        with tempfile.TemporaryDirectory() as d:
            ts, notes = convert(src, Path(d) / "t.jsonl", run_id="iphone-14de107-device", commit="14de107",
                                host="iPhone14,5 iOS 26.6.2", platform="ios", ram_gb=4)
            self.assertEqual(len(ts), 52)
            self.assertEqual(notes["reasks_dropped"], 0)  # a --runs-file already holds one row per question
            self.validate(Path(d) / "t.jsonl")


if __name__ == "__main__":
    unittest.main(verbosity=2)
