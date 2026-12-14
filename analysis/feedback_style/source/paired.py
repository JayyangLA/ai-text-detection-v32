"""Paired experiments, no generation, ranking or selection of answers."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (
    DOMAINS,
    MODELS,
    CODES,
    SPECS,
    STAGES,
    STYLES,
    SEED,
    parents,
    population,
    samples,
    scores,
    statistic,
    interval,
    exact,
    report,
    simultaneous,
    flips,
    np,
    require,
)
from collections import Counter
from statistics import fmean
from itertools import combinations


def feedback(a, sets):
    rng = np.random.default_rng(SEED)
    out = {}
    family = []
    for d in DOMAINS:
        keys = parents(d)
        draw = samples(40, rng)
        mask = np.array([bool(a.ai[*k[:-1], "M"]["review"]["accepted_issues"]) for k in keys])
        require(mask.sum() == {"ASQA": 54, "LFRQA": 69}[d], "Wrong subset")
        out[d] = dict(
            drafts=int(sum(mask)), questions=int(mask.reshape(40, 4).any(1).sum()), detectors={}
        )
        for name in SPECS:
            h, t = population(a, d, 40, name)
            cut = t["threshold"]
            x = {
                (stage, v): scores([sets[stage][*k, v] for k in keys], name)
                for stage in ("with", "empty")
                for v in CODES
            }
            z = {}
            counts = {}
            for v in CODES:
                # Identical requests are genuine shared outputs, including raw scores.
                exact(x["with", v][~mask], x["empty", v][~mask])
                counts[v] = flips(x["with", v][mask], x["empty", v][mask], cut)
            val = {}
            # All estimands are paired inside each replicate.
            masks = {"active": mask, "all": np.ones_like(mask)}
            for label, weights in masks.items():
                u = {(k, v): statistic(arr, h, cut, draw, weights) for (k, v), arr in x.items()}
                delta = {v: u["with", v] - u["empty", v] for v in CODES}
                avg = (delta["Q"] + delta["DS"]) / 2
                val[label] = avg
                for stage in ("with", "empty"):
                    val[label + "_" + stage] = (u[stage, "Q"] + u[stage, "DS"]) / 2
                    val[label + "_R_" + stage] = u[stage, "Q"] - u[stage, "DS"]
                val[label + "_interaction"] = delta["Q"] - delta["DS"]
                exact(val[label + "_interaction"], val[label + "_R_with"] - val[label + "_R_empty"])
                for v in CODES:
                    val[label + "_" + v] = delta[v]
            share = draw[0] @ mask.reshape(-1, 4).sum(1) / 160
            for term in ("", "_Q", "_DS", "_interaction"):
                exact(val["all" + term], val["active" + term] * share[:, None])
            for code, model in zip(CODES, MODELS):
                w = mask & np.array([k[1] == model for k in keys])
                val["source_" + code] = (
                    sum(
                        (1 if k == "with" else -1) * statistic(arr, h, cut, draw, w)
                        for (k, v), arr in x.items()
                    )
                    / 2
                )
            z = {k: report(b) for k, b in val.items()}
            family.append((z["active"]["auroc"], val["active"][:, 0]))
            rows = np.stack(
                [np.stack([x[k, v] for v in CODES], axis=-1) for k in ("with", "empty")], axis=-1
            )
            win = ((rows[..., None] > h) + 0.5 * (rows[..., None] == h)).mean(-1)
            delta = (win[:, :, 0] - win[:, :, 1]).mean(1)
            exact(delta[mask].mean(), val["active"][0, 0])
            count = mask.reshape(-1, 4).sum(1)
            total = (delta * mask).reshape(-1, 4).sum(1)
            loo = (total.sum() - total) / (count.sum() - count)
            out[d]["detectors"][name] = dict(
                results=z,
                misses=counts,
                threshold=cut,
                fpr=t["test_fp"],
                omit35=float(loo[34]) if d == "ASQA" else None,
                loo=[float(min(loo)), float(max(loo))],
                by_question=[float(y / n) if n else None for y, n in zip(total, count)],
            )
    return dict(domains=out, critical=simultaneous(family))


def style(a, sets):
    rng = np.random.default_rng(SEED)
    family = []
    out = {}
    for d in DOMAINS:
        keys = parents(d, True)
        draw = samples(5, rng)
        out[d] = {}
        for name in SPECS:
            h, t = population(a, d, 5, name)
            cut = t["threshold"]
            org = statistic(scores([a.ai[k] for k in keys], name), h, cut, draw)
            vals = {}
            missed = {}
            for stage in STAGES:
                x = {v: scores([sets[stage][*k, v] for k in keys], name) for v in STYLES}
                u = {v: statistic(arr, h, cut, draw) for v, arr in x.items()}
                values = dict(
                    formal_plain=u["formal"] - u["plain"],
                    neutral_original=u["neutral"] - org,
                    formal_neutral=u["formal"] - u["neutral"],
                    plain_neutral=u["plain"] - u["neutral"],
                    **u,
                )
                for k, v in values.items():
                    vals[stage + "_" + k] = v
                missed[stage] = flips(x["formal"], x["plain"], cut)
            for before, after in combinations(STAGES, 2):
                for k in values:
                    vals[after + "-" + before + "_" + k] = (
                        vals[after + "_" + k] - vals[before + "_" + k]
                    )
            results = {k: report(b) for k, b in vals.items()}
            family.append((results["final_formal_plain"]["auroc"], vals["final_formal_plain"][:, 0]))
            out[d][name] = dict(results=results, misses=missed, threshold=cut, fpr=t["test_fp"])
    return dict(domains=out, critical=simultaneous(family))


def quality(a, sets, checks, details):
    """Word compliance denominator = parent, not the 3 dependent outputs."""
    rng = np.random.default_rng(SEED)
    keys = sum([parents(d, True) for d in DOMAINS], [])
    weights = np.hstack([samples(5, rng)[0] for d in DOMAINS]) / 10
    results = {}
    summary = {}
    for stage in STAGES:
        tab = {}
        for v in STYLES:
            rows = [sets[stage][*k, v] for k in keys]
            subset = [checks[stage][*k, v] for k in keys]
            qc = [details[stage][r["id"]] for r in rows]
            excess = [max(c["observed_words"] - c["limits"]["max_words"], 0) for c in subset]
            tab[v] = dict(
                words_ok=sum(c["words_ok"] for c in subset),
                above=sum(i > 0 for i in excess),
                excess=sum(excess),
                max_over=max(excess),
                flags=dict(Counter(k for c in subset for k in c["reasons"])),
                failed=sum(c["repair"] for c in subset),
                edit=fmean(x["word_edit_fraction"] for x in qc),
                copies=sum(x["same_text"] for x in qc),
                truncated=sum(r["truncated"] for r in rows),
                **{
                    f: fmean(x["target"][f] for x in qc)
                    for f in ("words", "mean_word", "mean_sentence", "ari")
                },
            )
        all_pass = np.array([[checks[stage][*k, v]["words_ok"] for v in STYLES] for k in keys]).all(1)
        clean = np.array([[not checks[stage][*k, v]["repair"] for v in STYLES] for k in keys]).all(1)
        tab["triples"] = int(all_pass.sum())
        tab["clean_triples"] = int(clean.sum())
        tab["by_domain"] = {d: int(part.sum()) for d, part in zip(DOMAINS, np.split(all_pass, 2))}
        tab["by_question"] = all_pass.reshape(10, 8).sum(1).tolist()
        results[stage] = tab
        summary[stage] = weights @ all_pass.reshape(10, 8).mean(1)
    for i, j in combinations(STAGES, 2):
        summary[j + "-" + i] = summary[j] - summary[i]
    results["intervals"] = {k: interval(v) for k, v in summary.items()}
    results["transitions"] = {}
    for v in STYLES:
        pairs = [
            (set(checks["first"][*k, v]["reasons"]), set(checks["final"][*k, v]["reasons"]))
            for k in keys
        ]
        results["transitions"][v] = {
            flag: dict(
                cleared=sum(flag in b - a for b, a in pairs),
                kept=sum(flag in b & a for b, a in pairs),
                introduced=sum(flag in a - b for b, a in pairs),
            )
            for flag in sorted(set().union(*(b | a for b, a in pairs)))
        }
    return results
