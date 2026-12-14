"""Additional paired differences. Respect the original sampling order and shared human pool."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (
    STAGES,
    CODES,
    SEED,
    OUT,
    DOMAINS,
    SPECS,
    Archive,
    read_json,
    atomic_json,
    require,
    exact,
    simultaneous,
    report,
    np,
    parents,
    population,
)
from estimates import sample


def ranked(values, h, threshold, draw, eligible):
    """Independent cumulative-rank calculation; permit only a subset of question variants."""
    pick, counts = draw
    order = np.argsort(h, kind="stable")
    h = h[order]
    n = pick.shape[1]
    values = np.array(values).reshape(n, -1)
    mask = np.array(eligible, dtype=int).reshape(n, -1)
    lo, hi = [np.searchsorted(h, values, s) for s in ["left", "right"]]
    first = (
        np.array([(mask * (lo + hi)).sum() / 200, (mask * (values <= threshold)).sum()]) / mask.sum()
    )
    cdf = np.pad(counts[:, order].cumsum(1), ((0, 0), (1, 0)))
    row = np.arange(len(pick))[:, None]
    total = np.zeros((len(pick), 2))
    for j in range(values.shape[1]):
        active = mask[:, j][pick]
        total[:, 0] += ((cdf[row, lo[:, j][pick]] + cdf[row, hi[:, j][pick]]) * active).sum(1) / 200
        total[:, 1] += ((values[:, j][pick] <= threshold) * active).sum(1)
    return np.vstack([first, total / mask[pick].sum((1, 2))[:, None]])


def run(route):
    ref = read_json(OUT / (route + ".json"))
    cases = read_json(OUT / (route + "_cases.json"))
    a = Archive()
    out = {}
    family = []
    rng = np.random.default_rng(SEED)
    for d in DOMAINS:
        raw = [r for r in cases if r["domain"] == d]
        is_style = route == "style"
        n = 5 if is_style else 40
        ks = parents(d, is_style)
        require(len(raw) == len(ks), "Missing examples")
        draw = sample(rng, n)
        out[d] = {}
        changes = {}
        for name in SPECS:
            h, t = population(a, d, n, name)

            def calc(v, s, active):
                x = [r["versions"][v][s]["scores"][name] for r in raw]
                return ranked(
                    x, h, t["threshold"], draw, [bool(r["issues"]) if active else True for r in raw]
                )

            if route == "empty":
                check = ref["domains"][d]["detectors"][name]["results"]
                Main = {v: calc(v, "with", True) - calc(v, "empty", True) for v in CODES}
                changes[name] = (Main["Q"] + Main["DS"]) / 2
                estimates = dict(
                    active=changes[name],
                    active_interaction=Main["Q"] - Main["DS"],
                    all_R_empty=calc("Q", "empty", False) - calc("DS", "empty", False),
                )
                out[d][name] = report(estimates["all_R_empty"])
                family.append((out[d][name]["auroc"], estimates["all_R_empty"][:, 0]))
            else:
                check = ref["domains"][d][name]["results"]
                estimates = {
                    s + "_formal_plain": calc("formal", s, False) - calc("plain", s, False)
                    for s in STAGES
                }
                estimates["final-old_formal_plain"] = (
                    estimates["final_formal_plain"] - estimates["old_formal_plain"]
                )
                estimates["final-first_formal_plain"] = (
                    estimates["final_formal_plain"] - estimates["first_formal_plain"]
                )
                changes[name] = estimates["final_formal_plain"]
            for k, v in estimates.items():
                for metric, stats in report(v).items():
                    for field, y in stats.items():
                        exact(y, check[k][metric][field])
        out[d]["Desklib_minus_Fast"] = report(changes["desklib"] - changes["fast_gpt2"])
        print(route, d, out[d]["Desklib_minus_Fast"])
    if family:
        out["exploratory_critical"] = simultaneous(family)
        print("Positive R after removal", sum(r["simultaneous95"][0] > 0 for r, _ in family))
    atomic_json(OUT / (route + "_sensitivity.json"), out)


if __name__ == "__main__":
    for route in sys.argv[1:] or ["empty", "style"]:
        require(route in ("empty", "style"), "Unknown route")
        run(route)
