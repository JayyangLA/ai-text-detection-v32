"""A local HTML explorer. Exposes only research data, never HTTP identifiers or credentials."""

import json
import sys
from itertools import product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen import AUDIT_QUESTIONS, DELIVERY, HERE, NAMES, OUT, REPORTS
from project import DOMAINS, MODELS, SEEDS, SPECS, Archive, file_sha, require
from report import save_text
from workflow import read_json


def sample(r):
    return dict(
        text=r["text"],
        view=r["view"],
        words=len(r["text"].split()),
        finish=r["finish"],
        scores={n: v * SPECS[n]["sign"] for n, v in r["scores"].items()},
    )


def annotations(index):
    notes = read_json(HERE / "source/reading.json")
    lines = [
        "# 同一份初稿与意见，两种修订怎样回应？",
        "",
        "按[事先约定](../PLAN_ZH.md)，每域固定第 6、13、20、27、34、40 题，取 Qwen、种子 1729 的同一份初稿，比较两份终稿。另核查 ASQA 第 35 题的截断初稿及其两份修订。共读 13 份初稿、26 份终稿。",
        "",
        "以下为 Codex 对输出、原意见及[本地题库](../../../data/questions.json)的对照核读。题库标签是固定的历史参照。表格记录能定位的改变，不统计人类评分或总体事实错误率。",
        "",
        "[打开逐题阅读区](CROSS.html#examples) · [返回研究结论](FINDINGS_ZH.md)",
    ]
    for domain in DOMAINS:
        lines += [
            "",
            "## " + domain,
            "",
            "| 题序与主题 | 有效意见 | Qwen 修订 | DeepSeek 修订 | 核读要点 |",
            "| --- | ---: | --- | --- | --- |",
        ]
        for n in AUDIT_QUESTIONS:
            block = index[domain][n - 1]["cases"]["Q1729"]
            title, q, ds, note = notes.pop(domain + str(n))
            block["note"] = dict(title=title, Q=q, DS=ds, summary=note)
            lines.append(f"| {n} · {title} | {len(block['issues'])} 条 | {q} | {ds} | {note} |")
    title, q, ds, note = notes.pop("ASQA35")
    block = index["ASQA"][34]["cases"]["DS2718"]
    require(block["draft"]["finish"] == "length" and not notes, "Unexpected audit selection")
    block["note"] = dict(title=title, Q=q, DS=ds, summary=note)
    lines += [
        "",
        "## 单列截断初稿 · ASQA 35 · " + title,
        "",
        "此题为 DeepSeek 初稿，种子 2718。",
        "",
        "**Qwen 修订**　" + q,
        "",
        "**DeepSeek 修订**　" + ds,
        "",
        note,
        "",
        "主分析保留两份终稿。交互页在 ASQA 各检测器下另列删去该题全部来源与种子后的修订差，便于核查影响。",
    ]
    save_text(DELIVERY / "READING_ZH.md", "\n".join(lines) + "\n")


def data(a):
    report = read_json(OUT / "summary.json")
    for g, path in REPORTS.items():
        require(
            file_sha(path / "results/metrics.json") == report[g]["metrics_sha256"], "Stale statistics"
        )
    index = {}
    for d in DOMAINS:
        index[d] = []
        for i, q in enumerate(a.ids[d], 1):
            item = dict(number=i, text=a.questions[d][q]["question"], cases={})
            for (m, code), s in product(zip(MODELS, NAMES), SEEDS):
                origin = a.ai[d, m, q, s, "D"]
                issues = a.ai[d, m, q, s, "M"]["review"]["accepted_issues"]
                item["cases"][code + str(s)] = dict(draft=sample(origin), issues=issues)
            index[d].append(item)
    for r in read_json(REPORTS["all"] / "results/scored.json"):
        d = r["domain"]
        k = NAMES[MODELS.index(r["model"])] + str(r["seed"])
        block = index[d][a.ids[d].index(r["task_id"])]["cases"][k]
        require(r["variant"] not in block, "Duplicate reviser")
        block[r["variant"]] = sample(r)
    require(
        all(
            set(b) == {"draft", "issues", "Q", "DS"}
            for doc in index.values()
            for q in doc
            for b in q["cases"].values()
        ),
        "Missing case",
    )
    annotations(index)
    report.update(questions=index, names={k: v["display_name"] for k, v in SPECS.items()})
    return report


def main():
    payload = json.dumps(
        data(Archive()), ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).replace("<", r"\u003c")
    page = (HERE / "source/cross.html").read_text(encoding="utf8")
    require(page.count("__DATA__") == 1, "Broken template")
    output = DELIVERY / "CROSS.html"
    save_text(output, page.replace("__DATA__", payload))
    print("Local report", output.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
