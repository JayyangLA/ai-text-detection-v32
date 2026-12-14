"""Secondary AUROC only. Keep frozen v3 thresholds out of the shorter view."""

import argparse
import os
import sys
from pathlib import Path

os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[3] / "source"))

import numpy as np
from audit import (
    IDS,
    MODELS,
    OUT,
    ROOT,
    SEEDS,
    SPECS,
    Archive,
    atomic_json,
    digest,
    estimate,
    linear,
    product,
    ranks,
    read_json,
    require,
    samples,
)
from execution import Ledger, collect
from preflight import DOMAINS
from project import file_sha
from scoring import (
    check_anchors,
    config_for,
    controls,
    infer,
    load_view_tokenizer,
    versions,
)
from writing import make_jobs

CAP = 64


def score_prefix(route):
    archive = Archive()
    cfg = config_for("cuda")
    tok = load_view_tokenizer(cfg)
    anchors = controls(archive)
    if route == "people":
        raw = [(d + "/" + q, r["text"]) for d in DOMAINS for q, r in archive.people(d).items()]
    else:
        rows = collect(make_jobs(archive, route, 5), Ledger(ROOT / "local/experiments"))
        raw = [(r["id"], r["text"]) for r in rows]
    unique = {}
    mapping = {}
    for key, text in raw:
        ids = tok.encode(text, add_special_tokens=False)
        require(len(ids) >= 16, "Too short for v3")
        view = tok.decode(ids[:CAP], clean_up_tokenization_spaces=False)
        sha = digest(view.encode())
        unique[sha] = view
        mapping[key] = dict(text_sha256=digest(text.encode()), view_sha256=sha, full_tokens=len(ids))
    view_dir = OUT / "prefix64" / route
    sig = digest([cfg, versions(), mapping, file_sha(ROOT / "source/native_backends.py"), CAP])
    for name in SPECS:
        p = view_dir / (name + ".json")
        if not p.is_file():
            values = infer(name, [r["view"] for r in anchors] + list(unique.values()), cfg)
            control = check_anchors(name, values, anchors)
            scores = dict(zip(unique, values[len(anchors) :], strict=True))
            atomic_json(
                p,
                dict(signature=sig, detector=name, scores=scores, control=control, sha=digest(scores)),
            )
        blob = read_json(p)
        require(
            blob["signature"] == sig
            and blob["sha"] == digest(blob["scores"])
            and set(blob["scores"]) == set(unique),
            "Wrong prefix signature",
        )
        for item in mapping.values():
            item.setdefault("scores", {})[name] = blob["scores"][item["view_sha256"]]
        print(route, name, len(unique), flush=True)
    atomic_json(view_dir / "index.json", mapping)
    print("shorter than 64 tokens", sum(v["full_tokens"] < CAP for v in mapping.values()))


def summarize():
    a = Archive()
    banks = {r: read_json(OUT / "prefix64" / r / "index.json") for r in ("people", "cross", "style")}
    scores = {
        r: read_json(ROOT / "experiments" / r / "n05/results/scored.json") for r in ("cross", "style")
    }
    out = dict(
        cap=CAP, short={k: sum(r["full_tokens"] < CAP for r in v.values()) for k, v in banks.items()}
    )

    def compare_views(route):
        results = {}
        primary = read_json(OUT / f"{route}_audit.json")["estimates"]["domains"]
        rng = np.random.default_rng(20261127)
        arm = "reviser_average" if route == "cross" else "formal - plain"
        targets = ("Q", "DS") if route == "cross" else ("formal", "plain")
        for d in DOMAINS:
            p = a.people(d)
            draw = samples(rng)
            humans = IDS[d] + [q for q in p if q not in IDS[d]]
            for q in humans:
                require(
                    banks["people"][d + "/" + q]["text_sha256"] == digest(p[q]["text"].encode()),
                    "Reference changed",
                )
            g = {}
            for r in scores[route]:
                short = banks[route][r["id"]]
                require(short["text_sha256"] == r["text_sha256"], "Wrong source")
                if r["domain"] == d and r["variant"] in targets:
                    g[r["task_id"], r["seed"], r["model"], r["source"], r["variant"]] = (r, short)
            results[d] = {}
            for name, spec in SPECS.items():
                measures = []
                for v in (0, 1):
                    h = (
                        np.array(
                            [
                                (p[q] if v == 0 else banks["people"][d + "/" + q])["scores"][name]
                                for q in humans
                            ]
                        )
                        * spec["sign"]
                    )
                    by_cell = {}
                    weights = {}
                    arms = ("D",) if route == "cross" else ("D", "M")
                    parents = list(product(MODELS, arms))
                    for m, c in parents:
                        for t, weight in zip(targets, [1, -1]):
                            x = (
                                np.array(
                                    [
                                        [g[q, s, m, c, t][v]["scores"][name] for s in SEEDS]
                                        for q in IDS[d]
                                    ]
                                )
                                * spec["sign"]
                            )
                            # Dummy threshold; the threshold column is never used.
                            by_cell[m, c, t] = ranks(x, h, np.nan, draw)
                            weights[m, c, t] = weight / len(parents)
                    measures.append(linear(by_cell, weights))
                wide, narrow = measures
                gap = tuple(b - a for a, b in zip(wide, narrow))
                old = estimate(*wide)["auroc"]
                require(
                    abs(old["estimate"] - primary[d][name][arm]["auroc"]["estimate"]) < 1e-12,
                    "Original AUROC drift",
                )
                results[d][name] = dict(
                    main=old, short=estimate(*narrow)["auroc"], difference=estimate(*gap)["auroc"]
                )
        return results

    for r in scores:
        out[r] = compare_views(r)
        for d, cells in out[r].items():
            print(r, d, {n: round(100 * x["short"]["estimate"], 2) for n, x in cells.items()})
    atomic_json(OUT / "prefix_effects.json", out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["people", "cross", "style", "summary"])
    action = parser.parse_args().action
    if action == "summary":
        summarize()
    else:
        score_prefix(action)
