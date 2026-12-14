"""Audit the pilot inputs and benchmark selection sensitivity using frozen data only.

The 40-question comparison uses fixed 100-answer test pools. Enumerate all
5-of-40 subsets. These finite-population ranges are not confidence intervals.
"""

import json
import math
import sys
from collections import Counter, defaultdict
from itertools import combinations, product
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "source"))
from project import DOMAINS, MODELS, SEEDS, SPECS, Archive, file_sha, require, selected
from workflow import atomic_json, digest, read_json
from writing import STYLES, bounds, make_jobs, manifest

OUT = HERE / "results"


def audit_plans(a):
    summary = {}
    for route, count in [("cross", 80), ("style", 240)]:
        file = ROOT / "experiments" / route / "n05/plan.json"
        jobs = make_jobs(a, route, 5)
        plan = read_json(file)
        require(manifest(jobs, 5) == plan and len(jobs) == count, "Incorrect pilot assignments")
        require(plan["questions"] == selected(5), "Cohort mismatch")
        groups = defaultdict(list)
        for job in jobs:
            body = job["payload"]
            key = tuple(job[k] for k in ("domain", "model", "task_id", "seed", "source"))
            source = a.ai[key]
            require(source["finish"] == "stop", "Truncated pilot source")
            require(source["text_sha256"] == job["source_sha256"], "Incorrect source")
            require(
                body["seed"] == key[3] and body["model"] == job["target_model"], "Model or seed drift"
            )
            require(
                body["temperature"] == 0.7
                and body["enable_thinking"] is False
                and body["max_tokens"] == 256
                and body["stream"] is False,
                "Changed sampler",
            )
            require(digest(body) == job["request_sha256"], "Invalid payload hash")
            user = body["messages"][1]["content"]
            if route == "style":
                low, high = bounds(source["text"])
                require(
                    body["model"] == MODELS[0]
                    and json.loads(user)
                    == {"source_text": source["text"], "min_words": low, "max_words": high},
                    "Unexpected style input",
                )
            else:
                require(key[-1] == "D" and source["text"] in user, "Draft missing")
                review = json.loads(user.split("<review>\n")[1].split("\n</review>")[0])
                actual = a.ai[*key[:-1], "M"]["review"]
                require(
                    review["content_issues"] == actual["accepted_issues"]
                    and review["authoritative_length_check"] == actual["length_report"],
                    "Wrong feedback",
                )
            groups[key].append(job)
        for key, pair in groups.items():
            expected = STYLES if route == "style" else ("Q", "DS")
            require(sorted(x["variant"] for x in pair) == sorted(expected), "Missing branch")
            if route == "cross":
                require({x["target_model"] for x in pair} == set(MODELS), "Repeated reviser")
                require(
                    len({digest({k: v for k, v in x["payload"].items() if k != "model"}) for x in pair})
                    == 1,
                    "Unpaired input",
                )
            else:
                require(
                    len({x["payload"]["messages"][0]["content"] for x in pair}) == 3, "Repeated style"
                )
        summary[route] = dict(
            tasks=len(jobs),
            parents=len(groups),
            unique_payloads=plan["unique_requests"],
            plan_file_sha256=file_sha(file),
            model_counts=dict(Counter(j["target_model"] for j in jobs)),
        )
    return summary


def per_question(a, d, ids, spec, name):
    """Rows are (Q/D, Q/M, DS/D, DS/M), columns are questions and metrics."""
    t = spec["operating_points"][d]["threshold"]
    sign = spec["sign"]
    h = np.sort([v["scores"][name] * sign for v in a.people(d).values()])
    raw = np.array(
        [
            [[a.ai[d, m, q, s, c]["scores"][name] * sign for s in SEEDS] for q in ids]
            for m, c in product(MODELS, ("D", "M"))
        ]
    )
    wins = (np.searchsorted(h, raw, "left") + np.searchsorted(h, raw, "right")) / (2 * len(h))
    return np.stack((wins.mean(-1), (raw <= t).mean(-1)), axis=-1)


def population(values, subsets):
    # Round at machine-noise scale only for sign and tie classification.
    vals = values[subsets].mean(axis=1)
    pilot, target = float(values[:5].mean()), float(values.mean())
    ties = np.isclose(vals, pilot, atol=1e-12, rtol=0)
    sign = np.sign(np.round(vals, 12))
    return dict(
        pilot=pilot,
        pooled40=target,
        rest35=float(values[5:].mean()),
        middle95=np.quantile(vals, [0.025, 0.975]).tolist(),
        pilot_midrank=float(np.mean((vals < pilot) & ~ties) + 0.5 * ties.mean()),
        fraction_same_sign_40=float((sign == np.sign(round(target, 12))).mean()),
    )


def scan(a):
    subsets = np.fromiter(combinations(range(40), 5), dtype=np.dtype((np.int16, (5,))))
    require(subsets.shape == (math.comb(40, 5), 5), "Subset enumeration failed")
    info = {}
    for d in DOMAINS:
        ids = a.ids[d]
        ref = {}
        for label, pool in [("pilot", ids[:5]), ("rest", ids[5:]), ("all", ids)]:
            drafts = [a.ai[d, m, q, s, "D"] for m, q, s in product(MODELS, pool, SEEDS)]
            revised = [a.ai[d, m, q, s, "M"] for m, q, s in product(MODELS, pool, SEEDS)]
            ref[label] = dict(
                questions=len(pool),
                drafts=len(drafts),
                advice=sum(bool(x["review"]["accepted_issues"]) for x in revised),
                identical=sum(x["text"] == y["text"] for x, y in zip(drafts, revised)),
                truncated=sum(x["finish"] != "stop" for x in drafts),
                words_d=float(np.mean([len(x["text"].split()) for x in drafts])),
                words_m=float(np.mean([len(x["text"].split()) for x in revised])),
            )
        cells = {}
        for name, spec in SPECS.items():
            qd, qm, dd, dm = per_question(a, d, ids, spec, name)
            vals = {
                "D_gap_Q_minus_DS": qd - dd,
                "M_gap_Q_minus_DS": qm - dm,
                "gap_change": (qm - dm) - (qd - dd),
            }
            cells[name] = {
                key: {
                    metric: population(x[:, idx], subsets)
                    for idx, metric in enumerate(("auroc", "fnr"))
                }
                for key, x in vals.items()
            }
        info[d] = dict(samples=ref, historical=cells)
    return dict(subsets_per_domain=len(subsets), domains=info)


def main():
    a = Archive()
    preflight = dict(
        scope="Frozen v3 answers only. Selection sensitivity, not new outcomes.",
        plans=audit_plans(a),
        selection=scan(a),
    )
    atomic_json(OUT / "preflight.json", preflight)
    for d, v in preflight["selection"]["domains"].items():
        print(d, v["samples"])
        for name, c in v["historical"].items():
            x = c["gap_change"]["auroc"]
            print(
                name,
                *(
                    round(100 * x[k], 2)
                    for k in ("pilot", "pooled40", "rest35", "pilot_midrank", "fraction_same_sign_40")
                ),
            )


if __name__ == "__main__":
    main()
