# ruff: noqa: E402
"""No-network pilot through the true file, model, statistics and reporting paths.

Use the unmodified D/M source as the response for every new assignment. The only
durable output is a verification summary, never an experimental result.
"""

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "source"))
sys.path.insert(0, str(ROOT / "verification"))


def isolate(event, args):
    if event == "socket.connect":
        raise RuntimeError("Network access during offline test")
    if event == "open" and isinstance(args[0], (str, bytes)):
        path = Path(os.fsdecode(args[0])).absolute()
        if path.is_relative_to(ROOT.parent.parent) and not path.is_relative_to(ROOT):
            raise RuntimeError("Unexpected workspace read: " + str(path))


sys.addaudithook(isolate)
from execution import Ledger, collect, execute, plan
from project import SPECS, Archive, require
from quality import evaluate
from report import export_results
from review import kit
from scoring import score
from statistics_v32 import analyze
from tests import Offline, replay
from workflow import atomic_json, now
from writing import make_jobs


def main():
    archive = Archive()
    report = dict(
        mode="offline_identity_control",
        stage_checks=replay(archive),
        network=False,
        started=now(),
        pilot={},
        device="cuda",
    )
    with TemporaryDirectory(dir=ROOT / "verification") as tmp:
        ledger = Ledger(Path(tmp) / "private", 342, Offline())
        by_route = {}
        for route in ("cross", "style", "empty"):
            jobs = make_jobs(archive, route, 5)
            folder = Path(tmp) / route
            plan(folder, jobs, 5)
            execute(jobs, ledger)
            by_route[route] = collect(jobs, ledger)
        require(ledger.attempts == 342 and ledger.hits == 58, "Wrong count")
        report.update(simulated_calls=ledger.attempts, reused=ledger.hits)
        rows = sum(by_route.values(), [])
        scored = score(archive, rows, Path(tmp) / "all", "cuda")
        require(scored == score(archive, rows, Path(tmp) / "all", "cuda"), "Inconsistent score cache")
        for route, inputs in by_route.items():
            group = [r for r in scored if r["route"] == route]
            folder = Path(tmp) / route
            qc = evaluate(archive, group)
            require(all(m["same_text"] for m in qc["details"].values()), "Identity control failed")
            blind = kit(archive, group, folder / "review")
            result = analyze(archive, route, 5, group)
            export_results(folder, result, qc, group, archive)
            changes = []
            for r in group:
                base = archive.ai[tuple(r[k] for k in ("domain", "model", "task_id", "seed", "source"))]
                require(r["view"] == base["view"], "Changed primary view")
                changes.extend(abs(base["scores"][key] - r["scores"][key]) for key in SPECS)
            require(max(changes) < 1e-5, "Score drift on identity control")
            for detector in result["detectors"].values():
                for d in detector["domains"].values():
                    for key, effect in d["effects"].items():
                        if (route == "style" and "formal - plain" in key) or key == "interaction":
                            require(
                                effect["auroc"]["estimate"] == 0.0 and effect["fnr"]["estimate"] == 0.0,
                                "Unexpected identity effect",
                            )
            report["pilot"][route] = dict(
                assignments=len(inputs), score_checks=len(changes), max_error=max(changes), blind=blind
            )
    report.update(finished=now())
    atomic_json(ROOT / "verification/results/smoke.json", report)
    print(report)


if __name__ == "__main__":
    main()
