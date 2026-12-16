"""Controlled batch storage, historical plan verification and paired exports."""

from collections import Counter, defaultdict

from execution import save_once
from project import DOMAINS, MODELS, ROOT, SEEDS, file_sha, require, selected
from quality import evaluate
from report import export_results
from review import kit
from scoring import score, versions
from statistics_v32 import analyze
from style_controls import (
    PROMPTS,
    SETTINGS,
    SPEC,
    VERSION,
    replay,
)
from workflow import atomic_json, digest, read_json
from style import STYLES, assignments, request, rewrite

EXP = SETTINGS.parent
PILOT = EXP / "n05"
LOCAL = ROOT / "local/style_v2"
ORIGINAL = ROOT / "experiments/style/n05/results"


def source_for(a, j):
    return a.ai[tuple(j[k] for k in ("domain", "model", "task_id", "seed", "source"))]


# Exact canonical digest of the released, pre-refactor pilot. Historical source
# hashes describe the original run. New plans always freeze the current code.
PILOT_DIGEST = "accbbc9a19b7b78d862ed7e784b4bd4274accb3f8c0a463ea98d444465525c33"


def plan(a, folder=PILOT, *, n=5):
    jobs = assignments(a, n)
    files = [
        SETTINGS,
        *sorted(PROMPTS.glob("*.md")),
        ROOT / "source/style_controls.py",
        ROOT / "source/quality.py",
        ROOT / "source/writing.py",
        ROOT / "source/style.py",
        ROOT / "source/style_batch.py",
    ]
    obj = dict(
        version=VERSION,
        questions=selected(n),
        settings=SPEC,
        first_calls=len(jobs),
        max_total_calls=2 * len(jobs),
        first_payloads=len({j["first_sha256"] for j in jobs}),
        hashes={p.relative_to(ROOT).as_posix(): file_sha(p) for p in files},
        jobs=jobs,
    )
    path = folder / "plan.json"
    existing = read_json(path) if path.exists() else None
    if existing is not None and digest(existing) == PILOT_DIGEST:
        # Compare every job, setting and prompt, preserving the recorded provenance.
        hashes = obj["hashes"].copy()
        for name in ("style.py", "style_batch.py"):
            del hashes["source/" + name]
        for name in ("writing.py", "style_controls.py"):
            key = "source/" + name
            hashes[key] = existing["hashes"][key]
        require(dict(obj, hashes=hashes) == existing, "Historical Style plan drift")
        obj = existing
    else:
        save_once(path, obj)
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
            step = rewrite(
                src["text"],
                job["variant"],
                job["seed"],
                job["id"],
                send,
                expected_first=job["first_sha256"],
            )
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
    require(len(histories) == manifest["first_calls"] == len(manifest["jobs"]), "Missing assignments")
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
        metrics = analyze(a, "style", len(manifest["questions"][DOMAINS[0]]), scored)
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
