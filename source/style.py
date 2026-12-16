"""One Style interface for paired experiments and the configurable writing chain."""

import json
from itertools import product

from project import MODELS, ROOT, SEEDS, require, selected
from workflow import digest, load_protocol

STYLES = ("neutral", "formal", "plain")
PROTOCOLS = ("controlled", "basic")
DEFAULT = "controlled"
SKILL = ROOT / "skills/style"
PROTOCOL = load_protocol()


def bounds(text):
    n = len(text.split())
    require(n > 0, "Empty style input")
    return (9 * n + 9) // 10, (11 * n) // 10


def _basic_request(text, style, seed, model=MODELS[0]):
    require(style in STYLES, "Unknown style")
    lo, hi = bounds(text)
    shared = (
        (SKILL / "SKILL.md").read_text(encoding="utf8").split("## Shared instructions\n", 1)[1].strip()
    )
    instruction = (SKILL / "styles" / (style + ".md")).read_text(encoding="utf8").strip()
    user = json.dumps(dict(source_text=text, min_words=lo, max_words=hi), ensure_ascii=False)
    messages = [
        dict(role="system", content=shared + "\n\n" + instruction),
        dict(role="user", content=user),
    ]
    return dict(
        model=model, seed=seed, messages=messages, **PROTOCOL["sampling"], max_tokens=256, stream=False
    )


def request(text, style, seed, model=MODELS[0], *, protocol=DEFAULT):
    """Build the first request without accessing any responses or scores."""
    require(protocol in PROTOCOLS, "Unknown Style protocol")
    if protocol == "basic":
        return _basic_request(text, style, seed, model)
    from style_controls import request as controlled_request

    return controlled_request(text, style, seed, model=model)


def rewrite(
    text, style, seed, identity, send, *, protocol=DEFAULT, model=MODELS[0], expected_first=None
):
    """Return the selected stage and full audit trail. send(payload, slot) owns I/O."""
    require(protocol in PROTOCOLS, "Unknown Style protocol")
    if protocol == "controlled":
        from style_controls import run_assignment

        return run_assignment(
            text, style, seed, identity, send, model=model, expected_first=expected_first
        )

    payload = request(text, style, seed, model, protocol=protocol)
    if expected_first is not None:
        require(digest(payload) == expected_first, "Changed first request")
    result = send(payload, identity)
    first = dict(stage="first", slot=identity, request_sha256=digest(payload), response=result)
    return dict(history=[first], selected="first", unresolved=None)


def assignments(archive, n=5, *, protocol=DEFAULT):
    """One matched cohort, with the original IDs, wire formats and order for each protocol."""
    require(protocol in PROTOCOLS, "Unknown Style protocol")
    controlled = protocol == "controlled"
    if controlled:
        from style_controls import VERSION

    jobs = []
    for domain, ids in selected(n).items():
        for q, model, seed, arm, variant in product(ids, MODELS, SEEDS, ("D", "M"), STYLES):
            base = archive.ai[domain, model, q, seed, arm]
            payload = request(base["text"], variant, seed, protocol=protocol)
            job = dict(
                route="style",
                domain=domain,
                task_id=q,
                model=model,
                seed=seed,
                source=arm,
                source_sha256=base["text_sha256"],
                source_finish=base["finish"],
                variant=variant,
                target_model=payload["model"],
            )
            if controlled:
                job.update(protocol=VERSION, first_sha256=digest(payload))
                jobs.append(dict(job, id=digest(job)))
            else:
                job["request_sha256"] = digest(payload)
                jobs.append(dict(job, id=digest(job), payload=payload))
    require(len(jobs) == len({j["id"] for j in jobs}) == n * 48, "Incomplete Style batch")
    order = "style.2.order" if controlled else "v32-order-1"
    return sorted(jobs, key=lambda j: digest([order, j["id"]]))
