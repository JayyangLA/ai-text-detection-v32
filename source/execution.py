"""Explicit network boundary, immutable requests, bounded spending and safe resume."""

import json
import os
import time
from collections import Counter
from pathlib import Path

from live_transport import HTTPTransport
from project import require
from workflow import TransportFailure, atomic_json, digest, now, read_json
from writing import PROTOCOL, manifest

ENDPOINT = "https://dashscope.aliyuncs.com/compatible-mode/v1"


def save_once(path, data):
    if path.exists():
        require(read_json(path) == data, f"Frozen file differs: {path}. Use a new run directory.")
    else:
        atomic_json(path, data)


def plan(folder, jobs, n):
    record = manifest(jobs, n)
    save_once(folder / "plan.json", record)
    return {k: v for k, v in record.items() if k not in ("assignments", "questions")}


def slot(job):
    # Never collapse an independent D/M style assignment. Reuse the unaltered
    # feedback condition for an empty-control assignment when inputs coincide.
    if job["route"] == "style":
        return job["id"]
    return digest(["revision", job["domain"], job["task_id"], job["model"], job["seed"]])


class Ledger:
    def __init__(self, folder, limit=0, transport=None, retry=False):
        self.folder = Path(folder)
        self.limit = limit
        self.attempts = 0
        self.hits = 0
        self.transport = transport
        self.retry = retry
        require(0 <= limit <= 100000, "Invalid call cap")
        require(PROTOCOL["model"]["base_url"] == ENDPOINT, "Unrecognized generation endpoint")

    def key(self, request, assignment):
        return digest([ENDPOINT, assignment, request])

    def cached(self, request, assignment):
        path = self.folder / self.key(request, assignment) / "response.json"
        if not path.is_file():
            return None
        data = read_json(path)
        result = data["result"]
        require(
            data["request"] == request
            and data["slot"] == assignment
            and digest(result) == data["result_sha256"]
            and result["model_returned"] == request["model"]
            and result["text"].strip(),
            f"Corrupted response: {path}",
        )
        return result

    def send(self, request, assignment="custom"):
        saved = self.cached(request, assignment)
        if saved:
            self.hits += 1
            return saved
        require(self.attempts < self.limit, "Call cap reached. Completed responses are saved.")
        key = self.key(request, assignment)
        path = self.folder / key
        path.mkdir(parents=True, exist_ok=True)
        if self.transport is None:
            self.transport = HTTPTransport(ENDPOINT, os.environ.get("DASHSCOPE_API_KEY", ""))
        # Exclusive creation before submission. A crash or ambiguous network error
        # must be resolved explicitly before another paid attempt.
        previous = list(path.glob("attempt-*.json"))
        require(not previous or self.retry, f"Unresolved attempt {key}. Check billing before --retry.")
        attempt = path / f"attempt-{len(previous)+1:03d}.json"
        stamp = dict(submitted=now(), request_sha256=digest(request), status="pending")
        with attempt.open("x", encoding="utf8") as handle:
            json.dump(stamp, handle)
        self.attempts += 1
        start = time.monotonic()
        try:
            response = self.transport.send(request, {})
            choice = response["choices"][0]
            text, finish = choice["message"]["content"], choice["finish_reason"]
            require(isinstance(text, str) and text.strip(), "Missing response text")
            require(response["model"] == request["model"], "Returned model differs from frozen model")
            require(finish in ("stop", "length"), "Unexpected completion reason")
            usage = {k: int(response["usage"][k]) for k in ("prompt_tokens", "completion_tokens")}
            require(min(usage.values()) >= 0, "Invalid token usage")
            result = dict(
                text=text,
                finish=finish,
                model_returned=response["model"],
                usage=usage,
                received=now(),
                duration_s=round(time.monotonic() - start, 4),
                provider_id=response.get("id"),
            )
        except (TransportFailure, ValueError, KeyError, IndexError, TypeError) as e:
            code = e.code if isinstance(e, TransportFailure) else "invalid_provider_response"
            atomic_json(attempt, dict(stamp, status="failed", code=code, possible_charge=True))
            raise RuntimeError(f"{code} on {key}. Check usage before retrying.") from None
        atomic_json(
            path / "response.json",
            dict(slot=assignment, request=request, result=result, result_sha256=digest(result)),
        )
        atomic_json(attempt, dict(stamp, status="completed", usage=usage))
        return result


def execute(jobs, ledger):
    for i, job in enumerate(jobs, 1):
        require(digest(job["payload"]) == job["request_sha256"], "Request manifest mismatch")
        ledger.send(job["payload"], slot(job))
        if i % 20 == 0 or i == len(jobs):
            print(
                f"{job['route']} {i}/{len(jobs)} | new {ledger.attempts} | cached {ledger.hits}",
                flush=True,
            )


def collect(jobs, ledger):
    records = []
    for job in jobs:
        result = ledger.cached(job["payload"], slot(job))
        require(result is not None, f"Incomplete plan, missing {job['id']}")
        meta = {k: v for k, v in job.items() if k != "payload"}
        records.append(dict(meta, **result, text_sha256=digest(result["text"].encode())))
    return records


def status(jobs, ledger):
    counts = Counter()
    for job in jobs:
        result = ledger.cached(job["payload"], slot(job))
        if result:
            counts[result["finish"]] += 1
            counts.update(result["usage"])
        else:
            counts["missing"] += 1
    return dict(counts)
