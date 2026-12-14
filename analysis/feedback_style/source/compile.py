"""Build each matched analysis from complete local records, no network or generation."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (
    STAGES,
    SPECS,
    DOMAINS,
    MODELS,
    CODES,
    OUT,
    STYLES,
    Archive,
    parents,
    require,
    atomic_json,
    frozen,
    prior,
    digest,
    read_json,
)
from paired import feedback, style, quality
from checks import load, check_style, check_empty, verify_stats
from quality import compare_text
from statistics import fmean
from collections import Counter
import argparse
import csv


def item(r):
    return dict(
        text=r["text"],
        view=r["view"],
        finish=r["finish"],
        words=len(r["text"].split()),
        scores={n: r["scores"][n] * s["sign"] for n, s in SPECS.items()},
    )


def cases(a, sets, checks=None):
    is_style = checks is not None
    examples = []
    for d in DOMAINS:
        for k in parents(d, is_style):
            _, m, q, s, arm = k
            src = a.ai[k]
            number = a.ids[d].index(q) + 1
            model = CODES[MODELS.index(m)]
            uid = f"{d}/{number}/{model}/{s}/{arm}"
            ex = dict(
                uid=uid,
                domain=d,
                number=number,
                question=a.questions[d][q]["question"],
                model=model,
                seed=s,
                arm=arm,
                original=item(src),
                versions={},
            )
            if not is_style:
                ex["issues"] = a.ai[d, m, q, s, "M"]["review"]["accepted_issues"]
            for v in STYLES if is_style else CODES:
                block = {}
                for stage, idx in sets.items():
                    r = idx[*k, v]
                    z = item(r)
                    if is_style:
                        diag = checks[stage][*k, v]
                        z.update(
                            reasons=diag["reasons"],
                            edits=diag["distance"],
                            limits=diag["limits"],
                            changes=diag["changes"],
                        )
                    block[stage] = z
                ex["versions"][v] = block
            examples.append(ex)
    return examples


def text_changes(a, sets):
    result = {}
    for d in DOMAINS:
        for v in CODES:
            pair = [
                (sets["with"][*k, v], sets["empty"][*k, v])
                for k in parents(d)
                if sets["with"][*k, v]["advice_count"]
            ]
            vdiff = [compare_text(r["text"], s["text"]) for r, s in pair]
            result[d + "/" + v] = dict(
                n=len(pair),
                equal=sum(t["same_text"] for t in vdiff),
                edit=fmean(t["word_edit_fraction"] for t in vdiff),
                flags=dict(Counter(k for t in vdiff for k in t["flags"])),
                with_words=fmean(t["source"]["words"] for t in vdiff),
                empty_words=fmean(t["target"]["words"] for t in vdiff),
            )
    return result


def table(result, route):
    columns = ["domain", "detector", "effect", "metric", "pp", "low", "high", "sim_low", "sim_high"]
    with (OUT / (route + ".csv")).open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(columns)
        for d, group in result["domains"].items():
            for n, c in group.get("detectors", group).items():
                for term, obj in c["results"].items():
                    for metric, t in obj.items():
                        writer.writerow(
                            [
                                d,
                                n,
                                term,
                                metric,
                                100 * t["estimate"],
                                *[100 * v for v in t["ci95"]],
                                *(
                                    [100 * v for v in t["simultaneous95"]]
                                    if "simultaneous95" in t
                                    else ["", ""]
                                ),
                            ]
                        )


def compile_route(route):
    a = Archive()
    is_style = route == "style"
    stages = STAGES if is_style else ("with", "empty")
    sets, rows, refs, details = load(a, stages)
    checks = None
    if is_style:
        usage, checks = check_style(a, sets)
        qa = quality(a, sets, checks, details)
        require(qa["old"]["triples"] == 10, "Style baseline changed")
        print("Joint word compliance", *[qa[s]["triples"] for s in STAGES], flush=True)
        result = style(a, sets)
    else:
        usage = check_empty(a, sets)
        qa = text_changes(a, sets)
        result = feedback(a, sets)
    print("Submitted and returned", usage["attempts"], usage["n"], flush=True)
    result.update(usage=usage, quality=qa, checked={}, metrics={})
    for s in stages:
        if s != "with":
            result["checked"][s] = verify_stats(a, s, rows[s], refs[s], result)
            print("Checked", s, result["checked"][s], flush=True)
        result["metrics"][s] = digest(refs[s])
    local = cases(a, sets, checks)
    result["case_sha256"] = digest(local)
    atomic_json(OUT / (route + "_cases.json"), local)
    atomic_json(OUT / (route + ".json"), result)
    table(result, route)
    print(route, "ready", len(local), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("route", choices=["empty", "style", "both"], nargs="?", default="both")
    args = parser.parse_args()
    frozen()
    prior()
    for r in ["empty", "style"] if args.route == "both" else [args.route]:
        compile_route(r)
    if all((OUT / (r + ".json")).exists() for r in ("empty", "style")):
        n = sum(read_json(OUT / (r + ".json"))["usage"]["attempts"] for r in ("empty", "style"))
        require(n <= 726, "Attempt cap")
        print("Combined attempts", n)
