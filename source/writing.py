"""Five independent roles. Only writing inputs cross the generation boundary."""

import json
from dataclasses import dataclass
from itertools import product

from project import MODELS, ROOT, SEEDS, file_sha, require, selected
from review_tools import revision_feedback, validate_review
from workflow import (
    build_messages,
    build_payload,
    digest,
    load_protocol,
    sanitized_passages,
    validate_plan,
)

STYLES = ("neutral", "formal", "plain")
SKILL = ROOT / "skills/style"
PROTOCOL = load_protocol()
ROUTES = ("cross", "empty", "style")


@dataclass(frozen=True)
class Roles:
    planner: str = MODELS[0]
    writer: str = MODELS[0]
    reviewer: str = MODELS[0]
    reviser: str = MODELS[0]
    styler: str = MODELS[0]

    def __post_init__(self):
        require(
            all(isinstance(m, str) and m.strip() for m in vars(self).values()), "Missing role model"
        )


def stage(role, model, seed, question, passages, **kwargs):
    name = "revision" if role == "reviser" else role
    messages = build_messages(PROTOCOL, name, question, passages, **kwargs)
    payload = build_payload(PROTOCOL, name, seed, messages)
    payload["model"] = model
    return payload


def bounds(text):
    n = len(text.split())
    require(n > 0, "Empty style input")
    return (9 * n + 9) // 10, (11 * n) // 10


def style_request(text, style, seed, model=MODELS[0]):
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


def flow(question, seed, roles, send, *, arm="D", passages=(), style=None):
    """Execute one full workflow with stage-level provenance and no access to scoring."""
    flags = {r["condition"].replace("P", "S"): r for r in PROTOCOL["conditions"]}
    require(arm in flags, "Expected D, R, S, M, RS, RM, SM or RSM")
    require(style is None or style in STYLES, "Unknown style")
    refs = sanitized_passages(passages) if flags[arm]["rag"] else []
    require(not flags[arm]["rag"] or len(refs) == 3, "R requires three passages")
    stages = []

    def call(role, **kw):
        model = getattr(roles, role)
        request = (
            style_request(kw["text"], style, seed, model)
            if role == "styler"
            else stage(role, model, seed, question, refs, **kw)
        )
        result = send(request)
        stages.append(dict(role=role, model=model, request_sha256=digest(request), **result))
        require(result["finish"] == "stop", "Incomplete workflow stage: " + role)
        return result["text"]

    plan = None
    if flags[arm]["planning"]:
        plan = call("planner")
        stages[-1]["validation"] = validate_plan(plan, refs)
    text = call("writer", plan=plan)
    if flags[arm]["review"]:
        raw = call("reviewer", draft=text)
        validation = validate_review(raw, text)
        stages[-1]["validation"] = validation
        text = call("reviser", draft=text, feedback=revision_feedback(validation))
    if style:
        text = call("styler", text=text)
    return dict(
        arm=arm,
        seed=seed,
        style=style,
        stages=stages,
        final_text=text,
        passages=[r["id"] for r in refs],
    )


def make_jobs(archive, route, n):
    """Paired assignments. All branches start at a frozen D or M, never another rewrite."""
    require(route in ROUTES, "Unknown route")
    jobs = []
    for d, ids in selected(n).items():
        for q, model, seed in product(ids, MODELS, SEEDS):
            k = (d, model, q, seed)
            question = archive.questions[d][q]["question"]
            draft, revised = (archive.ai[*k, c] for c in ("D", "M"))
            review = revised["review"]

            def add(source, variant, request):
                source_row = archive.ai[*k, source]
                job = dict(
                    route=route,
                    domain=d,
                    model=model,
                    task_id=q,
                    seed=seed,
                    source=source,
                    source_sha256=source_row["text_sha256"],
                    source_finish=source_row["finish"],
                    variant=variant,
                    target_model=request["model"],
                    request_sha256=digest(request),
                )
                if route != "style":
                    job.update(
                        reviewer=model,
                        advice_count=len(review["accepted_issues"]) if route == "cross" else 0,
                        feedback_sha256=digest(feedback.encode()),
                    )
                jobs.append(dict(job, id=digest(job), payload=request))

            if route == "style":
                for arm, style in product(("D", "M"), STYLES):
                    add(arm, style, style_request(archive.ai[*k, arm]["text"], style, seed))
            else:
                feedback = revision_feedback(
                    review if route == "cross" else dict(review, accepted_issues=[])
                )
                for target, code in zip(MODELS, ("Q", "DS")):
                    add(
                        "D",
                        code,
                        stage(
                            "reviser",
                            target,
                            seed,
                            question,
                            [],
                            draft=draft["text"],
                            feedback=feedback,
                        ),
                    )
                pair = [{k: v for k, v in j["payload"].items() if k != "model"} for j in jobs[-2:]]
                require(pair[0] == pair[1], "Non-model variation in paired revision")
    require(
        len({j["id"] for j in jobs}) == len(jobs) == n * (48 if route == "style" else 16),
        "Assignment count mismatch",
    )
    # Interleave paired assignments deterministically to avoid time-of-day blocks by model.
    return sorted(jobs, key=lambda j: digest(["v32-order-1", j["id"]]))


def manifest(jobs, n):
    return dict(
        version="v32.1",
        route=jobs[0]["route"],
        n_per_domain=n,
        questions=selected(n),
        declared_calls=len(jobs),
        unique_requests=len({j["request_sha256"] for j in jobs}),
        frozen_sha256=file_sha(ROOT / "reference/frozen.json"),
        endpoint=PROTOCOL["model"]["base_url"],
        protocol_sha256=file_sha(ROOT / "source/protocol.json"),
        assignments=[{k: v for k, v in j.items() if k != "payload"} for j in jobs],
    )
