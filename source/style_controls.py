"""Controlled Style rules. Pure request and audit functions. No score or network input."""

import json
import re
from collections import Counter

from project import MODELS, ROOT, require
from quality import NUMBER, compare_text, edit_count, markers, normalized, tokens
from workflow import digest, read_json
from style import STYLES, bounds

SETTINGS = ROOT / "experiments/style_v2/protocol.json"
SPEC = read_json(SETTINGS)
VERSION = SPEC["id"]
PROMPTS = ROOT / "skills/style_v2"
require(tuple(SPEC["styles"]) == STYLES and SPEC["model"] == MODELS[0], "Unexpected Style version")
require(SPEC["max_repairs"] == 1 and SPEC["word_tolerance_percent"] == 10, "Unsupported Style settings")
require(SPEC["selection"] == "one_repair_if_flagged_else_first", "Unknown selection")
# Literal checks are review aids. They cannot establish whether meaning is preserved.
FORCE = re.compile(
    r"\b(?:must|shall|should|may|might|could|can|would|will|ought|probably|possibly|likely|unlikely|usually|typically|sometimes|always|never|perhaps|reportedly|apparently|approximately|roughly|about|at least|at most|up to)\b",
    re.I,
)
SCOPE = re.compile(
    r"\b(?:if|unless|except|only|without|neither|nor|no|not|none|nothing|never|cannot|hardly)\b|n't\b",
    re.I,
)
UNITS = re.compile(
    r"(?<!\w)(?:\d+(?:,\d{3})*(?:\.\d+)?\s*(?:%|°[CF]|kg|g|kilograms?|grams?|miles?|meters?|metres?|pounds?|lbs?|ounces?|oz|km|cm|mm|m|hours?|minutes?|seconds?|days?|years?|mph|km/h|kb|mb|gb|tb|bytes?|bits?))(?!\w)",
    re.I,
)
TECH = re.compile(
    r"(?:https?://[^\s<>]+|"
    + chr(96)
    + r"[^"
    + chr(96)
    + r"\n]+"
    + chr(96)
    + r"|\b[A-Za-z]+\d+(?:\.\d+)+\b)"
)
ENDING = re.compile(r'[.!?]+(?:["”\')\]]*)\s+(?=[A-Z0-9])')


def invariants(text):
    text = normalized(text)
    # Keep the modal when polarity is expressed by an English contraction.
    words = text.casefold()
    for old, new in (("won't", "will not"), ("can't", "can not"), ("cannot", "can not")):
        words = re.sub(r"\b" + old + r"\b", new, words)
    words = re.sub(r"n['’]t\b", " not", words)
    return dict(
        numbers=NUMBER.findall(text),
        quantities=[re.sub(r"\s+", "", s) for s in UNITS.findall(text)],
        modality=FORCE.findall(words),
        scope=SCOPE.findall(words),
        literals=TECH.findall(text),
    )


def boundaries(text):
    # Heuristic sentence count is used for neutral review only.
    t = re.sub(r"\b(?:Mr|Mrs|Ms|Dr|Prof|St|Jr|Sr|vs|etc)\.|\b(?:[A-Z]\.){2,}", "abbr", normalized(text))
    return 1 + len(ENDING.findall(t.strip()))


def constraints(text, style):
    require(style in STYLES, "Unknown style")
    lo, hi = bounds(text)
    values = dict(target_words=len(text.split()), min_words=lo, max_words=hi)
    if style == "neutral":
        values["neutral_edit_budget"] = max(1, len(tokens(text)) * SPEC["neutral_edit_percent"] // 100)
    return values


def inspect(text, version, style, finish="stop"):
    require(bool(text.strip() and version.strip()), "No text for comparison")
    limits = constraints(text, style)
    actual = len(version.split())
    reasons = []
    if actual > limits["max_words"]:
        reasons.append("above_maximum")
    if actual < limits["min_words"]:
        reasons.append("below_minimum")
    if finish != "stop":
        reasons.append("incomplete")
    if "\n" in version.strip() or version.lstrip().startswith(("#", "*", "- ", chr(96) * 3)):
        reasons.append("format")
    before, after = invariants(text), invariants(version)
    changes = {k: dict(expected=v, observed=after[k]) for k, v in before.items() if after[k] != v}
    reasons.extend(changes)
    distance = edit_count(tokens(text), tokens(version))
    if distance == 0:
        reasons.append("unchanged_wording")
    if style == "neutral":
        if distance > limits["neutral_edit_budget"]:
            reasons.append("neutral_edit_budget")
        if boundaries(text) != boundaries(version):
            reasons.append("neutral_sentences")
    names = [Counter(markers(t)["names"]) for t in (text, version)]

    # Do not automatically repair based on sentence-initial capitals.
    def protected(words):
        return [s for s in words if s.isupper() or any(c.isupper() for c in s[1:])]

    return dict(
        reasons=reasons,
        repair=bool(reasons),
        limits=limits,
        observed_words=actual,
        distance=distance,
        changes=changes,
        words_ok=limits["min_words"] <= actual <= limits["max_words"],
        name_review=dict(removed=protected(names[0] - names[1]), added=protected(names[1] - names[0])),
    )


def request(source, style, seed, prior=None, *, model=SPEC["model"]):
    shared = (PROMPTS / "shared.md").read_text(encoding="utf8").strip()
    user = {**constraints(source, style), "protected": invariants(source), "source_text": source}
    rule = (PROMPTS / (style + ".md")).read_text(encoding="utf8").strip()
    if prior is not None:
        report = inspect(source, prior["text"], style, prior["finish"])
        require(report["repair"], "Repair requested without a trigger")
        user.update(
            prior_attempt=prior["text"],
            observed_words=report["observed_words"],
            failed_checks=report["reasons"],
            observed_word_edits=report["distance"],
        )
    content = json.dumps(user, ensure_ascii=False, separators=(",", ":"))
    return dict(
        model=model,
        seed=seed,
        messages=[
            dict(role="system", content=shared + "\n\n" + rule),
            dict(role="user", content=content),
        ],
        **SPEC["sampling"],
    )


def run_assignment(source, style, seed, identity, send, *, model=SPEC["model"], expected_first=None):
    """Always use a triggered second version, even if its checks still fail."""
    history = []
    for stage in ("first", "repair"):
        previous = history[0]["response"] if history else None
        payload = request(source, style, seed, previous, model=model)
        if previous is None and expected_first is not None:
            require(digest(payload) == expected_first, "Changed first request")
        # Tie a second call to the exact first output, never another assignment.
        slot = digest(
            [VERSION, identity, stage, digest(previous["text"].encode()) if previous else None]
        )
        result = send(payload, slot)
        require(result["finish"] in ("stop", "length"), "Unsupported finish")
        report = inspect(source, result["text"], style, result["finish"])
        history.append(
            dict(stage=stage, slot=slot, request_sha256=digest(payload), response=result, checks=report)
        )
        if not report["repair"]:
            break
    return dict(
        history=history, selected=history[-1]["stage"], unresolved=history[-1]["checks"]["repair"]
    )


def replay(source, row):
    """Apply checks to an existing first version without fabricating a repaired outcome."""
    check = inspect(source, row["text"], row["variant"], row["finish"])
    require(check["words_ok"] == compare_text(source, row["text"])["within_10pct"], "Word count drift")
    return check
