"""Local inputs and invariants. No provider access."""

import os
import sys
from pathlib import Path

os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["HF_HUB_OFFLINE"] = "1"
HERE = Path(__file__).resolve().parents[1]
OUT = HERE / "results"
PUB = HERE / "deliverables"
ROOT = HERE.parents[1]
for folder in [
    ROOT,
    ROOT / "analysis/cross_40/source",
    ROOT / "analysis/pilot_05/source",
    ROOT / "source",
]:
    sys.path.insert(0, str(folder))

from project import file_sha, require, MODELS, SEEDS, SPECS, selected
from project import Archive as Archive, DOMAINS as DOMAINS
from writing import STYLES as STYLES
from workflow import read_json, digest as digest, atomic_json as atomic_json
import numpy as np

EXP = ROOT / "experiments"
CROSS = EXP / "cross/n40"
EMPTY = EXP / "empty/n40"
OLD = EXP / "style/n05"
V2 = EXP / "style_v2/n05"
FOLDERS = {"with": CROSS, "empty": EMPTY, "old": OLD, "first": V2 / "first", "final": V2 / "final"}
CODES = ("Q", "DS")
FIELDS = ("domain", "model", "task_id", "seed", "source")
STAGES = ("old", "first", "final")
REPS = 10000
SEED = 20261127


def frozen():
    for p, h in (
        # Delivery copy omits one unused administrative line. Original SHA-256:
        # eeb630f170771a55d57ccb7961baf9278c2447e3f483042cb7b3e1294c88db4b
        (HERE / "PLAN_ZH.md", "63c6378ba6096b28315f00af9110feffaba7063cacaa1c1285b815d6ea370623"),
        (EMPTY / "plan.json", "ab95f7c2cc80bd54391bf7371b3631e3a7e7d716634a454fa2a184ceac4f7191"),
        (V2 / "plan.json", "6cb93e3706477a966f47fbea7be49cb8fa750d56490cb061cc4e829c2464018d"),
        (
            CROSS / "results/scored.json",
            "2e72e0507894c52ae3ae4fb9fd6c9a95a514b2702830daba4a90acb54b6f1832",
        ),
        (
            OLD / "results/scored.json",
            "98ef03b79ee037e968bb3cb7b46acd8813dad82a508ff9672bf5f6145ebf7d3d",
        ),
    ):
        require(file_sha(p) == h, "Check frozen input " + str(p))


def source(r):
    return tuple(r[k] for k in FIELDS)


def index(rows):
    by = {(*source(r), r["variant"]): r for r in rows}
    require(len(by) == len(rows), "Duplicate output")
    return by


def parents(ds, style=False):
    return [
        (ds, m, q, s, c)
        for q in selected(5 if style else 40)[ds]
        for m in MODELS
        for s in SEEDS
        for c in (("D", "M") if style else ("D",))
    ]


def exact(a, b):
    np.testing.assert_allclose(a, b, atol=1e-12, rtol=0)


def interval(samples):
    return dict(estimate=float(samples[0]), ci95=np.quantile(samples[1:], [0.025, 0.975]).tolist())


def samples(n, rng):
    """Integer question and person multiplicities. First row is empirical."""
    q = rng.integers(0, n, (REPS, n))
    others = rng.integers(n, 100, (REPS, 100 - n))
    c = np.zeros((REPS + 1, 100), dtype=np.int32)
    c[0] = 1
    for col in np.column_stack([q, others]).T:
        c[1 + np.arange(REPS), col] += 1
    return c[:, :n].astype(float), c.astype(float) / 100


def population(a, ds, n, name):
    people = a.people(ds)
    ids = selected(n)[ds]
    order = ids + [q for q in people if q not in ids]
    sp = SPECS[name]
    t = sp["operating_points"][ds]
    h = np.asarray([people[q]["scores"][name] * sp["sign"] for q in order])
    require(len(h) == 100 and int(sum(h > t["threshold"])) == t["test_fp"], "Human pool mismatch")
    return h, t


def scores(rows, name):
    return np.array([r["scores"][name] * SPECS[name]["sign"] for r in rows])


def statistic(x, h, cut, draw, weights=None, omit=None):
    """Mean ranks and misses across the selected drafts, resampling whole questions.

    Input is a vector ordered question, source, seed, arm. The denominator varies
    across bootstrap samples if only some drafts received advice.
    """
    q, H = draw
    n = q.shape[1]
    mask = np.ones_like(x) if weights is None else np.asarray(weights, dtype=float)
    if omit is not None:
        mask = mask.copy()
        mask.reshape(n, -1)[omit] = 0
    w = mask.reshape(n, -1)
    size = q @ w.sum(axis=1)
    require(np.all(size > 0), "No eligible drafts in resample")
    hits = (x[:, None] > h) + 0.5 * (x[:, None] == h)
    summed = (hits * mask[:, None]).reshape(n, -1, 100).sum(axis=1)
    auc = np.einsum("ij,ij->i", q @ summed, H) / size
    fn = (q @ ((x <= cut) * mask).reshape(n, -1).sum(axis=1)) / size
    return np.column_stack([auc, fn])


def report(values):
    return {label: interval(values[:, i]) for i, label in enumerate(("auroc", "fnr"))}


def simultaneous(family):
    require(len(family) == 12, "Bad primary family size")
    se = np.array([np.std(v[1:], ddof=1) for rec, v in family])
    require(np.all(se > 0), "Constant primary contrast")
    t = np.stack([(v[1:] - v[0]) / s for (r, v), s in zip(family, se)], axis=1)
    critical = float(np.quantile(np.max(abs(t), axis=1), 0.95))
    for (r, v), s in zip(family, se):
        r["simultaneous95"] = [v[0] - critical * s, v[0] + critical * s]
    return critical


def flips(left, right, cut):
    x, y = left <= cut, right <= cut
    return dict(
        n=int(x.size),
        left=int(x.sum()),
        right=int(y.sum()),
        only_left=int(sum(x & ~y)),
        only_right=int(sum(~x & y)),
    )


def prior():
    for p in ("pilot_05", "cross_40"):
        files = read_json(ROOT / f"analysis/{p}/results/validation.json")["sha256"]
        changed = [k for k, h in files.items() if file_sha(ROOT / k) != h]
        require(
            set(changed)
            <= {
                "experiments/style_v2/README.md",
                "README.md",
                "WORKSPACE_PATHS.md",
                "RUNBOOK_ZH.md",
                "verification/REPORT_ZH.md",
            },
            str(changed),
        )
        print(p, len(files), "prior files, updates", changed)
