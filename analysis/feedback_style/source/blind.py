"""Mixed-condition human assessment. Hide labels and rate identical items once per mode."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import argparse
from collections import defaultdict
from statistics import fmean
import json
import random
from common import HERE, OUT, ROOT, read_json, digest, require, atomic_json
from review import RUBRIC, PAIR
from execution import save_once
from report import save_text


def pack(cases, route, mode):
    data = {}
    mapping = []
    rubric = RUBRIC if mode == "single" else PAIR
    for c in cases:
        if route == "empty" and not c["issues"]:
            continue
        for branch, block in c["versions"].items():
            for stage, out in block.items():
                item = dict(question=c["question"], answer=out["text"])
                if mode == "pair":
                    item["source"] = c["original"]["text"]
                code = digest(["v32.blind.3", mode, route, item])[:20]
                entry = dict(code=code, **item)
                require(data.setdefault(code, entry) == entry, "ID collision")
                mapping.append(dict(code=code, uid=c["uid"], branch=branch, stage=stage))
    items = list(data.values())
    random.Random("v32-3-" + mode + route).shuffle(items)
    bundle = dict(mode=mode, rubric=rubric, items=items)
    bundle["kit"] = digest(bundle)
    return bundle, mapping


def build(route, mode):
    folder = HERE / "review" / route
    cases = read_json(OUT / (route + "_cases.json"))
    bundle, mapping = pack(cases, route, mode)
    require(len(mapping) == (492 if route == "empty" else 720), "Missing rating target")
    folder.mkdir(exist_ok=True, parents=True)
    text = (ROOT / "source/reviewer.html").read_text(encoding="utf8")
    payload = json.dumps(bundle, ensure_ascii=False).replace("<", r"\u003c")
    save_text(folder / (mode + ".html"), text.replace("__KIT__", payload))
    save_once(folder / (mode + "_private.json"), dict(kit=bundle["kit"], mapping=mapping))
    print(route, mode, len(mapping), "assignments", len(bundle["items"]), "unique")
    return bundle, mapping


def evaluate(bundle, mapping, packet):
    mode = bundle["mode"]
    require(packet["mode"] == mode and packet["kit"] == bundle["kit"], "Wrong rating form")
    scores = packet["ratings"]
    require(set(scores) == {r["code"] for r in bundle["items"]}, "Expected all ratings")
    for row in scores.values():
        require(row.keys() == bundle["rubric"].keys(), "Wrong rubric")
        for k, v in row.items():
            lo = 0 if k in ("correctness", "coverage", "omission", "addition") else 1
            hi = 2 if k in ("omission", "addition") else 5
            require(type(v) == int and lo <= v <= hi, "Invalid rating")
    groups = defaultdict(dict)
    for r in mapping:
        c = r["uid"]
        k = c.split("/")[0] + "/" + r["branch"]
        groups[k].setdefault(c, {})[r["stage"]] = scores[r["code"]]
    out = {}
    for k, units in groups.items():
        stages = set(next(iter(units.values())))
        pairs = (
            [("with", "empty")]
            if "with" in stages
            else [("first", "old"), ("final", "old"), ("final", "first")]
        )
        out[k] = {}
        for a, b in pairs:
            diff = {}
            for metric in bundle["rubric"]:
                raw = [(u[a][metric], u[b][metric]) for u in units.values()]
                known = [x - y for x, y in raw if x and y]
                diff[metric] = dict(
                    total=len(raw), known=len(known), delta=fmean(known) if known else None
                )
            out[k][a + "-" + b] = diff
    return dict(kit=bundle["kit"], response=digest(packet), effects=out)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--route", choices=["empty", "style"])
    p.add_argument("--mode", choices=["single", "pair"])
    p.add_argument("--ratings", type=Path)
    args = p.parse_args()
    if args.ratings:
        require(args.route and args.mode, "Specify route and mode")
        res = evaluate(*build(args.route, args.mode), read_json(args.ratings))
        atomic_json(
            HERE / "review" / args.route / (args.mode + "_" + res["response"][:16] + ".json"), res
        )
    else:
        for r in ("empty", "style"):
            for m in ("single", "pair"):
                build(r, m)
