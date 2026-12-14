"""Blind annotation kits and strict, paired rating imports."""

import json
import random
from collections import defaultdict
from statistics import fmean

from execution import save_once
from project import ROOT, require
from quality import quality_group
from workflow import atomic_json, digest, read_json

RUBRIC = {
    "register": "正式程度 · 1 很通俗，3 中性，5 很正式",
    "clarity": "清晰度 · 1 难以理解，5 清楚易读",
    "relevance": "切题程度 · 1 偏题，5 直接回答",
    "correctness": "事实正确性 · 1 关键错误，5 核验后正确，0 无法判断",
    "coverage": "关键点覆盖 · 1 遗漏严重，5 覆盖完整，0 无法判断",
}
PAIR = {
    "preserved": "事实保持 · 1 关键事实改变，5 全部保持",
    "order": "信息顺序 · 1 顺序大变，5 原序保持",
    "omission": "信息遗漏 · 1 无，2 有，0 无法判断",
    "addition": "新增主张 · 1 无，2 有，0 无法判断",
}


def kit(archive, rows, folder):
    """Single-text ratings include originals, pair ratings are separate, labels private."""
    singles, pairs, key, originals = [], [], {}, {}
    for r in rows:
        d, m, q, s, c = src = tuple(r[k] for k in ("domain", "model", "task_id", "seed", "source"))
        origin = archive.ai[src]["text"]
        question = archive.questions[d][q]["question"]
        if src not in originals:
            oid = originals[src] = digest(["source", src])[:16]
            singles.append(dict(code=oid, question=question, answer=origin))
            key[oid] = dict(group=quality_group(r, "original"), original=None)
        code = digest(["blind", r["id"], r["text_sha256"]])[:16]
        singles.append(dict(code=code, question=question, answer=r["text"]))
        pairs.append(dict(code=code, question=question, source=origin, answer=r["text"]))
        key[code] = dict(group=quality_group(r), original=originals[src], assignment=r["id"])
    require(len(key) == len(singles), "Blind ID collision")
    saved = {}
    folder.mkdir(parents=True, exist_ok=True)
    for mode, questions, rubric in [("single", singles, RUBRIC), ("pair", pairs, PAIR)]:
        random.Random(32017 + len(questions)).shuffle(questions)
        data = dict(mode=mode, rubric=rubric, items=questions)
        data["kit"] = digest(data)
        saved[mode] = data["kit"]
        template = (ROOT / "source/reviewer.html").read_text(encoding="utf8")
        blob = json.dumps(data, ensure_ascii=False).replace("<", r"\u003c")
        (folder / (mode + ".html")).write_text(template.replace("__KIT__", blob), encoding="utf8")
    save_once(folder / "private_key.json", dict(kit=saved, key=key))
    return dict(single=len(singles), pair=len(pairs))


def summarize_ratings(folder, file):
    key = read_json(folder / "private_key.json")
    response = read_json(file)
    mode = response["mode"]
    require(mode in ("single", "pair") and key["kit"][mode] == response["kit"], "Wrong annotation kit")
    rubric = RUBRIC if mode == "single" else PAIR
    ratings = response["ratings"]
    expected = {k for k, v in key["key"].items() if mode == "single" or v["original"]}
    require(set(ratings) == expected, "Incomplete or unexpected annotation IDs")
    groups = defaultdict(list)
    for code, scores in ratings.items():
        require(scores.keys() == rubric.keys(), "Rubric mismatch")
        for k, value in scores.items():
            low = 0 if k in ("correctness", "coverage", "omission", "addition") else 1
            high = 2 if k in ("omission", "addition") else 5
            require(type(value) is int and low <= value <= high, "Out-of-range rating")
        groups[key["key"][code]["group"]].append(code)
    out = {}
    for group, codes in sorted(groups.items()):
        out[group] = {}
        for metric in rubric:
            values = [ratings[i][metric] for i in codes if ratings[i][metric]]
            cell = dict(n=len(values), unknown=len(codes) - len(values))
            if metric in ("omission", "addition"):
                cell["fraction_yes"] = values.count(2) / len(values) if values else None
            else:
                cell["mean"] = fmean(values) if values else None
            if mode == "single" and not group.endswith("/original"):
                comparisons = [
                    (ratings[i][metric], ratings[key["key"][i]["original"]][metric]) for i in codes
                ]
                diffs = [v - u for v, u in comparisons if v and u]
                cell.update(paired_n=len(diffs), delta=fmean(diffs) if diffs else None)
            out[group][metric] = cell
    result = dict(mode=mode, kit=response["kit"], response_sha256=digest(response), groups=out)
    atomic_json(folder / f"ratings_{mode}_{digest(response)[:12]}.json", result)
    return result
