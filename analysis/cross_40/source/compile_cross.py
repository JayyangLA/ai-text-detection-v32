"""Offline audit of both cohorts, publication tables and the independent rest-35 report."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen import CUT, GROUPS, NAMES, OUT, REPORTS, ROOT, checked_jobs, freeze, group_ids, subset

import csv
from collections import Counter
from datetime import datetime
from itertools import product
from statistics import fmean

import numpy as np
from audit import CST, usage
from estimates import R, S, cohort, compare_cohorts
from execution import Ledger, collect, save_once, slot
from project import DOMAINS, MODELS, SEEDS, SPECS, Archive, file_sha, require
from quality import evaluate
from report import export_results, paired_changes
from scoring import config_for, load_view_tokenizer, primary
from short import banks
from statistics_v32 import analyze
from workflow import atomic_json, digest, read_json


def validate(a, jobs, rows, short):
    ledger = Ledger(ROOT / "local/experiments")
    stored = collect(jobs, ledger)
    people64, short64 = short
    tok = load_view_tokenizer(config_for("cpu"))
    scores_dir = REPORTS["all"] / "results/scores"
    caches = {n: read_json(scores_dir / (n + ".json")) for n in SPECS}
    for name, blob in caches.items():
        require(
            name == blob["detector"]
            and blob["scores_sha256"] == digest(blob["scores"])
            and blob["control"]["n"] == 8
            and blob["control"]["max_abs_error"] < 1e-5,
            "Invalid control or scores",
        )
    ids = set()
    times = {}

    def check_view(r, small):
        origin = tok.encode(r["text"], add_special_tokens=False)
        prefix = tok.decode(origin[:64], clean_up_tokenization_spaces=False)
        require(
            len(origin) == small["full_tokens"]
            and digest(prefix.encode()) == small["view_sha256"]
            and tok.decode(origin[:128], clean_up_tokenization_spaces=False) == r["view"],
            "View mismatch",
        )

    for d in DOMAINS:
        for q, row in a.people(d).items():
            check_view(row, people64[d + "/" + q])
    for j, r, old in zip(jobs, rows, stored, strict=True):
        require(all(r[k] == v for k, v in old.items()), "Record differs from paid return")
        require(
            r["provider_id"] and r["provider_id"] not in ids, "Duplicate or missing provider receipt"
        )
        ids.add(r["provider_id"])
        folder = ledger.folder / ledger.key(j["payload"], slot(j))
        stamps = [read_json(p) for p in folder.glob("attempt-*.json")]
        require(
            len(stamps) == 1
            and stamps[0]["status"] == "completed"
            and stamps[0]["request_sha256"] == r["request_sha256"]
            and stamps[0]["usage"] == r["usage"],
            "Check missing response or retry charges before release",
        )
        times[j["id"]] = stamps[0]["submitted"]
        require(all(r[k] == v for k, v in primary(r["text"], tok).items()), "Broken primary")
        check_view(r, short64[r["id"]])
        require(
            all(caches[n]["scores"][r["view_sha256"]] == r["scores"][n] for n in SPECS),
            "Detached detector scores",
        )
    require(len(ids) == 640, "Wrong number of receipts")
    early = read_json(REPORTS["pilot"] / "results/scored.json")
    delta = []
    changes = 0
    for b, r in zip(early, subset(rows, "pilot"), strict=True):
        require(all(r[k] == v for k, v in b.items() if k != "scores"), "Pilot output changed")
        for name, spec in SPECS.items():
            x, y = (row["scores"][name] * spec["sign"] for row in (b, r))
            delta.append(abs(x - y))
            t = spec["operating_points"][b["domain"]]["threshold"]
            changes += int((x > t) != (y > t))
    require(max(delta) < 1e-5 and changes == 0, "Investigate pilot score drift")
    trace = dict(
        receipts=len(ids),
        score_checks=len(rows) * len(SPECS),
        short_checks=(len(rows) + len(people64)) * len(SPECS),
        controls={name: blob["control"]["max_abs_error"] for name, blob in caches.items()},
        pilot=dict(
            n=len(delta),
            delta_max=max(delta),
            mismatched=sum(x != 0 for x in delta),
            changed_decisions=changes,
        ),
        short_token_counts={
            k: sum(r["full_tokens"] < 64 for r in data.values())
            for k, data in [("humans", people64), ("machine", short64)]
        },
    )
    for g in ("pilot", "rest", "all"):
        part = subset(rows, g)
        start = datetime.fromisoformat(min(times[r["id"]] for r in part)).astimezone(CST)
        end = datetime.fromisoformat(max(r["received"] for r in part)).astimezone(CST)
        trace["usage_" + g] = dict(
            usage(part),
            start=start.isoformat(),
            end=end.isoformat(),
            elapsed=(end - start).total_seconds(),
            models={m: usage([r for r in part if r["target_model"] == m]) for m in MODELS},
        )
    return trace


def rest_report(a, rows, full):
    """Rest uses existing scores, with its own question set, bootstrap and quality checks."""
    jobs = subset(checked_jobs(a), "rest")
    folder = REPORTS["rest"]
    rest = subset(rows, "rest")
    parent = read_json(REPORTS["all"] / "plan.json")
    record = dict(
        parent,
        route="cross",
        n_per_domain=35,
        questions=group_ids("rest"),
        first_question_number=6,
        declared_calls=560,
        unique_requests=560,
        derived_from=digest(parent),
        assignments=[{k: v for k, v in j.items() if k != "payload"} for j in jobs],
    )
    save_once(folder / "plan.json", record)
    ref = analyze(a, "cross", 35, rest, start=5)
    ref.update(
        plan_sha256=digest(record),
        scored_sha256=digest(rest),
        versions=full["versions"],
        device=full["device"],
        score_source_sha256=full["scored_sha256"],
    )
    qc = evaluate(a, rest)
    require(len(rest) == 560, "Missing paired revisions")
    export_results(folder, ref, qc, rest, a)
    return ref


def quality(a, rows, details, group):
    part = subset(rows, group)
    out = {}
    for target in NAMES:
        chosen = [r for r in part if r["variant"] == target]
        qc = [details[r["id"]] for r in chosen]
        flags = Counter(f for x in qc for f in x["flags"])
        out[target] = dict(
            n=len(qc),
            over128=sum(r["truncated"] for r in chosen),
            copy=sum(x["same_text"] for x in qc),
            edit=fmean(x["word_edit_fraction"] for x in qc),
            within70to90=sum(x["within_70_90"] for x in qc),
            features={k: fmean(x["target"][k] for x in qc) for k in qc[0]["target"]},
            flags=dict(flags),
        )
    diagonal = [r for r in part if r["model"] == r["target_model"]]
    identical = 0
    flips = Counter()
    for r in diagonal:
        orig = a.ai[r["domain"], r["model"], r["task_id"], r["seed"], "M"]
        identical += int(orig["text"] == r["text"])
        for name, spec in SPECS.items():
            t = spec["operating_points"][r["domain"]]["threshold"]
            x, y = (item["scores"][name] * spec["sign"] > t for item in (orig, r))
            flips[name] += int(x != y)
    out["repeat"] = dict(diagonal=len(diagonal), unchanged=identical, decision_changes=dict(flips))
    index = {
        tuple(r[k] for k in ("domain", "task_id", "model", "seed", "variant")): details[r["id"]]
        for r in part
    }
    gids = group_ids(group)
    rng = np.random.default_rng(320512)
    samples = [rng.integers(0, len(gids[d]), (10000, len(gids[d]))) for d in DOMAINS]
    out["paired"] = {}
    for field in ("mean_word", "mean_sentence", "words", "ari", "word_edit_fraction"):

        def fetch(key, field=field):
            x = index[key]
            return x[field] if field == "word_edit_fraction" else x["target"][field]

        delta = np.array(
            [
                [
                    [
                        fetch((d, q, m, s, "Q")) - fetch((d, q, m, s, "DS"))
                        for m, s in product(MODELS, SEEDS)
                    ]
                    for q in gids[d]
                ]
                for d in DOMAINS
            ]
        )
        means = delta.mean(axis=2)
        boot = np.vstack([m[t].mean(axis=1) for m, t in zip(means, samples)]).mean(axis=0)
        out["paired"][field] = dict(
            estimate=float(delta.mean()),
            ci95=np.quantile(boot, [0.025, 0.975]).tolist(),
            positive=int((delta > 1e-10).sum()),
            negative=int((delta < -1e-10).sum()),
        )
    return out


def extras(summary):
    for g, record in summary.items():
        out = Counter()
        for d, groups in record["domains"].items():
            for det, obj in groups.items():
                effects = obj["effects"]
                r = effects[R]["auroc"]
                x = r["estimate"]
                source = effects[S]["auroc"]["estimate"]
                out["positive"] += int(x > 1e-12)
                out["ci_positive"] += int(r["ci95"][0] > 1e-12)
                out["ci_negative"] += int(r["ci95"][1] < -1e-12)
                out["both_seeds_positive"] += int(min(r["seed"]) > 1e-12)
                out["all_loo_positive"] += int(r["loomin"] > 1e-12)
                out["greater_abs_source"] += int(abs(x) > abs(source) + 1e-12)
                out["dominance_both_ci"] += int(
                    min(effects[k]["auroc"]["ci95"][0] for k in ("C - B", "A - D")) > 1e-12
                )
                out["short_positive"] += int(obj["short"]["estimate"] > 1e-12)
                out["short_ci_positive"] += int(obj["short"]["ci95"][0] > 1e-12)
                out["direction_switch"] += int(obj["short"]["estimate"] * x < -1e-12)
                out["fnr_positive"] += int(effects[R]["fnr"]["estimate"] > 1e-12)
                out["fnr_negative"] += int(effects[R]["fnr"]["estimate"] < -1e-12)
                if g == "rest":
                    out["simultaneous_positive"] += int(r["simultaneous95"][0] > 1e-12)
                if d == "ASQA" and CUT in record["ids"][d]:
                    n = len(record["ids"][d])
                    index = record["ids"][d].index(CUT)
                    obj["omit_cut"] = {
                        m: (n * q["estimate"] - q["contributions"][index]) / (n - 1)
                        for m, q in effects[R].items()
                    }
        record["counts"] = dict(out)
        print(g, dict(out))


def output_table(report):
    rows = []
    for group in GROUPS:
        for d, names in report[group]["domains"].items():
            for name, obj in names.items():
                effects = dict(
                    obj["effects"],
                    R_64={"auroc": obj["short"]},
                    R_64_minus_128={"auroc": obj["difference"]},
                )
                for k, metrics in effects.items():
                    for metric, v in metrics.items():
                        scale = 1 if metric == "mean_signed_score" else 100
                        sim = v.get("simultaneous95")
                        rows.append(
                            dict(
                                group=group,
                                domain=d,
                                detector=name,
                                effect=k,
                                metric=metric,
                                unit="native" if scale == 1 else "pp",
                                value=v["estimate"] * scale,
                                low=v["ci95"][0] * scale,
                                high=v["ci95"][1] * scale,
                                seed1729=v["seed"][0] * scale,
                                seed2718=v["seed"][1] * scale,
                                loo_min=v["loomin"] * scale,
                                loo_max=v["loomax"] * scale,
                                n_positive=v["positive_q"],
                                n_negative=v["negative_q"],
                                n_zero=v["ties"],
                                simultaneous_low=sim[0] * scale if sim else None,
                                simultaneous_high=sim[1] * scale if sim else None,
                            )
                        )
    require(len(rows) == 1044, "Missing comparison")
    with (OUT / "contrasts.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        w = csv.DictWriter(stream, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    a = Archive()
    freeze()
    jobs = checked_jobs(a)
    folder = REPORTS["all"] / "results"
    rows = read_json(folder / "scored.json")
    full = read_json(folder / "metrics.json")
    require(
        full["scored_sha256"] == digest(rows)
        and full["plan_sha256"] == digest(read_json(folder.parent / "plan.json")),
        "Wrong primary run",
    )
    short = banks(a, rows)
    trace = validate(a, jobs, rows, short)
    refs = {
        "all": full,
        "pilot": read_json(REPORTS["pilot"] / "results/metrics.json"),
        "rest": rest_report(a, rows, full),
    }
    summary = {}
    for group in GROUPS:
        path = REPORTS[group] / "results"
        part = subset(rows, group)
        saved = read_json(path / "scored.json")
        require(
            refs[group]["scored_sha256"] == digest(saved)
            and refs[group]["plan_sha256"] == digest(read_json(path.parent / "plan.json")),
            "Metrics hashes",
        )
        require(
            list(paired_changes(a, saved)) == read_json(path / "paired_changes.json"), "Wrong changes"
        )
        qc = read_json(path / "quality.json")
        require(qc == evaluate(a, saved), "Wrong quality archive")
        result = cohort(a, rows, refs[group], group, short)
        result["quality"] = quality(a, part, qc["details"], group)
        result["metrics_sha256"] = file_sha(path / "metrics.json")
        summary[group] = result
    extras(summary)
    report = dict(**summary, shift=compare_cohorts(a, rows, summary), trace=trace)
    output_table(report)
    atomic_json(OUT / "summary.json", report)
    print("New calls", trace["usage_rest"], flush=True)


if __name__ == "__main__":
    main()
