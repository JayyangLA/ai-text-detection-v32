"""Independent re-inference, never replace reference scores or thresholds."""

import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source"))
from project import ROOT, SPECS, Archive, require, verify_files
from scoring import config_for, infer, load_view_tokenizer, primary, runtime, versions
from workflow import atomic_json, digest, now


def main():
    start = time.monotonic()
    a = Archive()
    cfg = config_for("cuda")
    audit = dict(
        start=now(),
        device=runtime(cfg).cuda.get_device_name(0),
        versions=versions(),
        files=verify_files(True),
        detectors={},
    )
    tok = load_view_tokenizer(cfg)
    rows = [*a.human.values(), *a.ai.values()]
    for r in rows:
        require(primary(r["text"], tok)["view"] == r["view"], "Changed detection view")
    unique = list(dict.fromkeys(r["view"] for r in rows))
    audit.update(rows=len(rows), unique_views=len(unique))
    for name, spec in SPECS.items():
        scores = dict(zip(unique, infer(name, unique, cfg), strict=True))
        diffs, flips = [], []
        for i, row in enumerate(rows):
            old, new = row["scores"][name], scores[row["view"]]
            require(math.isfinite(new), "Nonfinite score")
            diffs.append(abs(old - new))
            cutoff = spec["operating_points"][row["domain"]]["threshold"]
            if (old * spec["sign"] > cutoff) != (new * spec["sign"] > cutoff):
                flips.append(
                    dict(
                        index=i,
                        domain=row["domain"],
                        model=row["model"],
                        task_id=row["task_id"],
                        condition=row.get("condition"),
                        seed=row["seed"],
                        raw_old=old,
                        raw_new=new,
                    )
                )
        result = dict(
            max_abs_error=max(diffs),
            exact=diffs.count(0.0),
            count_above_1e_5=sum(x > 1e-5 for x in diffs),
            decision_changes=flips,
            ordered_values_hash=digest(list(scores.values())),
        )
        print(
            name,
            result["max_abs_error"],
            result["exact"],
            len(flips),
            round(time.monotonic() - start),
            flush=True,
        )
        audit["detectors"][name] = result
        audit["elapsed_s"] = round(time.monotonic() - start, 2)
        atomic_json(ROOT / "verification/results/full_scores.json", audit)


if __name__ == "__main__":
    main()
