"""Full-text diagnostics. Flags are review prompts, never exclusion criteria."""

import re
import unicodedata
from collections import Counter, defaultdict
from statistics import fmean

from project import MODELS
from writing import bounds

TOKEN = re.compile(r"[^\W_]+(?:[’'-][^\W_]+)*", re.UNICODE)
NUMBER = re.compile(r"(?<!\w)[+−-]?(?:[$£€])?\d+(?:[.,:/-]\d+)*(?:%|°[CF]?|[a-zA-Z]+)?")
NEG = re.compile(
    r"\b(?:never|not|no|none|nothing|neither|without|cannot|nor|nobody|hardly|\w+n['’]t)\b", re.I
)
MODAL = re.compile(
    r"\b(?:may|might|could|possibly|likely|probably|uncertain|unknown|suggests?|apparently|reportedly|perhaps)\b",
    re.I,
)
ENTITY = re.compile(r"\b(?:[A-Z][\w-]*|[a-z]+[A-Z]\w+)\b")
STOP = set(
    "A An The That It He She Its This These Those In As On For And To Of At They There While With However If But By From When During Unlike Although".split()
)


def normalized(text):
    return unicodedata.normalize("NFKC", text).replace("’", "'")


def tokens(text):
    return TOKEN.findall(normalized(text).casefold())


def short_coverage(text, pairs):
    if not pairs:
        return None
    haystack = " " + " ".join(tokens(text)) + " "
    return fmean(
        any(" " + " ".join(tokens(ans)) + " " in haystack for ans in qa["short_answers"] if tokens(ans))
        for qa in pairs
    )


def edit_count(left, right):
    """Word-level Levenshtein distance, O(min(m,n)) memory."""
    if len(left) < len(right):
        left, right = right, left
    prev = list(range(len(right) + 1))
    for i, a in enumerate(left, 1):
        row = [i]
        for j, b in enumerate(right, 1):
            row.append(min(row[-1] + 1, prev[j] + 1, prev[j - 1] + (a != b)))
        prev = row
    return prev[-1]


def features(text):
    t = normalized(text)
    words = tokens(t)
    n = max(len(words), 1)
    cleaned = re.sub(r"\b(?:Mr|Mrs|Dr|Prof|St|Jr|Sr|vs|etc)\.|\b(?:[A-Z]\.){2,}", "abbr", t)
    sentences = max(1, len([s for s in re.split(r'[.!?]+(?:["’”)]*)\s+', cleaned) if s.strip()]))
    chars = sum(c.isalnum() for c in t)
    return dict(
        words=len(text.split()),
        mean_sentence=n / sentences,
        mean_word=chars / n,
        ari=4.71 * chars / n + 0.5 * n / sentences - 21.43,
        contractions_per_100=100 * len(re.findall(r"\b\w+'(?:t|ll|ve|re|d|m)\b", t, re.I)) / n,
    )


def markers(text):
    t = normalized(text)
    return dict(
        numbers=NUMBER.findall(t),
        names=[w for w in ENTITY.findall(t) if w not in STOP],
        negation=[w.lower() for w in NEG.findall(t)],
        uncertainty=[w.lower() for w in MODAL.findall(t)],
    )


def compare_text(source, target, pairs=None):
    a, b = tokens(source), tokens(target)
    before, after = features(source), features(target)
    lo, hi = bounds(source)
    changes, flags = {}, []
    right = markers(target)
    for kind, old in markers(source).items():
        new = right[kind]
        if new != old:
            flags.append(kind)
            changes[kind] = dict(
                removed=list((Counter(old) - Counter(new)).elements()),
                added=list((Counter(new) - Counter(old)).elements()),
                order_only=Counter(new) == Counter(old),
            )
    if not lo <= after["words"] <= hi:
        flags.append("outside_10pct")
    if "\n" in target.strip() or target.strip().startswith(("#", "-", "*", chr(96) * 3)):
        flags.append("format")
    return dict(
        source=before,
        target=after,
        delta={k: after[k] - v for k, v in before.items()},
        source_short_hit=short_coverage(source, pairs),
        target_short_hit=short_coverage(target, pairs),
        word_ratio=after["words"] / before["words"],
        within_10pct=lo <= after["words"] <= hi,
        within_70_90=70 <= after["words"] <= 90,
        same_text=source == target,
        word_edit_fraction=edit_count(a, b) / max(1, len(a), len(b)),
        token_jaccard=len(set(a) & set(b)) / max(1, len(set(a) | set(b))),
        changes=changes,
        flags=flags,
    )


def quality_group(r, variant=None):
    return "/".join(
        (r["domain"], ("Q", "DS")[MODELS.index(r["model"])], r["source"], variant or r["variant"])
    )


def evaluate(archive, records):
    by_id, groups = {}, defaultdict(list)
    for r in records:
        d, m, q, s, c = [r[k] for k in ("domain", "model", "task_id", "seed", "source")]
        source = archive.ai[d, m, q, s, c]["text"]
        metrics = compare_text(source, r["text"], archive.questions[d][q].get("qa_pairs"))
        if r["finish"] != "stop":
            metrics["flags"].append("generation_incomplete")
        if r["source_finish"] != "stop":
            metrics["flags"].append("source_incomplete")
        by_id[r["id"]] = metrics
        groups[quality_group(r)].append(metrics)
    summary = {}
    for group, rows in sorted(groups.items()):
        counts = Counter(flag for row in rows for flag in row["flags"])
        values = {
            k: fmean(r[k] for r in rows)
            for k in (
                "word_ratio",
                "within_10pct",
                "within_70_90",
                "same_text",
                "word_edit_fraction",
                "token_jaccard",
            )
        }
        if rows[0]["source_short_hit"] is not None:
            values.update(
                {k: fmean(r[k] for r in rows) for k in ("source_short_hit", "target_short_hit")}
            )
        summary[group] = dict(
            n=len(rows),
            **values,
            flags=dict(counts),
            delta={k: fmean(r["delta"][k] for r in rows) for k in rows[0]["delta"]},
        )
    return dict(summary=summary, details=by_id)
