"""Portable, read-only baseline and provenance checks."""

import hashlib
import math
from itertools import product
from pathlib import Path

from review_tools import length_report, revision_feedback
from workflow import digest, read_json, read_jsonl, sanitized_passages

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "reference"
DATA = ROOT / "data"
# Public checkouts can render CLI help and run synthetic Style tests without raw data.
# Archive construction always requires the actual experiment files.
DESIGN_PATH = DATA / "design.json"
DETECTORS_PATH = REFERENCE / "detectors.json"
DESIGN = read_json(DESIGN_PATH) if DESIGN_PATH.is_file() else {
    "models": [read_json(ROOT / "source/protocol.json")["model"]["id"]],
    "domains": ["ASQA", "LFRQA"],
    "seeds": [1729, 2718],
}
MODELS = tuple(DESIGN["models"])
DOMAINS = tuple(DESIGN["domains"])
SEEDS = tuple(DESIGN["seeds"])
ARMS = ("D", "S", "R", "M")
CONFIG = read_json(DETECTORS_PATH) if DETECTORS_PATH.is_file() else {"detectors": []}
SPECS = {s["id"]: s for s in CONFIG["detectors"]}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def resolve_path(value):
    p = (ROOT / value).resolve()
    require(p.is_relative_to(ROOT), f"Path outside project: {value}")
    return p


def file_sha(p):
    with Path(p).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def inspect_asset(config, asset_id, *, full_hash=True):
    spec = config["models"][asset_id]
    path = resolve_path(spec["path"])
    missing = []
    for name, sha in spec["sha256"].items():
        p = resolve_path(path / name)
        if not p.is_file():
            missing.append(name)
        elif full_hash:
            require(file_sha(p) == sha, f"Changed weight or tokenizer: {asset_id}/{name}")
    return dict(path=str(path), missing=missing)


def verify_files(full=False):
    require(
        DESIGN_PATH.is_file() and DETECTORS_PATH.is_file() and (REFERENCE / "frozen.json").is_file(),
        "需要本地实验档案 data/ 和 reference/。公开版离线测试见 RUNBOOK_ZH.md。",
    )
    frozen = read_json(REFERENCE / "frozen.json")
    for name, sha in frozen.items():
        if full or not name.startswith(("resources/", "data/lotte/")):
            require(file_sha(resolve_path(name)) == sha, f"Changed frozen input: {name}")
    if full:
        for asset in CONFIG["models"]:
            require(not inspect_asset(CONFIG, asset)["missing"], f"Missing model files: {asset}")
        for p in ROOT.rglob("*"):
            if p.is_symlink() or (p.is_file() and p.stat().st_nlink > 1):
                raise ValueError(f"External or shared link: {p}")
    return dict(
        frozen_files=len(frozen),
        model_files=sum(len(m["sha256"]) for m in CONFIG["models"].values()),
        all_assets_hashed=full,
    )


def selected(n):
    require(1 <= n <= 40, "Use 1–40 questions per domain")
    return {d: (DESIGN["original20"][d] + DESIGN["new20"][d])[:n] for d in DOMAINS}


def score_key(row):
    return tuple(row[k] for k in ("domain", "model", "task_id", "seed", "condition"))


class Archive:
    def __init__(self):
        verify_files()
        self.questions = read_json(DATA / "questions.json")
        self.passages = {}
        for part in ("original20", "new20"):
            frozen = read_json(DATA / f"retrieval_{part}.json")
            self.passages.update(frozen["passages"])
        answers = read_jsonl(REFERENCE / "answers.jsonl")
        self.ai = {score_key(r): r for r in answers}
        humans = read_jsonl(REFERENCE / "humans.jsonl")
        self.human = {(r["domain"], r["split"], r["task_id"]): r for r in humans}
        self.ids = selected(40)
        require(len(self.human) == len(humans) == 400, "Incomplete/duplicate human pool")
        expected = {
            (d, m, q, s, c) for d in DOMAINS for m, q, s, c in product(MODELS, self.ids[d], SEEDS, ARMS)
        }
        require(set(self.ai) == expected and len(answers) == 1280, "Incomplete/duplicate baseline")
        for r in answers + humans:
            require(
                set(r["scores"]) == set(SPECS) and all(map(math.isfinite, r["scores"].values())),
                "Incomplete or nonfinite score",
            )
        for d in DOMAINS:
            bank = set(self.questions[d])
            test, cal = (set(self.people(d, split)) for split in ("test", "calibration"))
            require(
                test == bank and len(test) == len(cal) == 100 and not test & cal, "Human split mismatch"
            )
            ranked = sorted(
                bank - {DESIGN["excluded"][d]},
                key=lambda i: digest((DESIGN["hash_prefix"][d] + "|" + i).encode()),
            )
            require(
                ranked == self.ids[d] + DESIGN["reserve"][d] and len(ranked) == 99, "Cohort mismatch"
            )
            for q in self.ids[d]:
                require(len(self.evidence(d, q)) == 3, "Missing BM25 references")
        for k, r in self.ai.items():
            require(r["text_sha256"] == digest(r["text"].encode()), "Answer hash mismatch")
            if k[-1] == "M":
                draft = self.ai[*k[:-1], "D"]["text"]
                review = r["review"]
                require(
                    review["parse_status"] == "valid"
                    and review["length_report"] == length_report(draft)
                    and all(i["quote"] in draft for i in review["accepted_issues"]),
                    "Review/draft mismatch",
                )
        pilot = read_json(REFERENCE / "pilot.json")
        keys = [(d, m, q, s) for d in DOMAINS for q, m, s in product(self.ids[d][:5], MODELS, SEEDS)]
        require(len(pilot) == len(keys) == 40, "Pilot size mismatch")
        for k, old in zip(keys, pilot):
            v = self.ai[*k, "M"]["review"]
            require(
                k == tuple(old[f] for f in ("domain", "draft_model", "question", "seed"))
                and old["draft_sha256"] == self.ai[*k, "D"]["text_sha256"]
                and old["full_feedback_sha256"] == digest(revision_feedback(v).encode())
                and old["empty_feedback_sha256"]
                == digest(revision_feedback(dict(v, accepted_issues=[])).encode()),
                "Pilot input differs from approved design",
            )

    def people(self, d, split="test"):
        return {q: r for (domain, part, q), r in self.human.items() if (domain, part) == (d, split)}

    def evidence(self, d, q):
        passages = self.questions[d][q]["passages"] if d == "ASQA" else self.passages[q]
        return sanitized_passages(passages)
