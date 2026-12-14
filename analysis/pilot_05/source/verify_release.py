"""Validate pilot files offline. No generator calls and no detector inference."""

import csv
import json
import math
import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[3] / "source"))

from build_report import DELIVERY, table_data
from preflight import HERE, OUT
from project import DOMAINS, MODELS, ROOT, SPECS, Archive, file_sha, require, selected
from scoring import config_for, load_view_tokenizer
from workflow import atomic_json, digest, read_json


def check_links():
    docs = [
        ROOT / name
        for name in ("README.md", "WORKSPACE_PATHS.md", "RUNBOOK_ZH.md", "verification/REPORT_ZH.md")
    ]
    docs.extend(HERE.glob("*.md"))
    docs.extend(DELIVERY.glob("*.md"))
    docs.append(DELIVERY / "PILOT.html")
    count = 0
    for file in docs:
        content = file.read_text(encoding="utf-8-sig")
        links = (
            re.findall(r'href="([^"]+)"', content)
            if file.suffix == ".html"
            else re.findall(r"\]\(([^)]+)\)", content)
        )
        for link in links:
            if link.startswith(("https://", "http://")):
                continue
            path, _, fragment = link.partition("#")
            target = (file.parent / unquote(path)).resolve() if path else file
            require(target.is_relative_to(ROOT) and target.exists(), f"{file.name}: broken link {link}")
            if fragment and target.suffix == ".html":
                require(
                    ('id="' + fragment + '"') in target.read_text(encoding="utf8"),
                    f"Missing section {link}",
                )
            count += 1
    return count


def check_report(data):
    page = (DELIVERY / "PILOT.html").read_text(encoding="utf8")
    payload = page.split('<script type="application/json" id="data">', 1)[1].split("</script>", 1)[0]
    require(json.loads(payload) == json.loads(json.dumps(data, allow_nan=False)), "Dashboard stale")
    require(
        all(k not in page for k in ("provider_id", "api_key", "DASHSCOPE_API_KEY", "__DATA__")),
        "Private metadata or missing data",
    )
    expected = {
        (r, d, n, k, m): x
        for r in ("cross", "style")
        for d, groups in data[r]["effects"].items()
        for n, items in groups.items()
        for k, obj in items.items()
        for m, x in obj.items()
    }
    with (OUT / "effects.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        t = expected.pop(tuple(row[k] for k in ("route", "domain", "detector", "contrast", "metric")))
        values = [
            t["estimate"],
            *t["ci95"],
            *t["seed"],
            min(t["leave_one_out"]),
            max(t["leave_one_out"]),
        ]
        keys = (
            "delta_pp",
            "ci_low_pp",
            "ci_high_pp",
            "seed1729_pp",
            "seed2718_pp",
            "loo_min_pp",
            "loo_max_pp",
        )
        require(
            all(abs(100 * v - float(row[k])) < 1e-10 for k, v in zip(keys, values, strict=True)),
            "CSV mismatch",
        )
        require(
            row["same_sign_loo"] == str(t["same_sign_loo"])
            and float(row["sign_flip_tail"]) == t["sign_flip_tail"],
            "Wrong robustness marker",
        )
    require(not expected and len(rows) == 552, "Missing contrasts")
    return len(rows)


def verify_views(a):
    tok = load_view_tokenizer(config_for("cpu"))
    people = {d + "/" + q: r for d in DOMAINS for q, r in a.people(d).items()}
    checked = {}
    receipts = set()
    originals = {}
    for d, qs in selected(5).items():
        for (domain, model, q, s, arm), row in a.ai.items():
            if domain == d and q in qs and arm in ("D", "M"):
                originals[(domain, model, q, s, arm)] = row
    require(len(originals) == 80, "Wrong Style original count")
    before = sum(len(tok.encode(r["text"], add_special_tokens=False)) > 128 for r in originals.values())
    require(
        before == read_json(OUT / "style_quality.json")["original_view_changed"],
        "Check original truncation",
    )
    for route, count in [("people", 200), ("cross", 80), ("style", 240)]:
        prefix = OUT / "prefix64" / route
        raw = {name: read_json(prefix / (name + ".json")) for name in SPECS}
        ix = read_json(prefix / "index.json")
        if route == "people":
            records = people
        else:
            folder = ROOT / "experiments" / route / "n05/results"
            audit = read_json(OUT / (route + "_audit.json"))
            for name, sha in audit["trace"]["files"].items():
                require(file_sha(folder / name) == sha, "Run audit again for " + route)
            records = {r["id"]: r for r in read_json(folder / "scored.json")}
            receipts.update(r["provider_id"] for r in records.values())
            require(
                all(
                    r["finish"] == "stop"
                    and r["model_returned"] == r["target_model"]
                    and r["target_model"] in MODELS
                    for r in records.values()
                ),
                "Check remote execution",
            )
        require(len(records) == count and records.keys() == ix.keys(), "Missing records")
        for k, row in records.items():
            item = ix[k]
            ids = tok.encode(row["text"], add_special_tokens=False)
            require(
                item["full_tokens"] == len(ids) and item["text_sha256"] == digest(row["text"].encode()),
                "Short view linked to wrong record",
            )

            def decode(cap):
                return tok.decode(ids[:cap], clean_up_tokenization_spaces=False)

            require(
                decode(128) == row["view"] and digest(decode(64).encode()) == item["view_sha256"],
                "Unexpected detector view",
            )
            require(
                all(
                    raw[n]["scores"][item["view_sha256"]] == item["scores"][n]
                    and math.isfinite(item["scores"][n])
                    for n in SPECS
                ),
                "Bad prefix score",
            )
        for n, blob in raw.items():
            require(
                blob["detector"] == n
                and blob["control"]["n"] == 8
                and blob["control"]["max_abs_error"] < 1e-5
                and blob["sha"] == digest(blob["scores"])
                and set(blob["scores"]) == {v["view_sha256"] for v in ix.values()},
                "Invalid prefix cache",
            )
        checked[route] = len(ix)
    require(len(receipts) == 320, "Duplicate or missing receipts across routes")
    return dict(inputs_per_view=checked, originals_over_128=before, unique_receipts=len(receipts))


def main():
    a = Archive()
    data = table_data(a)
    summary = verify_views(a)
    summary.update(csv_rows=check_report(data), local_links=check_links(), cases=len(data["cases"]))
    summary["verified_main_intervals"] = sum(
        read_json(OUT / f"{r}_audit.json")["estimates"]["all_verified_intervals"]
        for r in ("cross", "style")
    )
    require(summary["verified_main_intervals"] == 4518, "Incomplete interval check")
    report = OUT / "validation.json"
    files = [
        f
        for f in HERE.rglob("*")
        if f.is_file() and f != report and f.suffix in {".json", ".html", ".csv", ".md", ".py"}
    ]
    for r in ("cross", "style"):
        folder = ROOT / "experiments" / r / "n05"
        files.extend(
            f
            for f in folder.rglob("*")
            if f.is_file()
            and (f.suffix == ".html" or (f.suffix == ".json" and "review" not in f.parts))
        )
    summary["sha256"] = {f.relative_to(ROOT).as_posix(): file_sha(f) for f in sorted(files)}
    atomic_json(report, summary)
    print({k: v for k, v in summary.items() if k != "sha256"}, len(files), "files hashed")


if __name__ == "__main__":
    main()
