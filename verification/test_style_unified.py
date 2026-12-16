"""No API calls. Synthetic tests also run from the public source-only checkout."""

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import v32
import style
import style_batch
from execution import Ledger, collect
from project import Archive, MODELS
from workflow import digest, read_json
from writing import Roles, flow

SOURCE = "You should record about 72 kg in the log if the reading is stable."
EDIT = SOURCE.replace("record", "write")


class StyleInterface(unittest.TestCase):
    def test_default_and_explicit_cli(self):
        for op in ("plan", "status", "quality", "evaluate", "ratings", "run"):
            args = [op, "--route", "style"]
            if op == "run":
                args += ["--live", "--max-calls", "2"]
            if op == "ratings":
                args += ["--file", "sample.json"]
                self.assertEqual(v32.cli(args).selection, "final")
            self.assertEqual(v32.cli(args).protocol, "controlled")
            self.assertEqual(v32.cli(args + ["--protocol", "basic"]).protocol, "basic")
        self.assertEqual(
            v32.cli(["flow", "--live", "--max-calls", "3", "--style", "plain"]).protocol, "controlled"
        )
        self.assertEqual(v32.cli(["status"]).route, "both")
        legacy = v32.cli(["status"], legacy=True)
        self.assertEqual((legacy.route, legacy.n, legacy.protocol), ("style", 5, "controlled"))

    def test_invalid_combinations_fail_before_generation(self):
        with redirect_stderr(io.StringIO()):
            for args in (
                ["run", "--route", "style"],
                ["run", "--live"],
                ["status", "--route", "cross", "--protocol", "basic"],
                ["flow", "--protocol", "basic", "--live", "--max-calls", "3"],
                [
                    "ratings",
                    "--file",
                    "x",
                    "--route",
                    "style",
                    "--protocol",
                    "basic",
                    "--selection",
                    "first",
                ],
            ):
                with self.assertRaises(SystemExit):
                    v32.cli(args)
        with self.assertRaises(ValueError):
            flow("?", 1729, Roles(), self.fail, protocol="typo", style="formal")

    def test_request_drift_is_blocked_before_send(self):
        for protocol in style.PROTOCOLS:
            with self.assertRaisesRegex(ValueError, "Changed first request"):
                style.rewrite(
                    SOURCE,
                    "formal",
                    1729,
                    "sample",
                    self.fail,
                    protocol=protocol,
                    expected_first="changed",
                )

    def test_single_pass_and_unresolved(self):
        for variant in style.STYLES:
            for reply, count in ((EDIT, 1), (SOURCE, 2)):
                sent = []

                def send(payload, slot):
                    sent.append(slot)
                    return dict(text=reply, finish="stop")

                result = style.rewrite(SOURCE, variant, 1729, "sample", send)
                self.assertEqual(len(sent), count)
                self.assertEqual(len(set(sent)), count)
                self.assertEqual(result["unresolved"], count == 2)
                self.assertEqual(result["selected"], "repair" if count == 2 else "first")

    def test_full_chain_preserves_custom_styler_and_selection(self):
        roles = Roles(writer="author", reviewer="critic", reviser="editor", styler="stylist")
        replies = iter(
            [
                ("draft", "stop"),
                ('{"issues":[]}', "stop"),
                (SOURCE, "stop"),
                (SOURCE, "length"),
                (EDIT, "stop"),
            ]
        )
        requests = []

        def send(payload):
            requests.append(payload)
            text, finish = next(replies)
            return dict(text=text, finish=finish)

        result = flow("?", 1729, roles, send, arm="M", style="formal")
        self.assertEqual(
            [r["model"] for r in requests], ["author", "critic", "editor", "stylist", "stylist"]
        )
        self.assertEqual([digest(r) for r in requests], [s["request_sha256"] for s in result["stages"]])
        data = json.loads(requests[-1]["messages"][1]["content"])
        self.assertEqual((data["source_text"], data["prior_attempt"]), (SOURCE, SOURCE))
        self.assertIn("incomplete", data["failed_checks"])
        self.assertEqual(
            (result["protocol"], result["selected"], result["final_text"]),
            ("controlled", "repair", EDIT),
        )
        self.assertFalse(result["unresolved"])

    def test_basic_and_no_style(self):
        sent = []

        def send(payload):
            sent.append(payload)
            return dict(text=SOURCE, finish="stop")

        flow("?", 1729, Roles(), send)
        self.assertEqual(len(sent), 1)
        result = flow("?", 1729, Roles(), send, style="neutral", protocol="basic")
        self.assertEqual(len(sent), 3)
        self.assertIsNone(result["unresolved"])
        self.assertEqual(
            set(json.loads(sent[-1]["messages"][1]["content"])),
            {"source_text", "min_words", "max_words"},
        )

    def test_controlled_evaluation_and_rating_routes(self):
        directory = Path("controlled")
        rows = dict(first=["first draft"], final=["selected draft"])
        args = v32.cli(["evaluate", "--route", "style", "--forms", "--device", "cpu"])
        with (
            patch.object(style_batch, "process", return_value=rows) as collect_rows,
            patch.object(style_batch, "export", return_value={}) as export,
            redirect_stdout(io.StringIO()),
        ):
            v32.controlled_command(None, args, directory, {}, None)
            collect_rows.assert_called_once_with(None, {}, None, "collect", directory)
            self.assertEqual([call.args[3] for call in export.call_args_list], ["first", "final"])
            for call in export.call_args_list:
                self.assertEqual(call.kwargs, dict(device="cpu", forms=True))
        for label in ("first", "final"):
            args = v32.cli(["ratings", "--route", "style", "--selection", label, "--file", "r.json"])
            with (
                patch.object(
                    v32, "summarize_ratings", return_value=dict(mode="single", groups=[])
                ) as ratings,
                redirect_stdout(io.StringIO()),
            ):
                v32.controlled_command(None, args, directory, {}, None)
                ratings.assert_called_once_with(directory / label / "review", Path("r.json"))

    def test_shared_call_budget_and_resume(self):
        class Simulated:
            def send(self, request, context):
                return dict(
                    model=request["model"],
                    choices=[dict(message=dict(content=SOURCE), finish_reason="stop")],
                    usage=dict(prompt_tokens=1, completion_tokens=1),
                )

        payload = style.request(SOURCE, "formal", 1729)
        job = dict(id="controlled", variant="formal", seed=1729, first_sha256=digest(payload))
        record = dict(jobs=[job], first_calls=1, max_total_calls=2)
        rev = dict(
            id="cross",
            domain="ASQA",
            task_id="1",
            model=MODELS[0],
            seed=1729,
            route="cross",
            payload=payload,
            request_sha256=digest(payload),
        )
        with TemporaryDirectory(dir=ROOT / "verification") as tmp, redirect_stdout(io.StringIO()):
            root = Path(tmp)

            def prepare(a, route, n, protocol):
                if route == "cross":
                    return root, [rev], dict(route="cross")
                return root, [job], record

            def client(folder, limit, retry=False):
                return Ledger(root / folder.name, limit, Simulated(), retry)

            def run(cap):
                args = v32.cli(["run", "--route", "both", "--live", "--max-calls", str(cap)])
                v32.process(None, args)

            with (
                patch.object(v32, "Ledger", client),
                patch.object(v32, "prepare", prepare),
                patch.object(style_batch, "source_for", return_value=dict(text=SOURCE)),
            ):
                with self.assertRaisesRegex(ValueError, "max-calls"):
                    run(4)
                self.assertEqual(list(root.iterdir()), [])
                with self.assertRaisesRegex(ValueError, "cap"):
                    run(2)
                self.assertEqual(len(list(root.rglob("response.json"))), 2)
                run(1)
                self.assertEqual(len(list(root.rglob("response.json"))), 3)
                self.assertEqual(read_json(root / "results/steps.json")["summary"]["repairs"], 1)


@unittest.skipUnless(
    (ROOT / "reference/frozen.json").is_file(), "requires the local experiment archive"
)
class ArchivedStyle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = Archive()

    def test_historical_requests_and_receipts(self):
        folder, basic, _ = v32.prepare(self.archive, "style", 5, "basic")
        self.assertEqual(
            digest(read_json(folder / "plan.json")),
            "92859c4486a461b4d4a726f03a611b707103e940f5b1647329cfa1f1bfb6c0d8",
        )
        rows = collect(basic, Ledger(ROOT / "local/experiments"))
        saved = {r["id"]: r for r in read_json(folder / "results/scored.json")}
        self.assertEqual(len(rows), 240)
        for row in rows:
            self.assertTrue(row.items() <= saved[row["id"]].items())
        controlled, jobs, manifest = v32.prepare(self.archive, "style", 5)
        self.assertEqual(digest(manifest), style_batch.PILOT_DIGEST)

        def keys(items):
            return {
                tuple(
                    r[k]
                    for k in (
                        "domain",
                        "task_id",
                        "model",
                        "seed",
                        "source",
                        "variant",
                        "source_sha256",
                    )
                )
                for r in items
            }

        self.assertEqual(keys(basic), keys(jobs))
        with TemporaryDirectory(dir=ROOT / "verification") as tmp:
            results = style_batch.process(
                self.archive, manifest, Ledger(style_batch.LOCAL), "collect", Path(tmp)
            )
            steps = read_json(Path(tmp) / "results/steps.json")
            self.assertEqual(steps, read_json(controlled / "results/steps.json"))
            self.assertEqual(steps["summary"]["requests"], 329)
            for label, records in results.items():
                expected = {r["id"]: r for r in read_json(controlled / label / "results/scored.json")}
                self.assertEqual(len(records), 240)
                for row in records:
                    self.assertTrue(row.items() <= expected[row["id"]].items())

    def test_new_cohort_and_plan_integrity(self):
        with TemporaryDirectory(dir=ROOT / "verification") as tmp:
            path = Path(tmp)
            plan = style_batch.plan(self.archive, path, n=1)
            self.assertEqual((plan["first_calls"], plan["max_total_calls"]), (48, 96))
            self.assertIn("source/style.py", plan["hashes"])
            plan["jobs"][0]["first_sha256"] = "changed"
            (path / "plan.json").write_text(json.dumps(plan), encoding="utf8")
            with self.assertRaisesRegex(ValueError, "Frozen file differs"):
                style_batch.plan(self.archive, path, n=1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
