"""Local 64-token scoring in four fixed blocks, with eight reference anchors per detector."""

import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen import OUT, PILOT, ROOT, checked_jobs, subset
from execution import Ledger, collect, slot
from project import DOMAINS, SPECS, Archive, file_sha, require
from scoring import check_anchors, config_for, controls, infer, load_view_tokenizer, versions
from workflow import atomic_json, digest, read_json

CAP = 64
SIZE = 140


def check_bank(folder, items):
    index = read_json(folder / "index.json")
    require(len(index) == len(items) and index.keys() == items.keys(), "Incomplete short view")
    for k, v in index.items():
        require(v["text_sha256"] == digest(items[k]["text"].encode()), "Wrong short text")
    for name in SPECS:
        raw = read_json(folder / (name + ".json"))
        require(
            raw["sha"] == digest(raw["scores"])
            and raw["detector"] == name
            and raw["control"]["n"] == 8
            and raw["control"]["max_abs_error"] < 1e-5,
            "Invalid scores or controls",
        )
        require(
            all(
                math.isfinite(x["scores"][name])
                and x["scores"][name] == raw["scores"][x["view_sha256"]]
                for x in index.values()
            ),
            "Corrupt index",
        )
    return index


def banks(a, rows):
    people = {d + "/" + q: v for d in DOMAINS for q, v in a.people(d).items()}
    h = check_bank(PILOT / "prefix64/people", people)
    pilot = subset(rows, "pilot")
    machines = check_bank(PILOT / "prefix64/cross", {r["id"]: r for r in pilot})
    new = subset(rows, "rest")
    for i in range(4):
        part = {r["id"]: r for r in new[i * SIZE : (i + 1) * SIZE]}
        machines.update(check_bank(OUT / "prefix64" / str(i + 1), part))
    require(len(machines) == 640 and len(h) == 200, "Short bank size mismatch")
    return h, machines


def score_block(rows, number, tok, cfg, anchors):
    folder = OUT / "prefix64" / str(number)
    views = {}
    index = {}
    for r in rows:
        ids = tok.encode(r["text"], add_special_tokens=False)
        require(len(ids) >= 16, "Short output")
        view = tok.decode(ids[:CAP], clean_up_tokenization_spaces=False)
        sha = digest(view.encode())
        views[sha] = view
        index[r["id"]] = dict(
            text_sha256=r["text_sha256"], view_sha256=sha, full_tokens=len(ids), scores={}
        )
    signature = digest(
        [
            cfg,
            versions(),
            CAP,
            number,
            index,
            file_sha(ROOT / "source/native_backends.py"),
            file_sha(ROOT / "source/scoring.py"),
        ]
    )
    for name in SPECS:
        path = folder / (name + ".json")
        if not path.exists():
            values = infer(name, [r["view"] for r in anchors] + list(views.values()), cfg)
            control = check_anchors(name, values, anchors)
            scores = dict(zip(views, values[len(anchors) :], strict=True))
            atomic_json(
                path,
                dict(
                    signature=signature,
                    detector=name,
                    scores=scores,
                    sha=digest(scores),
                    control=control,
                ),
            )
        saved = read_json(path)
        require(
            saved["signature"] == signature
            and set(views) == set(saved["scores"])
            and digest(saved["scores"]) == saved["sha"],
            "Changed short cache",
        )
        for item in index.values():
            item["scores"][name] = saved["scores"][item["view_sha256"]]
        print("64 tokens", number, name, len(views), flush=True)
    atomic_json(folder / "index.json", index)
    check_bank(folder, {r["id"]: r for r in rows})


def main(available):
    a = Archive()
    jobs = subset(checked_jobs(a), "rest")
    ledger = Ledger(ROOT / "local/experiments")
    ready = []
    for index in range(4):
        part = jobs[index * SIZE : (index + 1) * SIZE]
        if not all(ledger.cached(j["payload"], slot(j)) for j in part):
            require(available, "Missing block " + str(index + 1))
            continue
        ready.append((index + 1, collect(part, ledger)))
    print("Complete blocks", len(ready), flush=True)
    if not ready:
        return
    cfg = config_for("cuda")
    tok = load_view_tokenizer(cfg)
    for number, rows in ready:
        score_block(rows, number, tok, cfg, controls(a))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--available", action="store_true", help="Only score complete fixed blocks")
    main(parser.parse_args().available)
