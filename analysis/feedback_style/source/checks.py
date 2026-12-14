"""Reconcile plans, paid logs, reuse, detector outputs and published confidence intervals."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (
    DOMAINS,
    SPECS,
    SEED,
    MODELS,
    STAGES,
    FOLDERS,
    V2,
    ROOT,
    index,
    source,
    exact,
    digest,
    read_json,
    require,
    np,
)
from execution import Ledger, slot, collect
from writing import make_jobs, manifest
from quality import evaluate
from report import paired_changes
from scoring import primary, load_view_tokenizer, config_for
from style_controls import inspect, run_assignment
from style_v2 import assignments
from estimates import source_cells, sample, human_values, signed, measurements, verify_full
from audit import usage, audit_scores, CST
from datetime import datetime
from collections import Counter


def result(a, stage, tokenizer):
    folder = FOLDERS[stage] / "results"
    rows = read_json(folder / "scored.json")
    metrics = read_json(folder / "metrics.json")
    plan = read_json((V2 if stage in ("first", "final") else folder.parent) / "plan.json")
    require(
        metrics["scored_sha256"] == digest(rows) and metrics["plan_sha256"] == digest(plan),
        "Statistics detached from inputs",
    )
    require(
        len(rows) == len(index(rows)) == (640 if stage in ("with", "empty") else 240),
        "Incomplete sample",
    )
    if stage in ("first", "final"):
        require(
            metrics["selection"] == stage and plan["version"] == metrics["protocol"],
            "Wrong Style stage",
        )
    expected = evaluate(a, rows)
    require(read_json(folder / "quality.json") == expected, "Full-text assessment mismatch")
    require(
        read_json(folder / "paired_changes.json") == list(paired_changes(a, rows)),
        "Paired changes mismatch",
    )
    bank = {}
    for name in SPECS:
        batch = read_json(folder / "scores" / (name + ".json"))
        require(
            batch["detector"] == name
            and batch["control"]["n"] == 8
            and batch["control"]["max_abs_error"] < 1e-5
            and batch["scores_sha256"] == digest(batch["scores"]),
            "Scoring controls",
        )
        bank[name] = batch["scores"]
    for r in rows:
        require(
            digest(r["text"].encode()) == r["text_sha256"]
            and all(r[k] == v for k, v in primary(r["text"], tokenizer).items()),
            "Wrong prefix",
        )
        require(all(r["scores"][k] == v[r["view_sha256"]] for k, v in bank.items()), "Unlinked score")
    return rows, metrics, expected["details"]


def independent_empty(a, rows, metrics):
    rng = np.random.default_rng(SEED)
    count = 0
    previous = {}
    for d in DOMAINS:
        ids = a.ids[d]
        base = source_cells(a, rows, d, ids)
        draw = sample(rng, len(ids))
        fast = {}
        for name in sorted(SPECS, key=lambda n: n != "fast_gpt2"):
            h = human_values(a, d, ids, name)
            t = SPECS[name]["operating_points"][d]
            recorded = metrics["detectors"][name]["domains"][d]
            require(
                recorded["threshold"] == t["threshold"]
                and recorded["human_fpr"] == (h > t["threshold"]).mean(),
                "Operating point drift",
            )
            cells = {
                k: measurements(signed(base, ids, k, name), h, t["threshold"], draw)
                for k in recorded["cells"]
            }
            count += verify_full(metrics, d, name, cells, fast, previous)
    require(count == 1158, "Wrong contrast count")
    return count


def verify_stats(a, stage, rows, metrics, analysis):
    if stage == "empty":
        count = independent_empty(a, rows, metrics)
        for d, dom in analysis["domains"].items():
            for name, cell in dom["detectors"].items():
                for stage2, ref in [
                    ("empty", metrics),
                    ("with", read_json(FOLDERS["with"] / "results/metrics.json")),
                ]:
                    values = ref["detectors"][name]["domains"][d]["effects"]["reviser_average"]
                    for metric, y in cell["results"]["all_R_" + stage2].items():
                        for k, v in y.items():
                            exact(v, values[metric][k])
        return count
    stats = audit_scores(a, "style", rows, metrics)
    require(stats["all_verified_intervals"] == 3360, "Missing style intervals")
    for d, names in stats["domains"].items():
        for name, terms in names.items():
            for k in ("formal_plain", "neutral_original", "formal_neutral", "plain_neutral"):
                for metric, y in analysis["domains"][d][name]["results"][stage + "_" + k].items():
                    for field in ("estimate", "ci95"):
                        exact(y[field], terms[k.replace("_", " - ")][metric][field])
    return stats["all_verified_intervals"]


def receipt(client, slotid, sha, row):
    path = client.folder / slotid
    stamps = [read_json(p) for p in sorted(path.glob("attempt-*.json"))]
    require(
        len(stamps) > 0 and all(s["request_sha256"] == sha for s in stamps), "Inconsistent requests"
    )
    require(
        stamps[-1]["status"] == "completed"
        and stamps[-1]["usage"] == row["usage"]
        and row["provider_id"],
        "Missing receipt",
    )
    require(all(s["status"] == "failed" for s in stamps[:-1]), "Extra attempt")
    return stamps


def cost(rows, stamps):
    def local(t):
        return datetime.fromisoformat(t).astimezone(CST)

    fails = [dict(submitted=s["submitted"], code=s["code"]) for s in stamps if s["status"] == "failed"]
    ids = [r["provider_id"] for r in rows]
    require(len(rows) + len(fails) == len(stamps) and len(set(ids)) == len(rows), "Receipt collision")
    start = local(min(x["submitted"] for x in stamps))
    end = local(max(x["received"] for x in rows))
    return dict(
        start=start.isoformat(),
        end=end.isoformat(),
        attempts=len(stamps),
        uncertain=fails,
        **usage(rows),
        models={
            m: usage([r for r in rows if r["target_model"] == m])
            for m in MODELS
            if any(r["target_model"] == m for r in rows)
        },
        hours=dict(
            Counter(local(r["received"]).strftime("%H") for r in rows if r["target_model"] == MODELS[1])
        ),
    )


def check_empty(a, sets):
    client = Ledger(ROOT / "local/experiments")
    jobs = make_jobs(a, "empty", 40)
    require(manifest(jobs, 40) == read_json(FOLDERS["empty"] / "plan.json"), "Wrong empty plan")
    before = index(make_jobs(a, "cross", 40))
    rows = []
    stamps = []
    for j, rec in zip(jobs, collect(jobs, client), strict=True):
        k = (*source(j), j["variant"])
        row = sets["empty"][k]
        ref = sets["with"][k]
        require(all(row[x] == y for x, y in rec.items()), "Paid output differs")
        changed = bool(ref["advice_count"])
        require(
            row["advice_count"] == 0 and (j["payload"] != before[k]["payload"]) == changed,
            "Control did not isolate advice",
        )
        require(
            (ref["provider_id"] != row["provider_id"]) == changed
            and ref["source_sha256"] == row["source_sha256"],
            "Wrong reuse",
        )
        if changed:
            rows.append(row)
            stamps.extend(receipt(client, client.key(j["payload"], slot(j)), j["request_sha256"], row))
        else:
            require(ref["text"] == row["text"] and ref["view"] == row["view"], "Reuse changed content")
    require(
        len(rows) == 246
        and len(stamps) <= 251
        and len(set(r["provider_id"] for r in sets["empty"].values())) == 640,
        "Empty control count",
    )
    return cost(rows, stamps)


def check_style(a, sets):
    client = Ledger(ROOT / "local/style_v2")
    plan = read_json(V2 / "plan.json")
    steps = read_json(V2 / "results/steps.json")
    require(
        plan["jobs"] == assignments(a) and digest(plan) == steps["plan_sha256"], "Style plan mismatch"
    )
    paid = []
    stamps = []
    checks = {s: {} for s in STAGES}

    def cached(payload, token):
        response = client.cached(payload, token)
        require(response is not None, "Missing first or repair result")
        stamps.extend(receipt(client, client.key(payload, token), digest(payload), response))
        return response

    for j in plan["jobs"]:
        k = (*source(j), j["variant"])
        text = a.ai[source(j)]["text"]
        hist = run_assignment(text, k[-1], j["seed"], j["id"], cached)
        require(hist == steps["histories"][j["id"]], "Style history mismatch")
        for s, i in [("first", 0), ("final", -1)]:
            r = sets[s][k]
            saved = hist["history"][i]
            require(
                all(r[key] == v for key, v in {**j, **saved["response"]}.items())
                and r["stage"] == saved["stage"]
                and r["request_sha256"] == saved["request_sha256"],
                "Selection mismatch",
            )
            checks[s][k] = saved["checks"]
        old = sets["old"][k]
        checks["old"][k] = inspect(text, old["text"], k[-1], old["finish"])
        paid.append(sets["first"][k])
        if len(hist["history"]) == 2:
            paid.append(sets["final"][k])
        else:
            require(sets["first"][k]["text"] == sets["final"][k]["text"], "Shared response drift")
    require(len(paid) == steps["summary"]["requests"] and len(stamps) <= 480, "Style cap")
    return cost(paid, stamps), checks


def load(a, stages):
    tok = load_view_tokenizer(config_for("cpu"))
    rows, refs, details = {}, {}, {}
    for s in stages:
        rows[s], refs[s], details[s] = result(a, s, tok)
    sets = {s: index(v) for s, v in rows.items()}
    return sets, rows, refs, details
