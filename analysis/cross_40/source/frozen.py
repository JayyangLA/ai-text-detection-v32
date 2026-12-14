"""Cross-40 cohort definitions and offline request checks."""

import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "source"))
sys.path.insert(1, str(ROOT / "analysis/pilot_05/source"))

from execution import Ledger, slot
from project import Archive, MODELS, file_sha, require, selected
from workflow import digest, read_json
from writing import make_jobs, manifest

OUT = HERE / "results"
DELIVERY = HERE / "deliverables"
EXP = ROOT / "experiments/cross"
PILOT = ROOT / "analysis/pilot_05/results"
PLAN_SHA = "6152e7e954f725b9cbea0c5e1acafd23093801d1408537535881bb3e56c72988"
GROUPS = {"pilot": (0, 5), "rest": (5, 40), "all": (0, 40)}
REPORTS = {"pilot": EXP / "n05", "rest": EXP / "rest35", "all": EXP / "n40"}
AUDIT_QUESTIONS = (6, 13, 20, 27, 34, 40)
CUT = "1896169098323658928"
NAMES = ("Q", "DS")


def group_ids(group):
    start, stop = GROUPS[group]
    return {d: qs[start:stop] for d, qs in selected(40).items()}


def subset(records, group):
    ids = group_ids(group)
    chosen = [r for r in records if r["task_id"] in ids[r["domain"]]]
    require(
        len(chosen) == 16 * len(ids["ASQA"]) == len({r["id"] for r in chosen}),
        "Wrong or repeated cohort",
    )
    return chosen


def checked_jobs(a):
    whole = make_jobs(a, "cross", 40)
    full = EXP / "n40/plan.json"
    require(
        file_sha(full) == PLAN_SHA and manifest(whole, 40) == read_json(full), "40-question plan drift"
    )
    early = subset(whole, "pilot")
    require(
        early == make_jobs(a, "cross", 5) and manifest(early, 5) == read_json(EXP / "n05/plan.json"),
        "Pilot job mismatch",
    )
    old = {r["id"]: r for r in read_json(EXP / "n05/results/scored.json")}
    ledger = Ledger(ROOT / "local/experiments")
    for j in early:
        r = ledger.cached(j["payload"], slot(j))
        require(r and all(old[j["id"]][k] == v for k, v in r.items()), "Pilot cache mismatch")
    paired = defaultdict(list)
    for j in whole:
        payload = j["payload"]
        require(
            j["request_sha256"] == digest(payload)
            and j["source"] == "D"
            and j["seed"] == payload["seed"]
            and j["reviewer"] == j["model"],
            "Wrong request",
        )
        key = tuple(j[k] for k in ("domain", "model", "task_id", "seed"))
        review = a.ai[*key, "M"]["review"]
        require(
            j["advice_count"] == len(review["accepted_issues"])
            and j["source_sha256"] == a.ai[*key, "D"]["text_sha256"],
            "Input drift",
        )
        paired[key].append(j)
    require(
        len(paired) == 320 and len({j["request_sha256"] for j in whole}) == 640, "Unexpected duplicates"
    )
    for pair in paired.values():
        require(
            len(pair) == 2
            and {r["target_model"] for r in pair} == set(MODELS)
            and len({digest({k: v for k, v in j["payload"].items() if k != "model"}) for j in pair})
            == 1,
            "Pair not isolated",
        )
    return whole


def freeze():
    a = Archive()
    jobs = checked_jobs(a)
    report = {
        "plan_sha256": PLAN_SHA,
        "analysis_plan_sha256": file_sha(HERE / "PLAN_ZH.md"),
        "cohorts": {},
    }
    for group in GROUPS:
        part = subset(jobs, group)
        flags = [j["id"] for j in part if j["source_finish"] != "stop"]
        require(
            len(flags) == (0 if group == "pilot" else 2)
            and all(j["task_id"] == CUT for j in part if j["id"] in flags),
            "Wrong truncation",
        )
        report["cohorts"][group] = dict(
            questions=group_ids(group),
            jobs=len(part),
            pairs=len(part) // 2,
            by_model=dict(Counter(j["target_model"] for j in part)),
            advice_pairs=sum(j["advice_count"] > 0 for j in part) // 2,
            affected_by_source_truncation=flags,
            assignment_ids_sha256=digest([j["id"] for j in part]),
        )
    from execution import save_once

    save_once(OUT / "cohorts.json", report)
    for k, v in report["cohorts"].items():
        print(k, v["jobs"], v["pairs"], v["advice_pairs"], "with advice")


if __name__ == "__main__":
    freeze()
