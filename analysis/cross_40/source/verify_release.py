"""Check local delivery, no inference or provider access."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen import DELIVERY, HERE, OUT, PILOT, REPORTS, ROOT

import csv
import json
import re
from urllib.parse import unquote
from project import Archive, MODELS, SEEDS, SPECS, file_sha, require
from finding_tables import tables
from workflow import atomic_json, read_json

STYLE = ROOT / "experiments/style_v2"


def links(files):
    count = 0
    for doc in files:
        text = doc.read_text(encoding="utf-8-sig")
        refs = (
            re.findall(r'href="([^"]+)"', text)
            if doc.suffix == ".html"
            else re.findall(r"\]\(([^)]+)\)", text)
        )
        for link in refs:
            if link.startswith(("http://", "https://")):
                continue
            path, _, anchor = link.partition("#")
            dest = (doc.parent / unquote(path)).resolve() if path else doc
            require(
                dest.is_relative_to(ROOT) and dest.exists(),
                f"Missing link from {doc.name} to {link}",
            )
            if anchor and dest.suffix == ".html":
                require(
                    'id="' + anchor + '"' in dest.read_text(encoding="utf8"),
                    "Missing anchor " + link,
                )
            count += 1
    return count


def payload(path, control):
    s = path.read_text(encoding="utf8")
    require(
        not any(
            t in s
            for t in ["provider_id", "DASHSCOPE_API_KEY", "api_key", "__DATA__", "__PAYLOAD__"]
        ),
        "Check data isolation",
    )
    pattern = (
        rf'<script\b(?=[^>]*\bid="{re.escape(control)}")(?=[^>]*\btype="application/json")[^>]*>'
    )
    matches = list(re.finditer(pattern, s))
    require(len(matches) == 1, f"Expected one JSON block in {path.name}")
    return json.loads(s[matches[0].end() :].split("</script>", 1)[0])


def compare_cases(view, archive):
    records = read_json(REPORTS["all"] / "results/scored.json")
    by_id = {(r["domain"], r["model"], r["task_id"], r["seed"], r["variant"]): r for r in records}
    require(len(by_id) == len(records) == 640, "Incomplete record index")
    for d, ids in archive.ids.items():
        for i, (q, row) in enumerate(zip(ids, view["questions"][d], strict=True), 1):
            require(
                row["text"] == archive.questions[d][q]["question"] and row["number"] == i,
                "Question drift",
            )
            for model, label in zip(MODELS, ("Q", "DS"), strict=True):
                for seed in SEEDS:
                    key = (d, model, q, seed)
                    block = row["cases"][label + str(seed)]
                    require(
                        block["issues"] == archive.ai[*key, "M"]["review"]["accepted_issues"],
                        "Incorrect review",
                    )
                    for k in ("draft", "Q", "DS"):
                        src = archive.ai[*key, "D"] if k == "draft" else by_id.pop((*key, k))
                        dst = block[k]
                        require(
                            all(dst[f] == src[f] for f in ("text", "view", "finish"))
                            and dst["words"] == len(src["text"].split()),
                            "Answer mismatch",
                        )
                        require(
                            dst["scores"]
                            == {n: src["scores"][n] * s["sign"] for n, s in SPECS.items()},
                            "Score mismatch",
                        )
    require(not by_id, "Someone is missing from the dashboard")


def main():
    previous = read_json(PILOT / "validation.json")["sha256"]
    require(all(file_sha(ROOT / p) == h for p, h in previous.items()), "Old pilot changed")
    files = [
        ROOT / p
        for p in ("README.md", "WORKSPACE_PATHS.md", "RUNBOOK_ZH.md", "verification/REPORT_ZH.md")
    ]
    files += list(HERE.glob("*.md")) + list(DELIVERY.glob("*.md")) + [DELIVERY / "CROSS.html"]
    files.extend([STYLE / "README.md", STYLE / "deliverables/CHECKS.html"])
    for g in ("rest", "all"):
        files.append(REPORTS[g] / "deliverables/REPORT.html")
    summary = read_json(OUT / "summary.json")
    view = payload(DELIVERY / "CROSS.html", "data")
    require(all(view[k] == v for k, v in summary.items()), "Stale HTML")
    findings = (DELIVERY / "FINDINGS_ZH.md").read_text(encoding="utf8")
    for table in tables(summary, view["names"]):
        require(findings.count(table) == 1, "Findings table differs from summary")
    cases = [
        x for domain in view["questions"].values() for q in domain for x in q["cases"].values()
    ]
    require(len(cases) == 320 and sum("note" in c for c in cases) == 13, "Missing fixed-pair notes")
    require(sum(c["draft"]["finish"] != "stop" for c in cases) == 1, "Unexpected truncation")
    original = Archive()
    compare_cases(view, original)
    n = 0
    for g, base in REPORTS.items():
        require(
            file_sha(base / "results/metrics.json") == summary[g]["metrics_sha256"],
            "Changed metrics",
        )
        refs = read_json(base / "results/metrics.json")

        def count_ci(x):
            return (
                (int("ci95" in x) + sum(count_ci(v) for v in x.values()))
                if isinstance(x, dict)
                else 0
            )

        require(count_ci(refs) == summary[g]["verified_intervals"] == 1158, "Interval count drift")
        n += count_ci(refs)
    expected = {}
    for g in REPORTS:
        for domain, detectors in summary[g]["domains"].items():
            for name, x in detectors.items():
                for effect, metrics in x["effects"].items():
                    for metric, values in metrics.items():
                        expected[g, domain, name, effect, metric] = values
                expected[g, domain, name, "R_64", "auroc"] = x["short"]
                expected[g, domain, name, "R_64_minus_128", "auroc"] = x["difference"]
    with (OUT / "contrasts.csv").open(encoding="utf-8-sig", newline="") as fh:
        flat = list(csv.DictReader(fh))
    for row in flat:
        key = tuple(row[k] for k in ("group", "domain", "detector", "effect", "metric"))
        obj = expected.pop(key)
        scale = 100 if key[-1] != "mean_signed_score" else 1
        values = [obj["estimate"], *obj["ci95"], *obj["seed"], obj["loomin"], obj["loomax"]]
        cols = ["value", "low", "high", "seed1729", "seed2718", "loo_min", "loo_max"]
        if "simultaneous95" in obj:
            values.extend(obj["simultaneous95"])
            cols.extend(["simultaneous_low", "simultaneous_high"])
        require(
            all(abs(scale * x - float(row[c])) < 1e-11 for c, x in zip(cols, values, strict=True)),
            "CSV drift",
        )
    require(not expected and len(flat) == 1044, "Wrong CSV size")
    style = payload(STYLE / "deliverables/CHECKS.html", "payload")
    archive = {r["id"]: r for r in read_json(ROOT / "experiments/style/n05/results/scored.json")}
    require(
        style["overall"] == read_json(STYLE / "n05/results/replay.json")["overall"], "Stale replay"
    )
    for row in style["items"]:
        text = archive.pop(row["id"])["text"]
        key = tuple(row[k] for k in ("domain", "model", "task_id", "seed", "source"))
        require(
            " ".join(s for _, s in row["before"]) == " ".join(original.ai[key]["text"].split()),
            "Alignment changed input words",
        )
        require(
            " ".join(s for _, s in row["after"]) == " ".join(text.split()),
            "Alignment changed words",
        )
    require(not archive, "Missing Style items")
    data = dict(
        local_links=links(files),
        intervals=n,
        unchanged_pilot_files=len(previous),
        csv_rows=len(flat),
        inspected_cases=len(cases),
        style_replayed=len(style["items"]),
        findings_table_rows=36,
    )
    print(data)
    paths = set(files)
    for folder in (HERE, STYLE, REPORTS["rest"], REPORTS["all"], ROOT / "skills/style_v2"):
        for p in folder.rglob("*"):
            if (
                p.is_file()
                and p.suffix in (".json", ".html", ".md", ".py", ".csv")
                and p != OUT / "validation.json"
            ):
                if "review" not in p.parts or p.suffix == ".html":
                    paths.add(p)
    paths.update(
        ROOT / p
        for p in (
            "v32.py",
            "style_v2.py",
            "source/style_controls.py",
            "source/style.py",
            "source/style_batch.py",
            "source/writing.py",
            "source/project.py",
            "verification/test_style_unified.py",
            "source/statistics_v32.py",
            "source/report.py",
            "verification/test_style_v2.py",
        )
    )
    data["sha256"] = {p.relative_to(ROOT).as_posix(): file_sha(p) for p in sorted(paths)}
    atomic_json(OUT / "validation.json", data)
    print("Hashed files", len(paths))


if __name__ == "__main__":
    main()
