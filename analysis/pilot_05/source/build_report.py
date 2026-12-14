"""Build a self-contained local pilot dashboard and flat machine-readable effect table."""

import csv
import json
import sys
from itertools import product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[3] / "source"))

from preflight import (
    HERE,
    MODELS,
    OUT,
    ROOT,
    SEEDS,
    SPECS,
    Archive,
    read_json,
    require,
    selected,
)
from quality import features
from report import save_text

CODES = ("Q", "DS")
DELIVERY = HERE / "deliverables"
TITLES = {
    "ASQA": ["魔戒", "亚瑟王", "金块", "保守派", "电影歌曲"],
    "LFRQA": ["Mac 休眠", "ASCII 图", "旧版应用", "内部 HTTPS", "勒索软件"],
}


def cross_cases(a, rows):
    """Keep complete texts and views. Never include provider IDs, credentials or file paths."""

    def sample(r):
        attrs = features(r["text"])
        return dict(
            text=r["text"],
            view=r["view"],
            words=attrs["words"],
            ari=attrs["ari"],
            scores={name: s * SPECS[name]["sign"] for name, s in r["scores"].items()},
        )

    cases = {}
    for d, questions in selected(5).items():
        for q, m, s in product(questions, MODELS, SEEDS):
            code = CODES[MODELS.index(m)]
            k = q + "/" + code + "/" + str(s)
            cases[k] = {arm: sample(a.ai[d, m, q, s, arm]) for arm in ("D", "M")}
    for route, records in rows.items():
        for r in records:
            k = r["task_id"] + "/" + CODES[MODELS.index(r["model"])] + "/" + str(r["seed"])
            label = ("rev/" + r["variant"]) if route == "cross" else r["source"] + "/" + r["variant"]
            require(label not in cases[k], "Duplicate case")
            cases[k][label] = sample(r)
    require(len(cases) == 40 and all(len(block) == 10 for block in cases.values()), "Incomplete cases")
    return cases


def annotate(cases):
    """Connect the fixed sample to the corresponding Markdown review, never to other seeds."""
    source = (DELIVERY / "CONTENT_AUDIT_ZH.md").read_text(encoding="utf8")
    ids = selected(5)
    n = 0
    for line in source.splitlines():
        if not line.startswith(("| ASQA ", "| LFRQA ")):
            continue
        label, *notes = [v.strip() for v in line.strip("|").split("|")]
        d, num = label.split(" · ")[0].split()
        block = cases[ids[d][int(num) - 1] + "/Q/1729"]
        labels = ("rev/Q", "rev/DS") if len(notes) == 2 else ("D/neutral", "D/formal", "D/plain")
        for key, note in zip(labels, notes, strict=True):
            note = note.replace("**", "").replace("，见下方核查", "")
            if key.startswith("D/"):
                require(note.endswith(f"（{block[key]['words']}）"), "Annotated word count drift")
                note = note.rsplit("（", 1)[0]
            require("annotation" not in block[key] and note, "Duplicate or empty annotation")
            block[key]["annotation"] = note
            n += 1
    require(n == 50, "Missing fixed-sample annotations")


def table_data(a):
    data = dict(
        reviews={
            q + "/" + CODES[MODELS.index(m)] + "/" + str(s): a.ai[d, m, q, s, "M"]["review"][
                "accepted_issues"
            ]
            for d, questions in selected(5).items()
            for q, m, s in product(questions, MODELS, SEEDS)
        },
        names={k: v["display_name"] for k, v in SPECS.items()},
        seeds=SEEDS,
        thresholds={k: v["operating_points"] for k, v in SPECS.items()},
        questions={
            d: [
                dict(id=q, title=TITLES[d][i], text=a.questions[d][q]["question"])
                for i, q in enumerate(qs)
            ]
            for d, qs in selected(5).items()
        },
    )
    rows = {}
    for route in ("cross", "style"):
        audit = read_json(OUT / f"{route}_audit.json")
        group = read_json(OUT / f"{route}_quality.json")
        metrics = read_json(ROOT / "experiments" / route / "n05/results/metrics.json")
        points = {
            name: {
                d: {k: [v["auroc"]["estimate"], v["fnr"]["estimate"]] for k, v in obj["cells"].items()}
                for d, obj in table["domains"].items()
            }
            for name, table in metrics["detectors"].items()
        }
        data[route] = dict(
            points=points,
            effects=audit["estimates"]["domains"],
            quality=group["groups"]["all"],
            aligned=group["aligned_10pct"],
            parents=group["parents"],
            repeat=audit["repeatability"],
            usage=audit["trace"]["usage"],
        )
        rows[route] = read_json(ROOT / "experiments" / route / "n05/results/scored.json")
        require(len(rows[route]) == audit["trace"]["assignments"], "Incomplete group")
    data["cases"] = cross_cases(a, rows)
    annotate(data["cases"])
    data["prefix"] = read_json(OUT / "prefix_effects.json")
    return data


def export_table(data):
    def flatten():
        for route in ("cross", "style"):
            for domain, detectors in data[route]["effects"].items():
                for detector, comparisons in detectors.items():
                    for effect, pair in comparisons.items():
                        for metric, r in pair.items():
                            yield dict(
                                route=route,
                                domain=domain,
                                detector=detector,
                                contrast=effect,
                                metric=metric,
                                delta_pp=100 * r["estimate"],
                                ci_low_pp=100 * r["ci95"][0],
                                ci_high_pp=100 * r["ci95"][1],
                                seed1729_pp=100 * r["seed"][0],
                                seed2718_pp=100 * r["seed"][1],
                                loo_min_pp=100 * min(r["leave_one_out"]),
                                loo_max_pp=100 * max(r["leave_one_out"]),
                                same_sign_loo=r["same_sign_loo"],
                                sign_flip_tail=r["sign_flip_tail"],
                            )

    rows = list(flatten())
    with (OUT / "effects.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    print(len(rows), "contrasts x metrics")


def main():
    data = table_data(Archive())
    export_table(data)
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    template = (HERE / "source/dashboard.html").read_text(encoding="utf8")
    save_text(DELIVERY / "PILOT.html", template.replace("__DATA__", payload))
    print("PILOT.html", len(data["cases"]), "sources")


if __name__ == "__main__":
    main()
