"""Paired full-text manipulation checks and separate detector-input coverage."""

import sys
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path
from statistics import fmean

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[3] / "source"))
from preflight import (
    DOMAINS,
    MODELS,
    OUT,
    ROOT,
    SEEDS,
    STYLES,
    Archive,
    atomic_json,
    read_json,
    require,
    selected,
)
from quality import features

LABELS = ("Q", "DS")


def describe(items):
    n = len(items)
    flags = Counter(k for item in items for k in item["flags"])

    def avg(k):
        return fmean(item[k] for item in items)

    def feat(which):
        return {k: fmean(item[which][k] for item in items) for k in items[0][which]}

    overflow = [max(0, r["target"]["words"] - r["source"]["words"] * 11 // 10) for r in items]
    under = [r["target"]["words"] * 10 < r["source"]["words"] * 9 for r in items]

    def hit_delta(r):
        return r["target_short_hit"] - r["source_short_hit"]

    coverage = [hit_delta(r) for r in items if r["target_short_hit"] is not None]
    return dict(
        n=n,
        within_10pct=sum(i["within_10pct"] for i in items),
        above_10pct=sum(v > 0 for v in overflow),
        below_10pct=sum(under),
        excess_median=float(np.median([x for x in overflow if x])) if any(overflow) else None,
        excess_max=max(overflow),
        coverage=dict(
            n=len(coverage), gained=sum(x > 0 for x in coverage), lost=sum(x < 0 for x in coverage)
        ),
        within_70_90=sum(i["within_70_90"] for i in items),
        unchanged=sum(i["same_text"] for i in items),
        length_ratio=avg("word_ratio"),
        edit=avg("word_edit_fraction"),
        overlap=avg("token_jaccard"),
        content_screen=sum(
            bool(set(i["flags"]) & {"numbers", "names", "negation", "uncertainty"}) for i in items
        ),
        flags=dict(flags),
        source=feat("source"),
        target=feat("target"),
        delta=feat("delta"),
        over_128=sum(i["truncated"] for i in items),
        source_view_changed=sum(i["view_changed"] for i in items),
        text_only_changes=sum(not i["view_changed"] and not i["same_text"] for i in items),
    )


def grouped(data):
    groups = defaultdict(list)
    for (domain, model, q, s, arm, variant), item in data.items():
        for scope in ("all", domain, arm, model):
            groups[scope, variant].append(item)
    return {
        scope: {v: describe(lst) for (g, v), lst in groups.items() if g == scope}
        for scope in sorted({g for g, v in groups})
    }


def cluster(values):
    """Difference arrays [domain, question, matched assignments], stratified by domain."""
    require(values.shape[:2] == (2, 5), "Missing question")
    means = values.mean(axis=2)
    rng = np.random.default_rng(320512)
    boot = np.column_stack(
        [domain[rng.integers(0, 5, (10000, 5))].mean(axis=1) for domain in means]
    ).mean(axis=1)
    return dict(
        mean=float(means.mean()),
        ci95=np.quantile(boot, [0.025, 0.975]).tolist(),
        positive=int((values > 1e-10).sum()),
        negative=int((values < -1e-10).sum()),
        ties=int((abs(values) <= 1e-10).sum()),
        question_means=means.tolist(),
    )


def paired(data, route):
    ids = selected(5)
    arms = ("D", "M") if route == "style" else ("D",)
    a, b = ("formal", "plain") if route == "style" else ("Q", "DS")
    pairs = [
        [
            [[data[d, m, q, s, c, v] for v in (a, b)] for m, s, c in product(LABELS, SEEDS, arms)]
            for q in ids[d]
        ]
        for d in DOMAINS
    ]

    def measure(item):
        return np.array([[[item(x) - item(y) for x, y in row] for row in domain] for domain in pairs])

    out = {
        name: cluster(measure(lambda r: r["target"][name]))
        for name in ("mean_word", "mean_sentence", "words", "ari", "contractions_per_100")
    }
    out["edit"] = cluster(measure(lambda r: r["word_edit_fraction"]))
    out["word_ratio"] = cluster(measure(lambda r: r["word_ratio"]))
    return out


def compile_quality(a, route):
    folder = ROOT / "experiments" / route / "n05/results"
    items = read_json(folder / "quality.json")["details"]
    data = {}
    for r in read_json(folder / "scored.json"):
        key = tuple(r[k] for k in ("domain", "model", "task_id", "seed", "source"))
        src = a.ai[key]
        k = key[0], LABELS[MODELS.index(key[1])], *key[2:], r["variant"]
        require(k not in data, "Duplicate generation")
        item = items[r["id"]]
        require(
            features(src["text"]) == item["source"] and features(r["text"]) == item["target"],
            "Feature drift",
        )
        data[k] = dict(item, truncated=r["truncated"], view_changed=src["view"] != r["view"])
    checks = grouped(data)
    parents = sorted({k[:-1] for k in data})
    variants = STYLES if route == "style" else LABELS
    by_parent = [[data[*k, v] for v in variants] for k in parents]
    complete = [all(x["within_10pct"] for x in block) for block in by_parent]
    metrics = dict(
        groups=checks,
        parents=len(parents),
        aligned_10pct=sum(complete),
        paired=paired(data, route),
        contrast="formal minus plain" if route == "style" else "Q minus DS",
    )
    if route == "style":
        originals = [a.ai[d, MODELS[LABELS.index(m)], q, s, c] for d, m, q, s, c in parents]
        metrics["original_view_changed"] = sum(r["text"] != r["view"] for r in originals)
        metrics["length_failures"] = {
            str(k): sum(sum(not x["within_10pct"] for x in block) == k for block in by_parent)
            for k in range(4)
        }
        metrics["neutral_least_edit"] = sum(
            block[0]["word_edit_fraction"] <= min(x["word_edit_fraction"] for x in block[1:])
            for block in by_parent
        )
    return metrics


def main():
    a = Archive()
    for route in ("cross", "style"):
        if not (ROOT / "experiments" / route / "n05/results/scored.json").exists():
            continue
        metrics = compile_quality(a, route)
        atomic_json(OUT / f"{route}_quality.json", metrics)
        print(route, metrics["aligned_10pct"], "of", metrics["parents"])
        for name, v in metrics["groups"]["all"].items():
            print(name, v["within_10pct"], v["within_70_90"], v["flags"], v["edit"], v["target"])
        print(
            {
                k: (round(v["mean"], 3), v["positive"], v["negative"])
                for k, v in metrics["paired"].items()
            }
        )


if __name__ == "__main__":
    main()
