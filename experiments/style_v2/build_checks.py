"""Make a local side-by-side inspection page for v1 outputs under v2 checks."""

import json
import sys
from difflib import SequenceMatcher
from pathlib import Path

HOME = Path(__file__).resolve().parent
sys.path.insert(0, str(HOME.parents[1] / "source"))
from project import Archive, MODELS, ROOT, require
from report import save_text
from workflow import digest, read_json


def diff(a, b):
    x, y = a.split(), b.split()
    left, right = [], []
    for tag, i, j, u, v in SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
        if i < j:
            left.append([int(tag != "equal"), " ".join(x[i:j])])
        if u < v:
            right.append([int(tag != "equal"), " ".join(y[u:v])])
    return left, right


def main():
    a = Archive()
    replay = read_json(HOME / "n05/results/replay.json")
    require(replay["new_generations"] == 0, "Wrong evaluation mode")
    old = read_json(ROOT / "experiments/style/n05/results/scored.json")
    by_id = {r["id"]: r for r in old}
    items = []
    for record in replay["details"]:
        row = by_id[record["id"]]
        d, m, q, s, arm = [record[x] for x in ("domain", "model", "task_id", "seed", "source")]
        source = a.ai[d, m, q, s, arm]["text"]
        require(
            digest(source.encode()) == row["source_sha256"]
            and digest(row["text"].encode()) == row["text_sha256"],
            "Detached source",
        )
        left, right = diff(source, row["text"])
        items.append(
            dict(
                **record,
                code=("Q", "DS")[MODELS.index(m)],
                index=a.ids[d].index(q) + 1,
                question=a.questions[d][q]["question"],
                before=left,
                after=right,
            )
        )
    require(len(items) == len(by_id) == 240, "Missing rows")
    items.sort(
        key=lambda v: (v["domain"], v["index"], v["code"] != "Q", v["seed"], v["source"], v["variant"])
    )
    data = dict(groups=replay["groups"], overall=replay["overall"], items=items)
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    save_text(
        HOME / "deliverables/CHECKS.html",
        (HOME / "checks.html").read_text(encoding="utf8").replace("__PAYLOAD__", payload),
    )


if __name__ == "__main__":
    main()
