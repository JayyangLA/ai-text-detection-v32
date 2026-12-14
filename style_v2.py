"""Separate, versioned Style pilot. Only the explicit run command can submit requests."""

import argparse
import os
import sys
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path

os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent / "source"))

from execution import Ledger, save_once
from project import MODELS, ROOT, SEEDS, Archive, file_sha, require, selected
from quality import evaluate
from report import export_results
from review import kit, summarize_ratings
from scoring import score, versions
from statistics_v32 import analyze
from style_controls import (
    PROMPTS,
    SETTINGS,
    SPEC,
    VERSION,
    replay,
    request,
    run_assignment,
)
from workflow import atomic_json, digest, read_json
from writing import STYLES

EXP = SETTINGS.parent
PILOT = EXP / "n05"
LOCAL = ROOT / "local/style_v2"
ORIGINAL = ROOT / "experiments/style/n05/results"


def source_for(a, j):
    return a.ai[tuple(j[k] for k in ("domain", "model", "task_id", "seed", "source"))]


def assignments(a):
    rows = []
    for d, ids in selected(5).items():
        for q, m, s, c, v in product(ids, MODELS, SEEDS, ("D", "M"), STYLES):
            base = a.ai[d, m, q, s, c]
            payload = request(base["text"], v, s)
            job = dict(
                protocol=VERSION,
                route="style",
                domain=d,
                task_id=q,
                model=m,
                seed=s,
                source=c,
                source_sha256=base["text_sha256"],
                source_finish=base["finish"],
                variant=v,
                target_model=SPEC["model"],
                first_sha256=digest(payload),
            )
            rows.append(dict(job, id=digest(job)))
    require(len(rows) == len({r["id"] for r in rows}) == 240, "Incomplete pilot")
    return sorted(rows, key=lambda j: digest(["style.2.order", j["id"]]))


def plan(a, folder=PILOT):
    jobs = assignments(a)
    files = [
        SETTINGS,
        *sorted(PROMPTS.glob("*.md")),
        ROOT / "source/style_controls.py",
        ROOT / "source/quality.py",
        ROOT / "source/writing.py",
    ]
    obj = dict(
        version=VERSION,
        questions=selected(5),
        settings=SPEC,
        first_calls=len(jobs),
        max_total_calls=2 * len(jobs),
        first_payloads=len({j["first_sha256"] for j in jobs}),
        hashes={p.relative_to(ROOT).as_posix(): file_sha(p) for p in files},
        jobs=jobs,
    )
    save_once(folder / "plan.json", obj)
    examples = []
    for style in STYLES:
        sample = next(
            j
            for j in jobs
            if j["variant"] == style
            and j["domain"] == "ASQA"
            and j["task_id"] == a.ids["ASQA"][0]
            and j["model"] == MODELS[0]
            and j["source"] == "D"
            and j["seed"] == SEEDS[0]
        )
        payload = request(source_for(a, sample)["text"], style, sample["seed"])
        require(digest(payload) == sample["first_sha256"], "Example drift")
        examples.append(dict(style=style, request=payload))
    save_once(folder / "example_requests.json", examples)
    return obj


def counts(checks):
    reasons = Counter(x for item in checks for x in item["reasons"])
    return dict(
        n=len(checks),
        words_ok=sum(c["words_ok"] for c in checks),
        would_repair=sum(c["repair"] for c in checks),
        reasons=dict(sorted(reasons.items())),
        name_review=sum(any(c["name_review"].values()) for c in checks),
    )


def old_outputs(a, folder=PILOT):
    """Retrospective rule audit only. Do not treat flagged outputs as hypothetically fixed."""
    old = read_json(ORIGINAL / "scored.json")
    require(digest(old) == read_json(ORIGINAL / "metrics.json")["scored_sha256"], "Old scores changed")
    slots = {
        (j["domain"], j["model"], j["task_id"], j["seed"], j["source"], j["variant"])
        for j in assignments(a)
    }
    records = []
    by_parent = defaultdict(list)
    for row in old:
        k = tuple(row[x] for x in ("domain", "model", "task_id", "seed", "source", "variant"))
        require(k in slots, "Unknown or duplicate Style source")
        slots.remove(k)
        src = source_for(a, row)
        require(
            src["text_sha256"] == row["source_sha256"]
            and digest(row["text"].encode()) == row["text_sha256"],
            "Changed Style input or output",
        )
        check = replay(src["text"], row)
        rec = {x: row[x] for x in ("id", "domain", "model", "task_id", "seed", "source", "variant")}
        records.append(dict(**rec, **check))
        by_parent[k[:-1]].append(check)
    require(not slots and len(by_parent) == 80, "Unpaired old versions")
    groups = {v: counts([r for r in records if r["variant"] == v]) for v in STYLES}
    out = dict(
        mode="retrospective_v1_checks_only",
        schema=VERSION,
        new_generations=0,
        groups=groups,
        overall=counts(records),
        parents=len(by_parent),
        all_within=sum(all(x["words_ok"] for x in triple) for triple in by_parent.values()),
        details=records,
    )
    atomic_json(folder / "results/replay.json", out)
    print(out["overall"], out["groups"])
    return out


def process(a, manifest, ledger, mode, folder=PILOT):
    """One deterministic pass in assignment order. The same function reconstructs from disk."""
    require(mode in ("run", "status", "collect"), "Unknown mode")
    histories = {}
    selected_rows = {"first": [], "final": []}
    stats = Counter()

    class Missing(Exception):
        pass

    def send(payload, slot):
        if mode == "run":
            return ledger.send(payload, slot)
        saved = ledger.cached(payload, slot)
        if not saved:
            raise Missing
        return saved

    for job in manifest["jobs"]:
        src = source_for(a, job)
        try:
            step = run_assignment(src["text"], job["variant"], job["seed"], job["id"], send)
        except Missing:
            if mode == "collect":
                raise ValueError(
                    "Incomplete first or repair stage. No partial treatment estimates."
                ) from None
            stats["pending_assignments"] += 1
            continue
        history = step["history"]
        require(history[0]["request_sha256"] == job["first_sha256"], "Changed first request")
        histories[job["id"]] = step
        stats["complete"] += 1
        stats["repairs"] += len(history) - 1
        stats["unresolved"] += int(step["unresolved"])
        for label, k in (("first", 0), ("final", -1)):
            stage = history[k]
            response = stage["response"]
            selected_rows[label].append(
                dict(
                    **job,
                    **response,
                    stage=stage["stage"],
                    request_sha256=stage["request_sha256"],
                    text_sha256=digest(response["text"].encode()),
                )
            )
        if mode == "run" and stats["complete"] % 10 == 0:
            print(dict(stats), "submitted", ledger.attempts, flush=True)
    if mode == "status":
        return dict(stats)
    require(len(histories) == manifest["first_calls"] == 240, "Missing assignments")
    stages = [item for step in histories.values() for item in step["history"]]
    require(len({s["slot"] for s in stages}) == len(stages), "Overlapping response slots")
    summary = dict(stats)
    summary.update(
        requests=len(stages),
        usage=dict(sum((Counter(t["response"]["usage"]) for t in stages), Counter())),
    )
    for name, idx in (("first", 0), ("final", -1)):
        summary[name] = {
            v: counts(
                [
                    histories[j["id"]]["history"][idx]["checks"]
                    for j in manifest["jobs"]
                    if j["variant"] == v
                ]
            )
            for v in STYLES
        }
    atomic_json(
        folder / "results/steps.json",
        dict(plan_sha256=digest(manifest), summary=summary, histories=histories),
    )
    if mode == "run":
        return dict(summary, submitted=ledger.attempts, reused=ledger.hits)
    return selected_rows


def export(a, manifest, rows, label, folder=PILOT, device=None, *, forms=False):
    path = folder / label
    qc = evaluate(a, rows)
    atomic_json(path / "results/quality.json", qc)
    sizes = kit(a, rows, path / "review") if forms else {"records": len(rows)}
    if device:
        scored = score(a, rows, path / "results", device)
        metrics = analyze(a, "style", 5, scored)
        metrics.update(
            protocol=VERSION,
            selection=label,
            plan_sha256=digest(manifest),
            scored_sha256=digest(scored),
            versions=versions(),
            device=device,
        )
        export_results(path, metrics, qc, scored, a)
    return sizes


def main():
    parser = argparse.ArgumentParser(description="v32 · Style 2 独立五题质量试验")
    cmds = parser.add_subparsers(dest="command", required=True)
    for op in ("plan", "replay", "status", "quality"):
        sub = cmds.add_parser(op)
        if op == "quality":
            sub.add_argument("--forms", action="store_true")
    live = cmds.add_parser("run", help="按任务执行初次改写及至多一次纠偏，会产生费用")
    live.add_argument("--live", action="store_true", required=True)
    live.add_argument("--max-calls", required=True, type=int)
    live.add_argument("--retry", action="store_true")
    sub = cmds.add_parser("evaluate")
    sub.add_argument("--forms", action="store_true")
    sub.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    ratings = cmds.add_parser("ratings")
    ratings.add_argument("--selection", choices=("first", "final"), required=True)
    ratings.add_argument("--file", required=True, type=Path)
    args = parser.parse_args()
    a = Archive()
    record = plan(a)
    op = args.command
    if op == "plan":
        print({k: record[k] for k in ("version", "first_calls", "first_payloads", "max_total_calls")})
    elif op == "replay":
        old_outputs(a)
    elif op == "ratings":
        print(summarize_ratings(PILOT / args.selection / "review", args.file))
    elif op in ("status", "run"):
        limit = getattr(args, "max_calls", 0)
        if op == "run":
            require(args.live and 0 < limit <= record["max_total_calls"], "Expected explicit call cap")
        client = Ledger(LOCAL, limit, retry=getattr(args, "retry", False))
        print(process(a, record, client, op))
    else:
        rows = process(a, record, Ledger(LOCAL), "collect")
        for label, versions_ in rows.items():
            print(label, export(a, record, versions_, label, device=getattr(args, "device", None), forms=args.forms))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError) as exc:
        raise SystemExit(str(exc))
