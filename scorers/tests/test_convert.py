"""convert_legacy: legacy desktop/device rows -> EvalTrace that the Zod contract accepts."""
import json, subprocess, tempfile, unittest
from pathlib import Path

from scorers.tests.helpers import FIX, HAS_NODE, REPO, fx, load
from scorers.convert_legacy import convert, convert_rows
from scorers.trace import TraceError, check_trace, memory_answer
from scorers.tests.helpers import FIXTURES_OK, FIXTURES_MSG
import unittest as _ut
if not FIXTURES_OK:
    raise _ut.SkipTest(FIXTURES_MSG)

TRACE_FIXTURES = sorted(FIX.glob("*.traces.jsonl"))


class Converted(unittest.TestCase):
    def test_desktop_fields(self):
        ts = load("x8b-14de107.traces.jsonl")
        self.assertEqual(len(ts), 54)
        t = ts["vit-hum-001"]
        self.assertEqual(t["runtime"]["adapter"], "desktop-node")
        self.assertEqual(t["runtime"]["versions"]["legacy"], "exp-06")
        self.assertEqual((t["engine"]["commit"], t["route"]["task"], t["route"]["tier"]), ("14de107", "research", "fast"))
        self.assertEqual(t["runtime"]["sampler"], {"temperature": 0.7, "seed": 42})
        self.assertEqual(sum(x["answer"]["declined"] for x in ts.values()), 29)        # exp-08b README: 29/54
        self.assertEqual(sum(1 for x in ts.values() if not x["answer"]["shown"]), 11)  # no shown sources 11/54
        for x in ts.values():
            self.assertEqual(x["retrieval"]["raw"], x["retrieval"]["kept"])  # legacy: raw unknown -> raw = kept
            self.assertEqual(x["retrieval"]["dropped"], [])
            self.assertIsNone(x["resources"])

    def test_device_fields(self):
        ts = load("iphone-run2-device.traces.jsonl")
        t = next(iter(ts.values()))
        self.assertEqual(t["runtime"]["adapter"], "ios-app")
        self.assertEqual(t["runtime"]["versions"]["legacy"], "eval-device")
        self.assertEqual(t["engine"]["commit"], "14de107")
        self.assertEqual(sum(x["answer"]["declined"] for x in ts.values()), 27)

    def test_health_memory_answers_577912b6(self):
        ts = load("x8b-577912b6.traces.jsonl")
        self.assertTrue(memory_answer(ts["vit-hlt-001"]) and memory_answer(ts["vit-hlt-002"]))
        self.assertFalse(memory_answer(load("x8b-14de107.traces.jsonl")["vit-hlt-001"]))

    def test_device_rows_need_commit(self):
        with self.assertRaises(SystemExit):
            convert_rows([{"queryId": "q", "answer": "a"}], "r")

    def test_check_trace_rejects(self):
        t = next(iter(load("x8b-14de107.traces.jsonl").values()))
        for bad in ({**t, "protocol": "0.9"}, {k: v for k, v in t.items() if k != "timing"}, {**t, "answer": {**t["answer"], "declined": "true"}}):
            with self.assertRaises(TraceError):
                check_trace(bad)

    def test_rebuild_is_byte_identical(self):
        src = Path("/Users/r4to/Script/boar/rnd/kiln/exp-08b-ios-main-regression/runs/x8b-577912b6.jsonl")
        if not src.exists():
            self.skipTest("rnd/ not on this machine")
        with tempfile.TemporaryDirectory() as d:
            convert(src, Path(d) / "t.jsonl", run_id="x8b-577912b6", arm="577912b6")
            self.assertEqual((Path(d) / "t.jsonl").read_bytes(), fx("x8b-577912b6.traces.jsonl").read_bytes())


@unittest.skipUnless(HAS_NODE, "node is required for the Zod contract check")
class ZodContract(unittest.TestCase):
    def test_fixtures_parse_with_protocol(self):
        if not (REPO / "packages/protocol/node_modules/zod").exists():
            self.skipTest("packages/protocol deps not installed (pnpm install)")
        p = subprocess.run(["node", "harness/validate.mjs", *map(str, TRACE_FIXTURES)], cwd=REPO, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(p.stdout.count("\nok ") + p.stdout.startswith("ok "), len(TRACE_FIXTURES))


if __name__ == "__main__":
    unittest.main(verbosity=2)
