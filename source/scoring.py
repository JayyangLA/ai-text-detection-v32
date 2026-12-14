"""Local six-detector scoring with an archived control in every batch."""

import gc
import math
import platform
from importlib import metadata

from native_backends import asset_path, load_view_tokenizer, make_backend, runtime
from project import CONFIG, ROOT, SPECS, file_sha, require
from workflow import atomic_json, digest, read_json


def versions():
    info = {"python": platform.python_version()}
    for pkg in (
        "torch",
        "transformers",
        "tokenizers",
        "numpy",
        "safetensors",
        "huggingface-hub",
        "pyarrow",
    ):
        try:
            info[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            info[pkg] = None
    return info


def config_for(device):
    cfg = dict(CONFIG, detection=dict(CONFIG["detection"], device=device))
    torch = runtime(cfg)
    if device == "cuda":
        require(torch.cuda.is_available(), "CUDA unavailable. Use --device cpu to check compatibility.")
    return cfg


def primary(text, tokenizer):
    ids = tokenizer.encode(text, add_special_tokens=False)
    require(
        len(ids) >= CONFIG["detection"]["minimum_gpt2_tokens"],
        "Too short for v3 primary view (<16 tokens)",
    )
    view = tokenizer.decode(ids[:128], clean_up_tokenization_spaces=False)
    return dict(
        view=view, view_sha256=digest(view.encode()), full_tokens=len(ids), truncated=len(ids) > 128
    )


def infer(name, texts, cfg):
    if name != "mage":
        model = make_backend(SPECS[name], cfg)
        try:
            return [model.score(t)["score"] for t in texts]
        finally:
            model.close()
    torch = runtime(cfg)
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    path = asset_path(cfg, "mage")
    tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
    device = cfg["detection"]["device"]
    model = AutoModelForSequenceClassification.from_pretrained(path, local_files_only=True)
    model.float().eval().to(device)
    result = []
    with torch.inference_mode():
        for i in range(0, len(texts), 4):
            batch = tokenizer(texts[i : i + 4], padding=True, return_tensors="pt").to(device)
            result.extend(model(**batch).logits.softmax(-1)[:, 0].tolist())
    del model
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    return result


def controls(archive):
    # Span both domains, generations and source workflows.
    from project import DOMAINS, MODELS, SEEDS

    return [
        archive.ai[d, m, archive.ids[d][int(d == "ASQA")], SEEDS[0], arm]
        for d in DOMAINS
        for m in MODELS
        for arm in ("D", "M")
    ]


def check_anchors(name, values, anchors):
    diffs = [abs(r["scores"][name] - v) for r, v in zip(anchors, values)]
    require(len(diffs) == len(anchors) and max(diffs) < 1e-5, f"{name} reference drift: {diffs}")
    return dict(max_abs_error=max(diffs), n=len(diffs), values=list(values[: len(diffs)]))


def verify_scoring(archive, device):
    cfg = config_for(device)
    tokenizer = load_view_tokenizer(cfg)
    rows = [*archive.human.values(), *archive.ai.values()]
    for row in rows:
        require(
            primary(row["text"], tokenizer)["view"] == row["view"],
            "Frozen view mismatch: " + row["task_id"],
        )
    anchors = controls(archive)
    torch = runtime(cfg)
    result = dict(
        views_verified=len(rows),
        device=device,
        packages=versions(),
        gpu=torch.cuda.get_device_name(0) if device == "cuda" else None,
        anchors=[r["text_sha256"] for r in anchors],
        detectors={},
    )
    for name in SPECS:
        values = infer(name, [r["view"] for r in anchors], cfg)
        result["detectors"][name] = check_anchors(name, values, anchors)
        print(name, result["detectors"][name]["max_abs_error"], flush=True)
    return result


def score(archive, records, folder, device):
    """Re-use a detector file only if code, inputs and runtime match exactly."""
    cfg = config_for(device)
    tokenizer = load_view_tokenizer(cfg)
    anchors = controls(archive)
    views = {}
    for r in records:
        try:
            views[r["id"]] = primary(r["text"], tokenizer)
        except ValueError as error:
            raise ValueError(f"Cannot score assignment {r['id']}: {error}") from error
    unique = {v["view_sha256"]: v["view"] for v in views.values()}
    signature = digest(
        [cfg, versions(), views, file_sha(__file__), file_sha(ROOT / "source/native_backends.py")]
    )
    values = {}
    for name in SPECS:
        p = folder / "scores" / (name + ".json")
        if not p.exists():
            numbers = infer(name, [r["view"] for r in anchors] + list(unique.values()), cfg)
            anchor = check_anchors(name, numbers, anchors)
            scores = dict(zip(unique, numbers[len(anchors) :], strict=True))
            atomic_json(
                p,
                dict(
                    signature=signature,
                    detector=name,
                    control=anchor,
                    scores=scores,
                    scores_sha256=digest(scores),
                ),
            )
        data = read_json(p)
        scores = data["scores"]
        require(
            data["signature"] == signature
            and data["detector"] == name
            and digest(scores) == data["scores_sha256"]
            and scores.keys() == unique.keys()
            and all(map(math.isfinite, scores.values())),
            f"Stale or invalid score file: {p}",
        )
        values[name] = scores
        print(name, len(scores), "unique inputs", flush=True)
    return [
        dict(
            r, **views[r["id"]], scores={n: v[views[r["id"]]["view_sha256"]] for n, v in values.items()}
        )
        for r in records
    ]
