"""Independently audit a completed pilot route, from HTTP records to paired intervals."""

import os

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[3] / "source"))
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from itertools import product

import numpy as np
from execution import Ledger, slot
from preflight import (
    MODELS,
    OUT,
    ROOT,
    SEEDS,
    SPECS,
    STYLES,
    Archive,
    atomic_json,
    audit_plans,
    digest,
    file_sha,
    make_jobs,
    read_json,
    require,
    selected,
)
from workflow import read_jsonl

SH = ("Q", "DS")
CST = timezone(timedelta(hours=8))
IDS = selected(5)
METRICS = ("auroc", "fnr")
CROSS = {
    "reviser_average": [0.5, -0.5, 0.5, -0.5],
    "source_average": [0.5, 0.5, -0.5, -0.5],
    "interaction": [1, -1, -1, 1],
    "reviser_given_Q": [1, -1, 0, 0],
    "reviser_given_DS": [0, 0, 1, -1],
    "source_given_Q": [1, 0, -1, 0],
    "source_given_DS": [0, 1, 0, -1],
}
PAIRS = [
    ("formal", "plain"),
    ("formal", "neutral"),
    ("plain", "neutral"),
    ("neutral", "original"),
    ("formal", "original"),
    ("plain", "original"),
]


def charge(row):
    """List-price estimate only. CNY per million input and output tokens."""
    dt = datetime.fromisoformat(row["received"]).astimezone(CST)
    u = row["usage"]
    require(u["prompt_tokens"] <= 256000, "Check pricing tier")
    prices = (
        (2, 12) if row["target_model"] == MODELS[0] else ((3, 9) if 8 <= dt.hour < 22 else (1.5, 4.5))
    )
    return (u["prompt_tokens"] * prices[0] + u["completion_tokens"] * prices[1]) / 1e6


def usage(rows):
    seconds = [r["duration_s"] for r in rows]
    return dict(
        n=len(rows),
        stops=sum(r["finish"] == "stop" for r in rows),
        generation_limit=sum(r["finish"] == "length" for r in rows),
        over_128=sum(r["truncated"] for r in rows),
        unique_texts=len({r["text_sha256"] for r in rows}),
        unique_views=len({r["view_sha256"] for r in rows}),
        prompt=sum(r["usage"]["prompt_tokens"] for r in rows),
        completion=sum(r["usage"]["completion_tokens"] for r in rows),
        list_cny=round(sum(map(charge, rows)), 7),
        median_s=float(np.median(seconds)),
        p95_s=float(np.quantile(seconds, 0.95)),
        max_s=max(seconds),
    )


def trace(archive, route, rows, folder):
    expected = make_jobs(archive, route, 5)
    ledger = Ledger(ROOT / "local/experiments")
    require(len(expected) == len(rows), "Incomplete cohort")
    result = read_json(folder / "metrics.json")
    require(
        result["plan_sha256"] == digest(read_json(folder.parent / "plan.json"))
        and result["scored_sha256"] == digest(rows),
        "Changed result archive",
    )
    cached = {name: read_json(folder / "scores" / f"{name}.json") for name in SPECS}
    for name, item in cached.items():
        require(
            item["detector"] == name
            and item["control"]["max_abs_error"] < 1e-5
            and digest(item["scores"]) == item["scores_sha256"],
            "Detector archive drift",
        )
    quality = read_json(folder / "quality.json")["details"]
    delta = {r["id"]: r for r in read_json(folder / "paired_changes.json")}
    keys = set()
    receipts = []
    submitted = []
    for job, row in zip(expected, rows, strict=True):
        for k, v in job.items():
            if k != "payload":
                require(row[k] == v, f"Altered job {k}")
        key = ledger.key(job["payload"], slot(job))
        record = ledger.cached(job["payload"], slot(job))
        require(record and all(row[k] == v for k, v in record.items()), "Response mismatch")
        require(key not in keys, "Duplicate storage slot")
        keys.add(key)
        path = ledger.folder / key
        attempts = [read_json(f) for f in path.glob("attempt-*.json")]
        require(
            len(attempts) == 1
            and attempts[0]["status"] == "completed"
            and attempts[0]["request_sha256"] == job["request_sha256"]
            and attempts[0]["usage"] == row["usage"],
            "Audit all failed attempts before report",
        )
        submitted.append(attempts[0]["submitted"])
        receipts.append(row["provider_id"])
        require(
            row["text_sha256"] == digest(row["text"].encode())
            and row["view_sha256"] == digest(row["view"].encode())
            and (row["full_tokens"] > 128) == row["truncated"]
            and row["full_tokens"] >= 16,
            "View mismatch",
        )
        src = archive.ai[tuple(row[k] for k in ("domain", "model", "task_id", "seed", "source"))]
        qc = quality[row["id"]]
        require(
            qc["target"]["words"] == len(row["text"].split())
            and qc["within_10pct"]
            == (
                abs(len(row["text"].split()) - len(src["text"].split())) * 10
                <= len(src["text"].split())
            ),
            "Length mismatch",
        )
        for name, spec in SPECS.items():
            require(
                cached[name]["scores"][row["view_sha256"]] == row["scores"][name], "Wrong raw score"
            )
            point = delta[row["id"]]["detectors"][name]
            cutoff = spec["operating_points"][row["domain"]]["threshold"]
            old = src["scores"][name] * spec["sign"]
            new = row["scores"][name] * spec["sign"]
            require(
                point
                == dict(
                    before=old,
                    after=new,
                    delta=new - old,
                    before_positive=old > cutoff,
                    after_positive=new > cutoff,
                ),
                "Mismatched paired score",
            )
    require(all(receipts) and len(set(receipts)) == len(rows), "Missing or duplicate provider receipt")
    start = datetime.fromisoformat(min(submitted)).astimezone(CST)
    stop = datetime.fromisoformat(max(r["received"] for r in rows)).astimezone(CST)
    return dict(
        start=start.isoformat(),
        end=stop.isoformat(),
        elapsed_s=(stop - start).total_seconds(),
        usage=usage(rows),
        by_model={
            m: usage([r for r in rows if r["target_model"] == m])
            for m in MODELS
            if any(r["target_model"] == m for r in rows)
        },
        assignments=len(keys),
        unique_receipts=len(set(receipts)),
        score_checks=len(rows) * 6,
        controls={n: d["control"]["max_abs_error"] for n, d in cached.items()},
        files={
            name: file_sha(folder / name)
            for name in ("scored.json", "metrics.json", "quality.json", "paired_changes.json")
        },
    )


def samples(rng):
    """Independent implementation: sampled indices and per-human occurrence counts."""
    pick = rng.integers(0, 5, size=(10000, 5))
    rest = rng.integers(5, 100, size=(10000, 95))
    counts = np.zeros((len(pick), 100), np.int16)
    for col in np.hstack((pick, rest)).T:
        counts[np.arange(len(pick)), col] += 1
    return pick, counts


def ranks(ai, humans, t, draw):
    """Use integer win counts via sorted humans and cumulative weighted ranks."""
    pick, counts = draw
    order = np.argsort(humans, kind="stable")
    a = np.searchsorted(humans[order], ai, "left")
    b = np.searchsorted(humans[order], ai, "right")
    missed = ai <= t
    obs = np.stack([(a + b) / 200.0, missed], axis=-1)  # question, seed, metric
    cdf = np.concatenate(
        (np.zeros((len(pick), 1), np.int32), np.cumsum(counts[:, order], axis=1)), axis=1
    )
    batch = np.arange(len(pick))[:, None, None]
    auc = (cdf[batch, a[pick]] + cdf[batch, b[pick]]).mean(axis=(1, 2)) / 200
    fn = missed[pick].mean(axis=(1, 2))
    return obs, np.column_stack([auc, fn])


def estimate(obs, boot):
    point = obs.mean(axis=(0, 1))
    by_question = obs.mean(axis=1)
    lo, hi = np.quantile(boot, [0.025, 0.975], axis=0)
    by_seed = obs.mean(axis=0)
    deletion = (5 * point - by_question) / 4
    # Exploratory small-n diagnostic, conditional on paired sign symmetry.
    # Flip the entire per-question contribution (all seeds and sources together).
    flips = np.array(list(product((-1, 1), repeat=5))) @ by_question / 5
    return {
        k: dict(
            estimate=float(point[i]),
            ci95=[float(lo[i]), float(hi[i])],
            per_question=by_question[:, i].tolist(),
            seed=by_seed[:, i].tolist(),
            sign_flip_tail=float((abs(flips[:, i]) >= abs(point[i]) - 1e-12).mean()),
            leave_one_out=deletion[:, i].tolist(),
            same_sign_loo=bool(np.all(np.round(deletion[:, i], 12) * round(point[i], 12) > 0)),
        )
        for i, k in enumerate(METRICS)
    }


def check_est(found, reference):
    for metric in METRICS:
        a, b = found[metric], reference[metric]
        np.testing.assert_allclose(
            [a["estimate"], *a["ci95"]], [b["estimate"], *b["ci95"]], atol=1e-12, rtol=0
        )


def linear(by_label, expr):
    return tuple(sum(w * by_label[k][i] for k, w in expr.items()) for i in range(2))


def all_effects(route):
    """Contrast coefficients in the frozen reports, independent of statistics_v32."""
    if route == "cross":
        keys = [x + ">" + y for x, y in product(SH, SH)]
        for k, weights in CROSS.items():
            yield k, dict(zip(keys, weights))
        for k in keys:
            for label, c in [("draft", "D"), ("archived M", "M")]:
                yield k + " - " + label, {k: 1, k.split(">")[0] + "/" + c: -1}
        return
    for m in SH:
        for c in ("D", "M"):
            origin = f"{m}/{c}"
            for left, right in PAIRS:
                other = origin if right == "original" else origin + "/" + right
                yield f"{origin} | {left} - {right}", {origin + "/" + left: 1, other: -1}

        def gap(code, variant, scale):
            suffix = "/" + variant if variant else ""
            return {code + "/D" + suffix: scale, code + "/M" + suffix: -scale}

        yield m + " | D - M | original", gap(m, "", 1)
        for v in STYLES:
            yield m + " | D - M | " + v, gap(m, v, 1)
            yield m + " | gap_change_" + v, gap(m, v, 1) | gap(m, "", -1)
            if v != "neutral":
                yield m + " | gap_vs_neutral_" + v, gap(m, v, 1) | gap(m, "neutral", -1)
    for c, v in product(("D", "M"), STYLES):
        yield (
            c + " | generator_gap_change_" + v,
            {f"Q/{c}/{v}": 1, f"DS/{c}/{v}": -1, "Q/" + c: -1, "DS/" + c: 1},
        )


def verify_intervals(reference, values):
    lo, hi = np.quantile(values[1:], [0.025, 0.975], axis=0)
    require(len(reference) == values.shape[1], "Unexpected metric count")
    for i, k in enumerate(("auroc", "fnr", "mean_signed_score")[: len(reference)]):
        np.testing.assert_allclose(
            [values[0, i], lo[i], hi[i]],
            [reference[k]["estimate"], *reference[k]["ci95"]],
            atol=1e-12,
            rtol=0,
        )
    return len(reference)


def audit_scores(archive, route, rows, stats):
    base = read_jsonl(ROOT / "reference/humans.jsonl")
    rng = np.random.default_rng(20261127)
    out = {}
    n_cells = n_comp = n_total = 0
    previous = {}
    fast = {}
    coefficients = dict(all_effects(route))
    for d, ids in IDS.items():
        draw = samples(rng)
        pool = {r["task_id"]: r["scores"] for r in base if r["domain"] == d and r["split"] == "test"}
        ordered = ids + [q for q in pool if q not in ids]
        require(len(ordered) == len(set(ordered)) == 100, "Bad reference order")
        raw = {}
        for q, s, (code, model), arm in product(ids, SEEDS, zip(SH, MODELS), ("D", "M")):
            raw[code + "/" + arm, q, s] = archive.ai[d, model, q, s, arm]["scores"]
        for r in rows:
            if r["domain"] != d:
                continue
            code = SH[MODELS.index(r["model"])]
            key = (
                code + ">" + r["variant"]
                if route == "cross"
                else "/".join([code, r["source"], r["variant"]])
            )
            raw[key, r["task_id"], r["seed"]] = r["scores"]
        out[d] = {}
        for name in sorted(SPECS, key=lambda n: n != "fast_gpt2"):
            spec = SPECS[name]
            sign = spec["sign"]
            human = np.array([pool[q][name] * sign for q in ordered])
            t = spec["operating_points"][d]["threshold"]
            recorded = stats["detectors"][name]["domains"][d]
            require(
                recorded["threshold"] == t and recorded["human_fpr"] == (human > t).mean(), "FPR drift"
            )
            by_label = {}
            full = {}
            for label, ref in recorded["cells"].items():
                values = np.array([[raw[label, q, s][name] * sign for s in SEEDS] for q in ids])
                by_label[label] = ranks(values, human, t, draw)
                cell = estimate(*by_label[label])
                check_est(cell, ref)
                base_mean = values.mean(axis=1)
                full[label] = np.column_stack(
                    [
                        np.vstack([by_label[label][0].mean(axis=(0, 1)), by_label[label][1]]),
                        np.r_[base_mean.mean(), base_mean[draw[0]].mean(axis=1)],
                    ]
                )
                n_total += verify_intervals(
                    {k: ref[k] for k in ("auroc", "fnr", "mean_signed_score")}, full[label]
                )
                require(ref["misses"] == (values <= t).sum() and ref["n"] == 10, "Changed sample size")
                n_cells += 1
            require(set(coefficients) == set(recorded["effects"]), "Missing contrast")
            for key, weights in coefficients.items():
                values = sum(w * full[k] for k, w in weights.items())
                n_total += verify_intervals(recorded["effects"][key], values)
                if name == "fast_gpt2":
                    fast[key] = values[:, :2]
                elif name == "desklib":
                    n_total += verify_intervals(
                        stats["desklib_minus_fast_gpt2"][d][key], values[:, :2] - fast[key]
                    )
                if d == "ASQA":
                    previous[name, key] = values
                else:
                    ref = stats["detectors"][name]["LFRQA_minus_ASQA"][key]
                    n_total += verify_intervals(ref, values - previous[name, key])
            contrast = {}
            if route == "cross":
                cells = [c + ">" + m for c, m in product(SH, SH)]
                for key, weights in CROSS.items():
                    contrast[key] = estimate(*linear(by_label, dict(zip(cells, weights))))
                    check_est(contrast[key], recorded["effects"][key])
                    n_comp += 1
                # Post-hoc algebraic checks: reviser - source = C - B, reviser + source = A - D.
                for key, left, right, factor in [
                    ("C - B", "DS>Q", "Q>DS", -1),
                    ("A - D", "Q>Q", "DS>DS", 1),
                ]:
                    contrast[key] = estimate(*linear(by_label, {left: 1, right: -1}))
                    for metric in METRICS:
                        truth = (
                            contrast["reviser_average"][metric]["estimate"]
                            + factor * contrast["source_average"][metric]["estimate"]
                        )
                        require(
                            abs(contrast[key][metric]["estimate"] - truth) < 1e-12,
                            "Contrast decomposition drift",
                        )
            else:
                for left, right in PAIRS:
                    diff = {}
                    for m, c in product(SH, ("D", "M")):
                        origin = f"{m}/{c}"
                        a = origin + "/" + left
                        b = origin if right == "original" else origin + "/" + right
                        diff[a], diff[b] = 0.25, -0.25
                        one = estimate(*linear(by_label, {a: 1, b: -1}))
                        check_est(one, recorded["effects"][f"{origin} | {left} - {right}"])
                        n_comp += 1
                    contrast[left + " - " + right] = estimate(*linear(by_label, diff))
                for sty in STYLES:
                    # Change in D-M gap, averaged over both source generators.
                    expr = {}
                    for m in SH:
                        expr.update(
                            {f"{m}/D/{sty}": 0.5, f"{m}/M/{sty}": -0.5, f"{m}/D": -0.5, f"{m}/M": 0.5}
                        )
                    contrast["gap_change_" + sty] = estimate(*linear(by_label, expr))
                    if sty != "neutral":
                        neutral = {
                            (k[: -len(sty)] + "neutral" if k.endswith("/" + sty) else k): w
                            for k, w in expr.items()
                            if k.endswith("/" + sty)
                        }
                        expr_relative = {k: w for k, w in expr.items() if k.endswith("/" + sty)}
                        expr_relative.update({k: -w for k, w in neutral.items()})
                        contrast["gap_vs_neutral_" + sty] = estimate(*linear(by_label, expr_relative))
                    generator = {}
                    for c in ("D", "M"):
                        generator.update(
                            {f"Q/{c}/{sty}": 0.5, f"DS/{c}/{sty}": -0.5, f"Q/{c}": -0.5, f"DS/{c}": 0.5}
                        )
                    contrast["generator_gap_change_" + sty] = estimate(*linear(by_label, generator))
                for key in [k for k in contrast if "gap_" in k]:
                    refs = ("D", "M") if key.startswith("generator") else SH
                    for metric in METRICS:
                        expected = (
                            sum(recorded["effects"][x + " | " + key][metric]["estimate"] for x in refs)
                            / 2
                        )
                        require(
                            abs(contrast[key][metric]["estimate"] - expected) < 1e-12,
                            "Wrong gap contrast",
                        )
            out[d][name] = contrast
    return dict(
        cells=n_cells,
        contrasts=n_comp,
        metric_intervals=2 * (n_cells + n_comp),
        all_verified_intervals=n_total,
        domains=out,
    )


def repeatability(archive, route, rows):
    if route == "style":
        groups = defaultdict(list)
        for r in rows:
            groups[r["request_sha256"]].append(r)
        pairs = [(x[0], x[1]) for x in groups.values() if len(x) == 2]
        require(len(pairs) == 12, "Style replicate count")
    else:
        pairs = [
            (archive.ai[r["domain"], r["model"], r["task_id"], r["seed"], "M"], r)
            for r in rows
            if r["model"] == r["target_model"]
        ]
        require(len(pairs) == 40, "Diagonal count")
    changes = Counter()
    for a, b in pairs:
        for name, spec in SPECS.items():
            t = spec["operating_points"][b["domain"]]["threshold"]
            decisions = [row["scores"][name] * spec["sign"] > t for row in (a, b)]
            changes[name] += int(decisions[0] != decisions[1])
    return dict(
        pairs=len(pairs),
        same_text=sum(a["text"] == b["text"] for a, b in pairs),
        same_view=sum(a["view"] == b["view"] for a, b in pairs),
        decision_changes=dict(changes),
    )


def check(route):
    a = Archive()
    plans = audit_plans(a)
    folder = ROOT / "experiments" / route / "n05/results"
    rows = read_json(folder / "scored.json")
    report = dict(
        route=route,
        plan=plans[route],
        trace=trace(a, route, rows, folder),
        repeatability=repeatability(a, route, rows),
        estimates=audit_scores(a, route, rows, read_json(folder / "metrics.json")),
    )
    atomic_json(OUT / f"{route}_audit.json", report)
    print(report["trace"]["usage"], report["repeatability"])
    print(
        "Cells / contrasts / metric intervals",
        *(report["estimates"][k] for k in ("cells", "contrasts", "metric_intervals")),
    )
    print(
        "Total intervals incl. controls and interactions", report["estimates"]["all_verified_intervals"]
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("route", choices=("cross", "style"))
    check(parser.parse_args().route)
