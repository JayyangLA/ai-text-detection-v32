"""Offline integration and regression tests. No production cache or live API."""

import os
import sys
from pathlib import Path

os.environ["OPENBLAS_NUM_THREADS"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source"))
import json
import re
import unittest
from tempfile import TemporaryDirectory

import numpy as np
from execution import Ledger, collect, execute, plan, slot, status
from live_transport import HTTPTransport
from project import (
    DOMAINS,
    MODELS,
    ROOT,
    Archive,
    resolve_path,
    selected,
)
from quality import compare_text, edit_count, evaluate
from report import export_results
from review import PAIR, RUBRIC, kit, summarize_ratings
from review_tools import revision_feedback, validate_review
from statistics_v32 import analyze, contrasts, measure, resample, verify_baseline
from workflow import TransportFailure, atomic_json, digest, read_json
from writing import Roles, bounds, flow, make_jobs, stage, style_request


class Offline:
    """Return the parent text unchanged. This tests exact zero effects, not rewriting."""

    def __init__(self, fail=False):
        self.fail = fail
        self.calls = 0

    def send(self, request, context):
        self.calls += 1
        if self.fail:
            raise TransportFailure("test_disconnect", billing_uncertain=True)
        user = request["messages"][1]["content"]
        if user.startswith("{"):
            text = json.loads(user)["source_text"]
        else:
            text = user.split("<draft>\n", 1)[1].split("\n</draft>")[0]
        return dict(
            model=request["model"],
            usage=dict(prompt_tokens=1, completion_tokens=2),
            choices=[dict(finish_reason="stop", message=dict(content=text))],
        )


def replay(archive):
    """Reconstruct all original stage requests from the local normalized inputs."""
    rows = read_json(ROOT / "verification/fixtures/historical.json")
    seen = set()
    for r in rows:
        d, m, q, s = k = tuple(r["key"])
        if k in seen:
            raise ValueError("Repeated key")
        seen.add(k)
        question = archive.questions[d][q]["question"]
        draft = archive.ai[*k, "D"]["text"]
        review = validate_review(r["reviewer"], draft)
        if review != archive.ai[*k, "M"]["review"]:
            raise ValueError("Review mismatch")
        choices = {
            "D-writer": stage("writer", m, s, question, []),
            "R-writer": stage("writer", m, s, question, archive.evidence(d, q)),
            "S-planner": stage("planner", m, s, question, []),
            "S-writer": stage("writer", m, s, question, [], plan=r["planner"]),
            "M-reviewer": stage("reviewer", m, s, question, [], draft=draft),
            "M-revision": stage(
                "reviser", m, s, question, [], draft=draft, feedback=revision_feedback(review)
            ),
        }
        for key, payload in choices.items():
            if digest(payload) != r[key]:
                raise ValueError(f"{key} differs for {k}")
    return len(seen) * 6


class ResearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = Archive()
        cls.jobs = {route: make_jobs(cls.archive, route, 5) for route in ("cross", "empty", "style")}

    def test_all_historical_stage_requests(self):
        self.assertEqual(replay(self.archive), 1920)

    def test_baseline_and_intervals(self):
        stats = analyze(self.archive, "baseline", 40)
        self.assertEqual(verify_baseline(stats)["paired_intervals"], 144)
        for d, value in zip(DOMAINS, (0.119375, 0.161125)):
            contrast = stats["desklib_minus_fast_gpt2"][d]["generator_gap_M_minus_D"]["auroc"]
            self.assertAlmostEqual(contrast["estimate"], value, places=4)

    def test_disjoint_cohorts(self):
        for d in DOMAINS:
            self.assertEqual(len(set(self.archive.ids[d])), 40)
        with self.assertRaises(ValueError):
            selected(41)
        with self.assertRaises(ValueError):
            resolve_path("../test")

    def test_plans_and_nesting(self):
        for route, count in [("cross", 80), ("empty", 80), ("style", 240)]:
            jobs = self.jobs[route]
            full = make_jobs(self.archive, route, 40)
            self.assertEqual(len(jobs), count)
            self.assertEqual(len(full), 8 * count)
            self.assertTrue({j["id"] for j in jobs} <= {j["id"] for j in full})
        self.assertEqual(len({j["request_sha256"] for j in self.jobs["style"]}), 228)
        self.assertEqual(len({slot(j) for j in self.jobs["style"]}), 240)

    def test_model_only_change_and_empty_control(self):
        hashes = set()
        for job in self.jobs["cross"]:
            payload = dict(job["payload"])
            payload.pop("model")
            self.assertEqual(payload["seed"], job["seed"])
            hashes.add(digest(payload))
        self.assertEqual(len(hashes), 40)
        union = {(slot(j), j["request_sha256"]) for r in ("cross", "empty") for j in self.jobs[r]}
        self.assertEqual(len(union), 102)

    def test_style_isolated(self):
        for job in self.jobs["style"]:
            d, m, q, s, arm = [job[k] for k in ("domain", "model", "task_id", "seed", "source")]
            p = job["payload"]
            self.assertEqual(p["model"], MODELS[0])
            source = self.archive.ai[d, m, q, s, arm]["text"]
            user = json.loads(p["messages"][1]["content"])
            self.assertEqual(user["source_text"], source)
            self.assertEqual(set(user), {"source_text", "min_words", "max_words"})
            self.assertNotRegex(p["messages"][0]["content"].lower(), "detector|auroc|threshold|score")
        self.assertEqual(bounds("a " * 71), (64, 78))
        self.assertRaises(ValueError, style_request, "hello", "../plain", 1729)

    def test_five_roles_and_all_arms(self):
        roles = Roles("p", "w", "r", "e", "s")
        refs = self.archive.evidence("ASQA", self.archive.ids["ASQA"][0])
        for arm in ("D", "S", "R", "M", "RS", "RM", "SM", "RSM"):

            def send(req):
                name = req["model"]
                text = {
                    "p": '{"target":"a","requested_attribute":"x","answer_points":[],"unresolved":[]}',
                    "w": "A full draft.",
                    "r": '{"issues":[]}',
                    "e": "A revised answer.",
                    "s": "Styled.",
                }[name]
                if name == "s":
                    self.assertEqual(
                        json.loads(req["messages"][1]["content"])["source_text"],
                        "A revised answer." if "M" in arm else "A full draft.",
                    )
                elif name != "p":
                    self.assertEqual(refs[0]["id"] in req["messages"][1]["content"], "R" in arm)
                return dict(text=text, finish="stop")

            for protocol, expected in (("basic", "s"), ("controlled", "ss")):
                with self.subTest(arm=arm, protocol=protocol):
                    output = flow(
                        "Test?", 1729, roles, send, arm=arm, passages=refs,
                        style="formal", protocol=protocol,
                    )
                    self.assertEqual(
                        "".join(r["model"] for r in output["stages"]),
                        ("p" if "S" in arm else "") + "w" + ("re" if "M" in arm else "") + expected,
                    )
                    self.assertEqual(output["final_text"], "Styled.")
                    if protocol == "controlled":
                        self.assertTrue(output["unresolved"])

    def test_quality_and_short_answers(self):
        a = "Alice might not pay $23 to Bob in 2025."
        b = "Bob pays $35 to Alice in 2025."
        q = compare_text(a, b, [{"short_answers": ["Alice"]}])
        self.assertTrue(
            {"numbers", "negation", "uncertainty", "names", "outside_10pct"} <= set(q["flags"])
        )
        self.assertTrue(q["changes"]["names"]["order_only"])
        self.assertEqual(q["target_short_hit"], 1)
        self.assertEqual(edit_count(["a", "b"], ["b"]), 1)
        self.assertEqual(compare_text(a, a)["word_edit_fraction"], 0)
        self.assertEqual(compare_text(a, a)["flags"], [])

    def test_auc_ties_threshold_and_bootstrap(self):
        w = resample(2, 40, np.random.default_rng(4))
        self.assertTrue(np.allclose(w[0].sum(axis=1), 1))
        self.assertTrue(np.allclose(w[1].sum(axis=1), 1))
        np.testing.assert_allclose(w[0] * 2, w[1][:, :2] * 100)
        draws = measure(np.array([[1.0, 1.0], [0.0, 0.0]]), np.ones(100), 1.0, w)
        np.testing.assert_allclose(draws[0], [0.25, 1.0, 0.5])
        self.assertTrue(np.all(draws[:, 1] == 1))

    def test_contrast_signs(self):
        x = {
            "Q>Q": 0.8,
            "Q>DS": 0.4,
            "DS>Q": 0.6,
            "DS>DS": 0.5,
            "Q/D": 0.0,
            "Q/M": 0.0,
            "DS/D": 0.0,
            "DS/M": 0.0,
        }
        eff = contrasts(x, "cross")
        self.assertAlmostEqual(eff["interaction"], 0.3)
        self.assertAlmostEqual(eff["reviser_average"], 0.25)
        self.assertAlmostEqual(eff["source_average"], 0.05)

    def test_cost_limit_resume_and_corruption(self):
        with TemporaryDirectory(dir=ROOT / "verification") as folder:
            t = Offline()
            jobs = self.jobs["cross"][:3]
            ledger = Ledger(folder, 2, t)
            with self.assertRaisesRegex(ValueError, "cap"):
                execute(jobs, ledger)
            self.assertEqual(t.calls, 2)
            ledger = Ledger(folder, 1, t)
            execute(jobs, ledger)
            self.assertEqual((ledger.hits, t.calls), (2, 3))
            p = next(Path(folder).glob("*/response.json"))
            data = read_json(p)
            data["result"]["text"] = "corrupt"
            atomic_json(p, data)
            self.assertRaises(ValueError, collect, jobs, ledger)

    def test_network_failure_requires_explicit_retry(self):
        with TemporaryDirectory(dir=ROOT / "verification") as folder:
            job = self.jobs["style"][0]
            ledger = Ledger(folder, 1, Offline(True))
            self.assertRaises(RuntimeError, ledger.send, job["payload"])
            self.assertRaisesRegex(
                ValueError, "Unresolved", Ledger(folder, 1, Offline()).send, job["payload"]
            )
            result = Ledger(folder, 1, Offline(), retry=True).send(job["payload"])
            self.assertEqual(result["finish"], "stop")

    def test_no_key_in_transport_payload(self):
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read(self):
                return b'{"ok":true}'

        def opener(req, timeout):
            self.assertTrue(req.full_url.endswith("/chat/completions"))
            self.assertNotIn(b"example-secret", req.data)
            return Response()

        transport = HTTPTransport("https://example.invalid", "example-secret", opener=opener)
        self.assertTrue(transport.send(self.jobs["cross"][0]["payload"], {})["ok"])

    def test_pipeline_and_blind_review(self):
        with TemporaryDirectory(dir=ROOT / "verification") as temp:
            root = Path(temp)
            ledger = Ledger(root / "private", 100, Offline())
            for route in ("cross", "empty", "style"):
                jobs = make_jobs(self.archive, route, 1)
                path = root / route
                plan(path, jobs, 1)
                execute(jobs, ledger)
                rows = collect(jobs, ledger)
                for r in rows:
                    source = self.archive.ai[
                        r["domain"], r["model"], r["task_id"], r["seed"], r["source"]
                    ]
                    self.assertEqual(source["text"], r["text"])
                    r["scores"] = source["scores"]
                self.assertRaises(ValueError, analyze, self.archive, route, 1, rows[:-1], 30)
                self.assertRaises(ValueError, analyze, self.archive, route, 1, rows + [rows[0]], 30)
                result = analyze(self.archive, route, 1, rows, 30)
                for det in result["detectors"].values():
                    for group in det["domains"].values():
                        for label, eff in group["effects"].items():
                            if (
                                route == "style"
                                and (" - original" in label or "formal - plain" in label)
                            ) or label == "interaction":
                                self.assertEqual(eff["auroc"]["estimate"], 0)
                qc = evaluate(self.archive, rows)
                self.assertTrue(all(r["same_text"] for r in qc["details"].values()))
                export_results(path, result, qc, rows, self.archive)
                self.assertIn("95%", (path / "deliverables/REPORT.html").read_text(encoding="utf8"))
                kit(self.archive, rows, path / "review")
                for mode, rubric in [("single", RUBRIC), ("pair", PAIR)]:
                    page = (path / "review" / (mode + ".html")).read_text(encoding="utf8")
                    data = json.loads(re.search('id="data">(.*?)</script>', page, re.S).group(1))
                    self.assertTrue(all("model" not in i and "variant" not in i for i in data["items"]))
                    saved = dict(
                        kit=data["kit"],
                        mode=mode,
                        ratings={i["code"]: {k: 1 for k in rubric} for i in data["items"]},
                    )
                    file = path / "returned.json"
                    atomic_json(file, saved)
                    self.assertTrue(summarize_ratings(path / "review", file)["groups"])
                    saved["ratings"].pop(next(iter(saved["ratings"])))
                    atomic_json(file, saved)
                    self.assertRaises(ValueError, summarize_ratings, path / "review", file)
                self.assertEqual(status(jobs, ledger)["stop"], len(jobs))


if __name__ == "__main__":
    unittest.main(verbosity=2)
