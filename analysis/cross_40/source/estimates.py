"""Rebuild paired estimates from ranks and integer bootstrap frequencies.

Includes a family of 12 simultaneous intervals, the two-view contrast, and a
stratified comparison of the original five and subsequent 35 questions.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen import NAMES, group_ids, subset

from itertools import product
import numpy as np
from audit import CROSS, all_effects, ranks, verify_intervals
from project import DESIGN, MODELS, SEEDS, SPECS, require

METRICS = ("auroc", "fnr", "mean_signed_score")
SEED = 20261127
N = 10000
CELLS = tuple(x + ">" + y for x, y in product(NAMES, NAMES))
EFFECTS = {**CROSS, "C - B": [0, -1, 1, 0], "A - D": [1, 0, 0, -1]}
R = "reviser_average"
S = "source_average"
TOL = 1e-12


def exact(left, right):
    np.testing.assert_allclose(left, right, rtol=0, atol=TOL)


def frequencies(*blocks):
    # Entries of each block are already offset to point to their own humans.
    draws = np.hstack(blocks)
    require(draws.shape == (N, 100), "Incorrect human resample")
    counts = np.zeros((N, 100), np.int16)
    for col in draws.T:
        counts[np.arange(N), col] += 1
    return counts


def sample(rng, n):
    machine = rng.integers(0, n, size=(N, n))
    remaining = rng.integers(n, 100, size=(N, 100 - n))
    return machine, frequencies(machine, remaining)


def stats(obs, boot, idx):
    # obs shape [question, seed, metric], boot shape [replicate, metric]
    point = obs[:, :, idx].mean()
    values = boot[:, idx]
    q = obs[:, :, idx].mean(axis=1)
    loo = (q.sum() - q) / (len(q) - 1)
    return dict(
        estimate=float(point),
        ci95=np.quantile(values, [0.025, 0.975]).tolist(),
        seed=obs[:, :, idx].mean(axis=0).tolist(),
        contributions=q.tolist(),
        loomin=float(loo.min()),
        loomax=float(loo.max()),
        same_sign_loo=bool(np.all(np.round(loo, 12) * round(point, 12) > 0)),
        positive_q=int(np.sum(q > TOL)),
        negative_q=int(np.sum(q < -TOL)),
        ties=int(np.sum(abs(q) <= TOL)),
    )


def linear(cells, weights):
    return tuple(
        sum(w * cells[k][index] for k, w in zip(CELLS, weights, strict=True) if w) for index in (0, 1)
    )


def packed(item):
    obs, boot = item
    return np.vstack((obs.mean(axis=(0, 1)), boot))


def measurements(values, human, cut, draw):
    obs, boot = ranks(values, human, cut, draw)
    return np.concatenate((obs, values[..., None]), axis=-1), np.column_stack(
        (boot, values[draw[0]].mean(axis=(1, 2)))
    )


def source_cells(a, rows, d, ids):
    base = {
        (q, s, code + "/" + arm): a.ai[d, m, q, s, arm]
        for q, s, (m, code), arm in product(ids, SEEDS, zip(MODELS, NAMES), ("D", "M"))
    }
    for r in rows:
        if r["domain"] != d:
            continue
        label = NAMES[MODELS.index(r["model"])] + ">" + r["variant"]
        key = r["task_id"], r["seed"], label
        require(key not in base and key[0] in ids, "Unexpected answer")
        base[key] = r
    require(len(base) == len(ids) * 16, "Unbalanced design")
    return base


def signed(base, ids, label, name, short=None):
    def get(q, s):
        row = base[q, s, label]
        return (row if short is None else short[row["id"]])["scores"][name] * SPECS[name]["sign"]

    return np.array([[get(q, s) for s in SEEDS] for q in ids], dtype=float)


def human_values(a, d, ids, name, short=None):
    bank = a.people(d)
    ordered = ids + [q for q in bank if q not in ids]
    require(len(ordered) == len(set(ordered)) == 100, "Bad pool")
    return (
        np.array(
            [(bank[q] if short is None else short[d + "/" + q])["scores"][name] for q in ordered],
            dtype=float,
        )
        * SPECS[name]["sign"]
    )


def paired_diagnostics(cells, base, ids):
    """Advice inclusion is observational, never a randomized treatment."""
    strata = {}
    for label, subset_code in (("all", None), ("Q", "Q"), ("DS", "DS")):
        for flag in ("any", "with", "without"):
            entries = []
            for left, right in (("Q>Q", "Q>DS"), ("DS>Q", "DS>DS")):
                if subset_code and left.split(">")[0] != subset_code:
                    continue
                for i, q in enumerate(ids):
                    for j, s in enumerate(SEEDS):
                        a, b = base[q, s, left], base[q, s, right]
                        require(a["advice_count"] == b["advice_count"], "Unequal advice")
                        if flag != "any" and bool(a["advice_count"]) != (flag == "with"):
                            continue
                        entries.append([cells[left][0][i, j], cells[right][0][i, j]])
            arr = np.array(entries)
            if not len(entries):
                continue
            delta = arr[:, 0, :] - arr[:, 1, :]
            strata[label + "/" + flag] = dict(
                pairs=len(entries),
                auroc=float(delta[:, 0].mean()),
                fnr=float(delta[:, 1].mean()),
                q_only_missed=int(np.sum(delta[:, 1] > 0)),
                ds_only_missed=int(np.sum(delta[:, 1] < 0)),
                q_misses=int(arr[:, 0, 1].sum()),
                ds_misses=int(arr[:, 1, 1].sum()),
            )
    return strata


def verify_full(stats_ref, d, name, cells, fast, prior):
    """Compare every base, within-domain, detector and between-domain interval."""
    ref = stats_ref["detectors"][name]
    group = ref["domains"][d]
    total = 0
    for k, x in cells.items():
        values = packed(x)
        expected = group["cells"][k]
        require(
            expected["n"] == x[0].shape[0] * 2 and expected["misses"] == int(x[0][:, :, 1].sum()),
            "FNR count",
        )
        total += verify_intervals({t: expected[t] for t in METRICS}, values)
    coeff = dict(all_effects("cross"))
    require(coeff.keys() == group["effects"].keys(), "Missing contrast")
    for k, weights in coeff.items():
        values = sum(w * packed(cells[label]) for label, w in weights.items())
        total += verify_intervals(group["effects"][k], values)
        if name == "fast_gpt2":
            fast[k] = values[:, :2]
        elif name == "desklib":
            total += verify_intervals(
                stats_ref["desklib_minus_fast_gpt2"][d][k], values[:, :2] - fast[k]
            )
        if d == "ASQA":
            prior[name, k] = values
        else:
            total += verify_intervals(ref["LFRQA_minus_ASQA"][k], values - prior[name, k])
    return total


def cohort(a, scored, ref, group, banks):
    require(
        DESIGN["bootstrap_seed"] == SEED and DESIGN["bootstrap_replicates"] == N, "Changed protocol"
    )
    rng = np.random.default_rng(SEED)
    chosen = subset(scored, group)
    questions = group_ids(group)
    require(questions == ref["questions"], "Wrong cohort in reference")
    people64, score64 = banks
    results = {}
    checks = 0
    prior = {}
    family = []
    for d, ids in questions.items():
        base = source_cells(a, chosen, d, ids)
        draw = sample(rng, len(ids))
        results[d] = {}
        fast = {}
        for name in sorted(SPECS, key=lambda n: n != "fast_gpt2"):
            spec = SPECS[name]
            point = spec["operating_points"][d]
            cut = point["threshold"]
            h = human_values(a, d, ids, name)
            h64 = human_values(a, d, ids, name, people64)
            require(int((h > cut).sum()) == point["test_fp"], "Human FPR drift")
            group_ref = ref["detectors"][name]["domains"][d]
            require(
                group_ref["threshold"] == cut and group_ref["human_fpr"] == (h > cut).mean(),
                "Operating point drift",
            )
            cells = {
                k: measurements(signed(base, ids, k, name), h, cut, draw) for k in group_ref["cells"]
            }
            checks += verify_full(ref, d, name, cells, fast, prior)
            effects = {}
            for key, weights in EFFECTS.items():
                obs, boot = linear(cells, weights)
                effects[key] = {metric: stats(obs, boot, idx) for idx, metric in enumerate(METRICS)}
            # The short view is AUROC-only. Never evaluate frozen thresholds on the short scores.
            narrow = {k: ranks(signed(base, ids, k, name, score64), h64, np.nan, draw) for k in CELLS}
            small = linear(narrow, EFFECTS[R])
            main = linear(cells, EFFECTS[R])
            diff = tuple(x[..., :1] - y[..., :1] for x, y in zip(small, main))
            paired = paired_diagnostics(cells, base, ids)
            for metric in ("auroc", "fnr"):
                exact(paired["all/any"][metric], effects[R][metric]["estimate"])
            if group == "rest":
                family.append((effects[R]["auroc"], main[1][:, 0]))
            results[d][name] = dict(
                effects=effects,
                short=stats(*small, 0),
                difference=stats(*diff, 0),
                pairs=paired,
                threshold=cut,
                human_fp=point["test_fp"],
                cells={k: group_ref["cells"][k] for k in CELLS},
            )
    require(checks == 1158, "Did not verify every interval")
    summary = dict(verified_intervals=checks, ids=questions, domains=results)
    if family:
        require(len(family) == 12, "Expected 12 primary estimates")
        std = np.array([x.std(ddof=1) for _, x in family])
        require(np.all(std > 0), "Constant resampled AUROC contrast")
        standardized = np.column_stack(
            [(v - row["estimate"]) / err for (row, v), err in zip(family, std)]
        )
        critical = float(np.quantile(abs(standardized).max(axis=1), 0.95))
        summary["simultaneous_critical"] = critical
        for (row, values), err in zip(family, std):
            row["simultaneous95"] = [float(row["estimate"] + w * critical * err) for w in (-1, 1)]
    return summary


def compare_cohorts(a, scored, summary):
    """35 minus 5. Reuse the same 100 sampled human rows for both machine groups."""
    rng = np.random.default_rng(SEED)
    result = {}
    for d, ids in group_ids("all").items():
        src = source_cells(a, scored, d, ids)
        p = rng.integers(0, 5, size=(N, 5))
        b = rng.integers(0, 35, size=(N, 35))
        others = rng.integers(40, 100, size=(N, 60))
        counts = frequencies(p, b + 5, others)
        result[d] = {}
        for name, spec in SPECS.items():
            h = human_values(a, d, ids, name)
            t = spec["operating_points"][d]["threshold"]
            pair = []
            for keys, pick in [(ids[:5], p), (ids[5:], b)]:
                cells = {k: ranks(signed(src, keys, k, name), h, t, (pick, counts)) for k in CELLS}
                pair.append(packed(linear(cells, EFFECTS[R])))
            change = pair[1] - pair[0]
            result[d][name] = {}
            for idx, m in enumerate(METRICS[:2]):
                pilot, rest, pooled = [
                    summary[g]["domains"][d][name]["effects"][R][m]["estimate"]
                    for g in ("pilot", "rest", "all")
                ]
                exact(change[0, idx], rest - pilot)
                exact(pooled, (5 * pilot + 35 * rest) / 40)
                result[d][name][m] = dict(
                    estimate=float(change[0, idx]),
                    ci95=np.quantile(change[1:, idx], [0.025, 0.975]).tolist(),
                )
    return result
