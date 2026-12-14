"""Signed primary scores, fixed domain thresholds, synchronized question bootstrap."""

from itertools import product

import numpy as np
from project import (
    ARMS,
    DESIGN,
    DOMAINS,
    MODELS,
    REFERENCE,
    SEEDS,
    SPECS,
    require,
    selected,
)
from workflow import digest, read_json
from writing import STYLES

CODES = ("Q", "DS")
METRICS = ("auroc", "fnr", "mean_signed_score")


def resample(q, reps, rng):
    """Matched human and both seeds travel with a question. Resample other humans separately."""
    picked = rng.integers(0, q, (reps, q))
    others = rng.integers(q, 100, (reps, 100 - q))
    h = np.zeros((reps + 1, 100))
    h[0, :] = 1
    np.add.at(h, (np.arange(1, reps + 1)[:, None], np.column_stack([picked, others])), 1)
    return h[:, :q] / q, h / 100


def measure(values, people, threshold, weights):
    """Row 0 is the empirical point, followed by paired resamples."""
    require(np.isfinite(values).all() and np.isfinite(people).all(), "Nonfinite detector score")
    q, h = weights
    v = values[..., None]
    wins = ((v > people) + 0.5 * (v == people)).mean(axis=1)
    fn = (values <= threshold).mean(axis=1)
    return np.column_stack((((q @ wins) * h).sum(axis=1), q @ fn, q @ values.mean(axis=1)))


def summarize(samples, metrics=METRICS):
    lo, hi = np.quantile(samples[1:], [0.025, 0.975], axis=0)
    return {
        k: dict(estimate=float(v), ci95=[float(a), float(b)])
        for k, v, a, b in zip(metrics, samples[0], lo, hi)
    }


def index_records(archive, records, route, ids):
    bank = {}
    arms = ARMS if route == "baseline" else ("D", "M")
    for d, questions in ids.items():
        for q, seed, (code, m), arm in product(questions, SEEDS, zip(CODES, MODELS), arms):
            row = archive.ai[d, m, q, seed, arm]
            bank[d, q, seed, code + "/" + arm] = row
    for row in records:
        d, m, q, s, src, variant = [
            row[k] for k in ("domain", "model", "task_id", "seed", "source", "variant")
        ]
        code = CODES[MODELS.index(m)]
        require((d, q, s, code + "/" + src) in bank, "Record outside selected cohort or source")
        src_row = bank[d, q, s, code + "/" + src]
        require(
            row["route"] == route
            and row["source_sha256"] == src_row["text_sha256"]
            and digest(row["text"].encode()) == row["text_sha256"]
            and set(row["scores"]) == set(SPECS),
            "Incompatible result",
        )
        label = code + "/" + src + "/" + variant if route == "style" else code + ">" + variant
        key = d, q, s, label
        require(key not in bank, f"Duplicate result {key}")
        bank[key] = row
    labels = sorted({k[-1] for k in bank})
    expected = {code + "/" + arm for code, arm in product(CODES, arms)}
    if route == "style":
        expected |= {f"{c}/{a}/{s}" for c, a, s in product(CODES, arms, STYLES)}
    elif route in ("cross", "empty"):
        expected |= {c + ">" + t for c, t in product(CODES, CODES)}
    require(
        set(labels) == expected and len(bank) == len(labels) * len(SEEDS) * sum(map(len, ids.values())),
        "Incomplete factorial design. Paired estimates require all assignments.",
    )
    return labels, bank


def contrasts(x, route):
    """Every contrast uses left minus right, including FNR."""
    result = {}
    if route == "baseline":
        for c in CODES:
            for a in ("S", "R", "M"):
                result[f"{c} | {a} - D"] = x[c + "/" + a] - x[c + "/D"]
        for a in ARMS:
            result[f"{a} | Q - DS"] = x["Q/" + a] - x["DS/" + a]
        result["generator_gap_M_minus_D"] = result["M | Q - DS"] - result["D | Q - DS"]
    elif route in ("cross", "empty"):
        a, b, c, d = [x[u + ">" + v] for u, v in product(CODES, CODES)]
        result.update(
            reviser_given_Q=a - b,
            reviser_given_DS=c - d,
            source_given_Q=a - c,
            source_given_DS=b - d,
            reviser_average=((a - b) + (c - d)) / 2,
            source_average=((a - c) + (b - d)) / 2,
            interaction=(a - b) - (c - d),
        )
        for u, v in product(CODES, CODES):
            result[f"{u}>{v} - draft"] = x[u + ">" + v] - x[u + "/D"]
            result[f"{u}>{v} - archived M"] = x[u + ">" + v] - x[u + "/M"]
    elif route == "style":
        for c in CODES:
            for arm in ("D", "M"):
                prefix = c + "/" + arm
                source = x[prefix]
                neutral, formal, plain = [x[prefix + "/" + s] for s in STYLES]
                for name, samples in [
                    ("neutral - original", neutral - source),
                    ("formal - neutral", formal - neutral),
                    ("plain - neutral", plain - neutral),
                    ("formal - plain", formal - plain),
                    ("formal - original", formal - source),
                    ("plain - original", plain - source),
                ]:
                    result[prefix + " | " + name] = samples
            gap = x[c + "/D"] - x[c + "/M"]
            result[c + " | D - M | original"] = gap
            for s in STYLES:
                changed = x[f"{c}/D/{s}"] - x[f"{c}/M/{s}"]
                result[f"{c} | D - M | {s}"] = changed
                result[f"{c} | gap_change_{s}"] = changed - gap
                if s != "neutral":
                    result[f"{c} | gap_vs_neutral_{s}"] = changed - result[c + " | D - M | neutral"]
        for arm in ("D", "M"):
            for s in STYLES:
                delta = (x[f"Q/{arm}/{s}"] - x[f"DS/{arm}/{s}"]) - (x[f"Q/{arm}"] - x[f"DS/{arm}"])
                result[f"{arm} | generator_gap_change_{s}"] = delta
    return result


def analyze(archive, route, n, records=(), reps=None, *, start=0):
    """Select n consecutive questions per domain. The offset is zero-based."""
    require(type(start) is int and start >= 0 and n > 0 and start + n <= 40, "Invalid cohort")
    ids = {d: questions[start:] for d, questions in selected(start + n).items()}
    require(all(len(qs) == n for qs in ids.values()), "Incomplete cohort slice")
    reps = reps or DESIGN["bootstrap_replicates"]
    rng = np.random.default_rng(DESIGN["bootstrap_seed"])
    weights = {d: resample(n, reps, rng) for d in DOMAINS}
    labels, bank = index_records(archive, records, route, ids)
    result = dict(
        route=route,
        questions=ids,
        seeds=SEEDS,
        replicates=reps,
        seed=DESIGN["bootstrap_seed"],
        convention="left minus right in native units; positive AUROC = more separable, positive FNR = more missed",
        interval="paired by question, percentile 95%, unadjusted",
        detectors={},
    )
    if start:
        result["first_question_number"] = start + 1
    pair = {}
    for name in sorted(SPECS, key=lambda key: key != "fast_gpt2"):
        spec = SPECS[name]
        sign = spec["sign"]
        domains = {}
        prior = None
        for d, selected_ids in ids.items():
            op = spec["operating_points"][d]
            t = op["threshold"]
            pool = archive.people(d)
            people = np.array(
                [
                    pool[q]["scores"][name] * sign
                    for q in selected_ids + [q for q in pool if q not in selected_ids]
                ]
            )
            cal = sorted(r["scores"][name] * sign for r in archive.people(d, "calibration").values())
            require(
                cal[95] == t
                and sum(x > t for x in cal) == op["calibration_fp"]
                and int((people > t).sum()) == op["test_fp"],
                "Frozen operating point drift",
            )
            by_label, cells = {}, {}
            for label in labels:
                values = np.array(
                    [[bank[d, q, s, label]["scores"][name] * sign for s in SEEDS] for q in selected_ids]
                )
                draws = measure(values, people, t, weights[d])
                by_label[label] = draws
                cells[label] = dict(n=values.size, misses=int((values <= t).sum()), **summarize(draws))
            changes = contrasts(by_label, route)
            domains[d] = dict(
                threshold=t,
                human_fpr=float((people > t).mean()),
                cells=cells,
                effects={k: summarize(x) for k, x in changes.items()},
            )
            if name in ("desklib", "fast_gpt2"):
                if name == "fast_gpt2":
                    pair[d] = {k: x[:, :2].copy() for k, x in changes.items()}
                else:
                    require(d in pair, "Unexpected detector order")
                    pair[d] = {
                        k: summarize(x[:, :2] - pair[d][k], METRICS[:2]) for k, x in changes.items()
                    }
            if prior is not None:
                between = {k: summarize(x - prior[k]) for k, x in changes.items()}
            prior = changes
        result["detectors"][name] = dict(sign=sign, domains=domains, LFRQA_minus_ASQA=between)
    result["desklib_minus_fast_gpt2"] = pair
    return result


def verify_baseline(stats):
    """Match v3 points AND paired intervals; historical AUROC-drop direction is reversed."""
    metrics = read_json(REFERENCE / "metrics.json")
    factors = read_json(REFERENCE / "factor_effects.json")["results"]
    count, paired = 0, 0
    for name, table in stats["detectors"].items():
        for domain, group in table["domains"].items():
            for (code, model), arm in product(zip(CODES, MODELS), ARMS):
                old = metrics[name][domain + "/" + model][arm]
                cell = group["cells"][code + "/" + arm]
                require(cell["n"] == old["n"] and cell["misses"] == old["misses"], "Error count drift")
                np.testing.assert_allclose(
                    [cell[m]["estimate"] for m in METRICS[:2]],
                    [old[m] for m in METRICS[:2]],
                    rtol=0,
                    atol=1e-12,
                )
                count += 1
                if arm != "D":
                    key = "versus_qwen_direct" if code == "Q" else "versus_deepseek_direct"
                    effect = group["effects"][f"{code} | {arm} - D"]
                    old = factors[name]["within_domain"][domain][key][arm]
                    for field, target, sign in [
                        ("auroc", "auroc_drop", -1),
                        ("fnr", "fnr_increase", 1),
                    ]:
                        previous = old[target]
                        expected = [previous["estimate"] * sign] + sorted(
                            sign * x for x in previous["ci95"]
                        )
                        np.testing.assert_allclose(
                            [effect[field]["estimate"], *effect[field]["ci95"]],
                            expected,
                            rtol=0,
                            atol=1e-12,
                        )
                        paired += 1
    require((count, paired) == (96, 144), "Expected 96 cells and 144 module contrasts")
    return dict(verified_cells=count, paired_intervals=paired, frozen_thresholds=12)
