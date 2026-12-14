"""Offline mathematical checks with known controls."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import unittest
from common import (
    Archive,
    CROSS,
    OLD,
    read_json,
    index,
    exact,
    samples,
    statistic,
    flips,
    REPS,
    SEED,
    np,
    SPECS,
    DOMAINS,
)
from paired import feedback, style
from unittest.mock import patch


class Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = Archive()
        cls.cross = index(read_json(CROSS / "results/scored.json"))
        cls.old = index(read_json(OLD / "results/scored.json"))

    def test_ties(self):
        h = np.array([0.0] * 50 + [2.0] * 50)
        x = np.array([0.0, 1.0, 2.0, 3.0])
        w = (np.ones((1, 2)), np.ones((1, 100)) * 0.01)
        exact(statistic(x, h, 1, w), [[0.625, 0.5]])
        exact(statistic(x, h, 1, w, [1, 0, 1, 0]), [[0.5, 0.5]])
        with self.assertRaises(ValueError):
            statistic(x, h, 1, w, [0, 0, 0, 0])

    def test_ratio(self):
        h = np.arange(100)
        q, H = samples(5, np.random.default_rng(SEED))
        x = np.arange(20) * 5.0
        mask = np.arange(20) % 3 != 0
        out = statistic(x, h, 25, (q, H), mask)
        for j in (0, 1, 5, 161, REPS):
            people = np.repeat(h, np.rint(100 * H[j]).astype(int))
            ai = np.repeat(x, np.repeat(q[j], 4).astype(int) * mask)
            exact(
                out[j],
                [np.mean((ai[:, None] > people) + 0.5 * (ai[:, None] == people)), np.mean(ai <= 25)],
            )

    def test_reuse(self):
        items = self.cross
        empty = dict(items)
        key = next(k for k, r in empty.items() if not r["advice_count"])
        empty[key] = dict(items[key], scores={n: 42 for n in SPECS})
        with self.assertRaises(AssertionError):
            feedback(self.a, {"with": items, "empty": empty})

    def test_null(self):
        with patch("paired.simultaneous", return_value=None):
            data = feedback(self.a, {"with": self.cross, "empty": self.cross})
        for d in DOMAINS:
            for cell in data["domains"][d]["detectors"].values():
                for k in ("active", "all", "active_Q", "active_DS", "active_interaction"):
                    for val in cell["results"][k].values():
                        exact([*val["ci95"], val["estimate"]], 0)

    def test_changes(self):
        data = style(self.a, dict.fromkeys(("old", "first", "final"), self.old))
        for ds in data["domains"].values():
            for cell in ds.values():
                for k, v in cell["results"].items():
                    if "-" in k:
                        for y in v.values():
                            exact([*y["ci95"], y["estimate"]], 0)

    def test_directions(self):
        self.assertEqual(
            flips(np.array([0.0, 1.0, 2.0]), np.array([2.0, 2.0, 1.0]), 1),
            dict(n=3, left=2, right=1, only_left=2, only_right=1),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
