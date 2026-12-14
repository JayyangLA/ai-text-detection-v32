"""Offline regression tests with historical answers. Never writes production scores."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen import CUT, GROUPS, OUT, REPORTS, checked_jobs, group_ids, subset

import numpy as np
from estimates import R, S, cohort, compare_cohorts, linear, EFFECTS, CELLS
from project import DOMAINS, SPECS, Archive
from statistics_v32 import analyze
from workflow import read_json


class ExtensionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = a = Archive()
        cls.jobs = checked_jobs(a)
        cls.rows = []
        for job in cls.jobs:
            # Assign historical M from the target generator to both source arms.
            # The constructed source effect and interaction must vanish exactly.
            row = a.ai[job["domain"], job["target_model"], job["task_id"], job["seed"], "M"]
            cls.rows.append(
                dict(job, text=row["text"], text_sha256=row["text_sha256"], scores=row["scores"])
            )
        by_h = {d + "/" + q: r for d in DOMAINS for q, r in a.people(d).items()}
        by_m = {r["id"]: r for r in cls.rows}
        cls.banks = by_h, by_m

    def test_cohorts(self):
        for d in DOMAINS:
            self.assertEqual(group_ids("pilot")[d] + group_ids("rest")[d], group_ids("all")[d])
            self.assertFalse(set(group_ids("pilot")[d]) & set(group_ids("rest")[d]))
        self.assertEqual(self.a.ids["ASQA"].index(CUT), 34)
        self.assertEqual([len(subset(self.jobs, g)) for g in GROUPS], [80, 560, 640])
        self.assertEqual(read_json(OUT / "cohorts.json")["cohorts"]["rest"]["advice_pairs"], 112)

    def test_no_missing_or_duplicate(self):
        with self.assertRaises(ValueError):
            subset(self.rows[:-1], "all")
        with self.assertRaises(ValueError):
            subset(self.rows[:-1] + [self.rows[0]], "all")
        with self.assertRaises(ValueError):
            analyze(self.a, "cross", 35, subset(self.rows, "rest"), reps=2)
        for start in (-1, 6, True):
            with self.assertRaises(ValueError):
                analyze(self.a, "cross", 35, [], reps=2, start=start)

    def test_contrast_algebra(self):
        x = dict(zip(CELLS, [(0.9, 0.9), (0.2, 0.2), (0.7, 0.7), (0.4, 0.4)]))
        for k, value in {R: 0.5, S: 0, "interaction": 0.4, "C - B": 0.5, "A - D": 0.5}.items():
            self.assertAlmostEqual(linear(x, EFFECTS[k])[0], value)

    def test_frozen_pilot(self):
        path = REPORTS["pilot"] / "results"
        records = read_json(path / "scored.json")
        people, _ = self.banks
        result = cohort(
            self.a,
            records,
            read_json(path / "metrics.json"),
            "pilot",
            (people, {r["id"]: r for r in records}),
        )
        self.assertEqual(result["verified_intervals"], 1158)
        self.assertAlmostEqual(
            result["domains"]["ASQA"]["desklib"]["effects"][R]["auroc"]["estimate"], 0.266
        )

    def test_all_groups(self):
        summary = {}
        for group, (i, j) in GROUPS.items():
            report = analyze(self.a, "cross", j - i, subset(self.rows, group), start=i)
            self.assertEqual(report["questions"], group_ids(group))
            data = cohort(self.a, self.rows, report, group, self.banks)
            summary[group] = data
            for d in DOMAINS:
                for name in SPECS:
                    cell = data["domains"][d][name]
                    np.testing.assert_allclose(cell["difference"]["ci95"], [0, 0], atol=1e-12)
                    for key in (S, "interaction"):
                        for m in ("auroc", "fnr", "mean_signed_score"):
                            np.testing.assert_allclose(
                                cell["effects"][key][m]["ci95"], [0, 0], atol=1e-12
                            )
                    for m in ("auroc", "fnr"):
                        self.assertAlmostEqual(
                            cell["effects"][R][m]["estimate"],
                            report["detectors"][name]["domains"][d]["cells"]["Q/M"][m]["estimate"]
                            - report["detectors"][name]["domains"][d]["cells"]["DS/M"][m]["estimate"],
                        )
                    self.assertEqual("simultaneous95" in cell["effects"][R]["auroc"], group == "rest")
                    self.assertEqual(cell["pairs"]["all/any"]["pairs"], 4 * (j - i))
        comparison = compare_cohorts(self.a, self.rows, summary)
        self.assertEqual(len(comparison["ASQA"]), 6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
