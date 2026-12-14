"""Post hoc Style window sensitivity. AUROC only. No 128-token thresholds on shorter inputs."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (
    Archive,
    OUT,
    OLD,
    STAGES,
    FOLDERS,
    DOMAINS,
    read_json,
    atomic_json,
    index,
    SEED,
    np,
    parents,
    samples,
    interval,
    statistic,
    exact,
    require,
    SPECS,
)
from short import check_bank, PILOT
from scoring import config_for, controls, load_view_tokenizer
from estimates import human_values
from project import selected
import short


def perform():
    a = Archive()
    inputs = {s: index(read_json(FOLDERS[s] / "results/scored.json")) for s in STAGES}
    people = check_bank(
        PILOT / "prefix64/people", {d + "/" + q: r for d in DOMAINS for q, r in a.people(d).items()}
    )
    old = check_bank(
        PILOT / "prefix64/style", {r["id"]: r for r in read_json(OLD / "results/scored.json")}
    )
    task = [
        dict(r, id=s + "/" + r["id"])
        for s in ("first", "final")
        for k, r in inputs[s].items()
        if k[-1] != "neutral"
    ]
    require(len(task) == 320, "Wrong branches")
    folder = OUT / "prefix64/style"
    if not (folder / "index.json").exists():
        cfg = config_for("cuda")
        # The shared block writer uses OUT as its output root. Keep the old files immutable.
        original = short.OUT
        try:
            short.OUT = OUT
            short.score_block(task, "style", load_view_tokenizer(cfg), cfg, controls(a))
        finally:
            short.OUT = original
    values = check_bank(folder, {r["id"]: r for r in task})
    rng = np.random.default_rng(SEED)
    table = {}
    for d in DOMAINS:
        table[d] = {}
        draw = samples(5, rng)
        keys = parents(d, True)
        for name in SPECS:
            stats = {}
            for cap in (64, 128):
                h = human_values(a, d, selected(5)[d], name, people if cap == 64 else None)
                for s in STAGES:
                    versions = []
                    for v in ("formal", "plain"):
                        rows = [inputs[s][*k, v] for k in keys]
                        if cap == 64:
                            rows = [
                                old[r["id"]] if s == "old" else values[s + "/" + r["id"]] for r in rows
                            ]
                        x = np.array([r["scores"][name] * SPECS[name]["sign"] for r in rows])
                        versions.append(statistic(x, h, np.nan, draw)[:, 0])
                    stats[s + str(cap)] = versions[0] - versions[1]
                stats["shift" + str(cap)] = stats["final" + str(cap)] - stats["old" + str(cap)]
            stats["difference"] = stats["shift64"] - stats["shift128"]
            table[d][name] = {k: interval(v) for k, v in stats.items()}
    ref = read_json(OUT / "style.json")
    for d in DOMAINS:
        for name, entry in table[d].items():
            for s in STAGES:
                for k, v in entry[s + "128"].items():
                    exact(v, ref["domains"][d][name]["results"][s + "_formal_plain"]["auroc"][k])
    atomic_json(OUT / "window.json", table)
    print("Post hoc Style comparisons", len(task))


if __name__ == "__main__":
    perform()
