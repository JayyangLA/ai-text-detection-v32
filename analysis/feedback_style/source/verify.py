"""Verify the local reports, measured results and paired comparisons offline."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (
    ROOT,
    HERE,
    PUB,
    OUT,
    EMPTY,
    V2,
    SPECS,
    file_sha,
    require,
    exact,
    read_json,
    atomic_json,
    frozen,
    prior,
    Archive,
    MODELS,
    FOLDERS,
    index,
)
from publish import dataset, tables
from analysis.cross_40.source.verify_release import links
import json
import csv


def check_table(record, route):
    expected = {}
    for d, dom in record["domains"].items():
        for n, z in dom.get("detectors", dom).items():
            for term, r in z["results"].items():
                for k, o in r.items():
                    expected[d, n, term, k] = [o["estimate"], *o["ci95"], *o.get("simultaneous95", [])]
    with (OUT / (route + ".csv")).open(encoding="utf-8-sig") as f:
        lines = list(csv.reader(f))[1:]
    for row in lines:
        exact([float(x) / 100 for x in row[4:] if x], expected.pop(tuple(row[:4])))
    require(not expected, "Incomplete effect table")
    return len(lines)


def main():
    frozen()
    prior()
    data, notes = dataset()
    page = PUB / "INDEX.html"
    html = json.loads(
        page.read_text(encoding="utf8")
        .split('<script id="data" type="application/json">', 1)[1]
        .split("</script>", 1)[0]
    )
    require(html == data, "Stale interactive results")
    for word in ("provider_id", "api_key", "__CODE__", "__DATA__", "DASHSCOPE_API_KEY"):
        require(word not in page.read_text(encoding="utf8"), "Unresolved label or credential")
    article = (PUB / "FINDINGS_ZH.md").read_text(encoding="utf8")
    for t in tables(data):
        require(article.count(t) == 1, "Changed numeric table")
    require(
        (PUB / "READING_ZH.md").read_text(encoding="utf8").split() == ("\n".join(notes)).split(),
        "Notes drift",
    )
    a = Archive()
    checks = {}
    paid = set()
    for route in ("empty", "style"):
        r = data[route]
        rows = {s: index(read_json(FOLDERS[s] / "results/scored.json")) for s in r["metrics"]}
        for c in r["cases"]:
            d = c["domain"]
            k = (
                d,
                MODELS[("Q", "DS").index(c["model"])],
                a.ids[d][c["number"] - 1],
                c["seed"],
                c["arm"],
            )
            require(c["question"] == a.questions[d][k[2]]["question"], "Wrong question")

            def compare(obj, ref):
                require(all(obj[t] == ref[t] for t in ["text", "view", "finish"]), "Mismatched answer")
                require(
                    obj["scores"] == {n: sp["sign"] * ref["scores"][n] for n, sp in SPECS.items()},
                    "Wrong display score",
                )

            compare(c["original"], a.ai[k])
            if route == "empty":
                require(
                    c["issues"] == a.ai[*k[:-1], "M"]["review"]["accepted_issues"], "Wrong feedback"
                )
            for v, b in c["versions"].items():
                for stage, obj in b.items():
                    ref = rows[stage].pop((*k, v))
                    compare(obj, ref)
                    if (
                        (stage == "empty" and c["issues"])
                        or stage == "first"
                        or (stage == "final" and ref["stage"] == "repair")
                    ):
                        require(ref["provider_id"] not in paid, "Duplicate receipt")
                        paid.add(ref["provider_id"])
        require(not any(rows.values()), "Missing answer")
        checks[route] = dict(
            rows=check_table(r, route),
            intervals=sum(r["checked"].values()),
            cases=len(r["cases"]),
        )
    count = sum(data[k]["usage"]["attempts"] for k in ("empty", "style"))
    require(count == 576 and len(paid) == 575, "Charge mismatch")
    files = [
        ROOT / k
        for k in ["README.md", "WORKSPACE_PATHS.md", "RUNBOOK_ZH.md", "verification/REPORT_ZH.md"]
    ]
    files += list(HERE.glob("*.md")) + list(PUB.glob("*.md")) + [page]
    files += [ROOT / "analysis/deliverables/PROGRESS_ZH.md", ROOT / "experiments/PROTOCOL_ZH.md"]
    files += sorted((ROOT / "experiments").glob("**/deliverables/REPORT.html"))
    files.append(ROOT / "analysis/baseline/deliverables/REPORT.html")
    files.append(ROOT / "analysis/deliverables/README.html")
    files.append(ROOT / "analysis/deliverables/WALKTHROUGH.html")
    checks.update(links=links(files), attempts=count, receipts=len(paid))
    print(checks)
    assets = set(files)
    assets.update((ROOT / "analysis/deliverables").glob("*.svg"))
    assets.update((ROOT / "analysis/source").glob("*.py"))
    assets.add(ROOT / "analysis/source/walkthrough.html")
    for base in (HERE, EMPTY, V2):
        for p in base.rglob("*"):
            if (
                p.is_file()
                and p.suffix in (".json", ".csv", ".md", ".py", ".js", ".cjs", ".html")
                and p != OUT / "validation.json"
                and "private" not in p.name
                and not p.name.startswith("ratings_")
            ):
                if "review" not in p.parts or p.suffix == ".html":
                    assets.add(p)
    checks["sha256"] = {p.relative_to(ROOT).as_posix(): file_sha(p) for p in sorted(assets)}
    atomic_json(OUT / "validation.json", checks)
    print("Files", len(assets))


if __name__ == "__main__":
    main()
