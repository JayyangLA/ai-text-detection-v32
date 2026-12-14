"""Rule unit tests and full pilot replay with a disk-backed mock transport."""

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import style_v2 as v
from execution import Ledger
from style_controls import constraints, inspect, request, run_assignment
from workflow import read_json

SOURCE = "You should record about 72 kg in the log if the reading is stable."
EDIT = "You should write about 72 kg in the log if the reading is stable."


class Identity:
    """Copy every source. This must always trigger exactly one repair."""

    def send(self, payload, _):
        return {
            "model": payload["model"],
            "id": "mock",
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {
                        "content": json.loads(payload["messages"][1]["content"])["source_text"]
                    },
                }
            ],
            "usage": {"prompt_tokens": 3, "completion_tokens": 4},
        }


class StylePilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = v.Archive()

    def test_control(self):
        for style in v.STYLES:
            self.assertFalse(inspect(SOURCE, EDIT, style)["repair"])
        self.assertTrue(inspect(SOURCE, SOURCE, "neutral")["repair"])
        self.assertIn("incomplete", inspect(SOURCE, EDIT, "plain", "length")["reasons"])

    def test_obligation(self):
        self.assertIn("modality", inspect(SOURCE, EDIT.replace("should", "must"), "plain")["changes"])
        self.assertIn("modality", inspect("We shouldn't go.", "We mustn't go.", "formal")["changes"])
        self.assertNotIn("scope", inspect("We cannot go.", "We can't go.", "plain")["changes"])

    def test_conditions(self):
        for before, after in [("if", "when"), ("if", "unless"), ("if", "if not")]:
            self.assertIn("scope", inspect(SOURCE, EDIT.replace(before, after), "plain")["changes"])

    def test_disallow_numeric_or_unit_drift(self):
        for fragment, field in [
            ("72 g", "quantities"),
            ("72 kg and 158 ounces", "numbers"),
            ("7.2 kg", "numbers"),
        ]:
            self.assertIn(field, inspect(SOURCE, EDIT.replace("72 kg", fragment), "formal")["changes"])
        self.assertIn(
            "numbers", inspect("He scored 2, then 3.", "He scored 3, then 2.", "plain")["changes"]
        )

    def test_counts(self):
        src = " ".join(["source"] * 71)
        limits = constraints(src, "formal")
        self.assertEqual((limits["min_words"], limits["max_words"]), (64, 78))
        for n in [63, 64, 78, 79]:
            self.assertEqual(inspect(src, "word " * n, "plain")["words_ok"], 64 <= n <= 78)

    def test_budget(self):
        self.assertIn("neutral_edit_budget", inspect(SOURCE, "word " * 14, "neutral")["reasons"])
        self.assertIn(
            "neutral_sentences", inspect(SOURCE, EDIT.replace(" if", ". If"), "neutral")["reasons"]
        )

    def test_first_and_repair_isolated(self):
        payloads = [request(SOURCE, s, 1729) for s in v.STYLES]
        self.assertEqual(len({p["messages"][0]["content"] for p in payloads}), 3)
        for p in payloads:
            data = json.loads(p["messages"][1]["content"])
            self.assertEqual(data["source_text"], SOURCE)
            self.assertFalse(
                {"score", "threshold", "detector", "question", "task_id", "prior_attempt"} & data.keys()
            )
            self.assertNotIn("detector", p["messages"][0]["content"].lower())
        with self.assertRaises(ValueError):
            request(SOURCE, "neutral", 1729, dict(text=EDIT, finish="stop"))

    def test_repair_selection(self):
        for results, expected in [([EDIT], False), ([SOURCE, EDIT], False), ([SOURCE, SOURCE], True)]:
            sent = []

            def send(payload, slot):
                item = json.loads(payload["messages"][1]["content"])
                self.assertEqual(item["source_text"], SOURCE)
                if sent:
                    self.assertEqual(item["prior_attempt"], SOURCE)
                    self.assertIn("unchanged_wording", item["failed_checks"])
                sent.append(slot)
                return dict(text=results[len(sent) - 1], finish="stop")

            step = run_assignment(SOURCE, "plain", 2718, "a", send)
            self.assertEqual(len(set(sent)), len(results))
            self.assertEqual(step["unresolved"], expected)
            self.assertEqual(step["selected"], "repair" if len(results) == 2 else "first")

    def test_full_disk_recovery_and_primaries(self):
        with TemporaryDirectory(dir=ROOT / "verification") as tmp, redirect_stdout(io.StringIO()):
            path = Path(tmp)
            a = self.archive
            manifest = v.plan(a, path)
            self.assertEqual(manifest["first_payloads"], 228)
            self.assertEqual(manifest["max_total_calls"], 480)
            ledger = Ledger(path / "mock", 1, Identity())
            with self.assertRaisesRegex(ValueError, "cap"):
                v.process(a, manifest, ledger, "run", path)
            self.assertEqual(ledger.attempts, 1)
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                v.process(a, manifest, Ledger(path / "mock"), "collect", path)
            ledger = Ledger(path / "mock", 479, Identity())
            stats = v.process(a, manifest, ledger, "run", path)
            self.assertEqual(
                (stats["requests"], stats["repairs"], stats["unresolved"]), (480, 240, 240)
            )
            self.assertEqual((ledger.attempts, ledger.hits), (479, 1))
            self.assertEqual(stats["usage"]["prompt_tokens"], 1440)
            rows = v.process(a, manifest, Ledger(path / "mock"), "collect", path)
            for label, items in rows.items():
                self.assertEqual(len(items), 240)
                self.assertEqual(
                    v.export(a, manifest, items, label, path, forms=True), {"single": 320, "pair": 240}
                )
                self.assertTrue(all(v.source_for(a, j)["text"] == j["text"] for j in items))
                self.assertTrue(
                    all(j["stage"] == ("first" if label == "first" else "repair") for j in items)
                )
            record = read_json(path / "results/steps.json")
            self.assertEqual(len(record["histories"]), 240)
            self.assertEqual(v.process(a, manifest, Ledger(path / "mock"), "status")["complete"], 240)

    def test_legacy_replay(self):
        with TemporaryDirectory(dir=ROOT / "verification") as tmp, redirect_stdout(io.StringIO()):
            out = v.old_outputs(self.archive, Path(tmp))
            self.assertEqual((out["new_generations"], out["parents"], out["all_within"]), (0, 80, 10))
            self.assertEqual(out["overall"]["words_ok"], 133)
            self.assertEqual(out["overall"]["would_repair"], 206)


if __name__ == "__main__":
    unittest.main(verbosity=2)
