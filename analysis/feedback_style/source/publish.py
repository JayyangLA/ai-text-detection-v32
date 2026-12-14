"""Build self-contained local reading views, QA tables and case notes."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import json
from common import HERE, PUB, OUT, FOLDERS, SPECS, read_json, digest, require
from report import save_text
from finding_tables import pp, bounds


def dataset():
    bundle = dict(
        window=read_json(OUT / "window.json"),
        names={n: v["display_name"] for n, v in SPECS.items()},
        notes={},
    )
    lines = [
        "# 同一份原文，具体改了什么？",
        "",
        "[回交互页](INDEX.html#reader) · [研究结论](FINDINGS_ZH.md) · [抽取方案](../PLAN_ZH.md)",
        "",
        "在交互页的逐稿对照中选择“固定样例”，切换修订模型或语体即可查看原文、意见、差异标色和检测判定。以下为 Codex 对照全文的核读记录。",
    ]
    for route, title, n, source in [
        ("empty", "保留意见与清空意见", 320, "feedback_notes"),
        ("style", "Style 旧版、首次与最终稿", 80, "style_notes"),
    ]:
        obj = read_json(OUT / (route + ".json"))
        for s, h in obj["metrics"].items():
            require(digest(read_json(FOLDERS[s] / "results/metrics.json")) == h, "Stale analysis")
        cases = read_json(OUT / (route + "_cases.json"))
        require(
            len(cases) == len({c["uid"] for c in cases}) == n and digest(cases) == obj["case_sha256"],
            "Bad cases",
        )
        bundle[route] = dict(**obj, cases=cases)
        notes = read_json(HERE / ("source/" + source + ".json"))
        require(len(notes) == (6 if n == 320 else 8), "Bad selection")
        lines.extend(["", "## " + title, ""])
        index = {c["uid"]: c for c in cases}
        for uid, comment in notes.items():
            c = index[uid]
            name = "Qwen" if c["model"] == "Q" else "DeepSeek"
            lines.extend(
                [
                    f"### {c['domain']} 第 {c['number']} 题 · {name} · {c['seed']} · {c['arm']}",
                    "",
                    c["question"],
                    "",
                    comment,
                    "",
                ]
            )
        bundle["notes"][route] = notes
    return bundle, lines


def line(vals):
    return "| " + " | ".join(map(str, vals)) + " |"


def tables(data):
    headers = [
        ["域", "检测器", "保留减清空 [95%]", "同时 95%", "Q 稿", "DS 稿", "差中差 [95%]"],
        [
            "域",
            "检测器",
            "原审阅 R",
            "清空后 R [95%]",
            "全部反馈差",
            "有建议 FNR 差 [95%]",
            "保留 / 清空漏检",
        ],
        ["域", "检测器", "旧版", "首次", "最终 [95%]", "最终减旧版 [95%]", "最终减首次"],
        [
            "阶段",
            "分支",
            "词数合规",
            "过长",
            "超出总词数",
            "触发任一检查",
            "编辑率",
            "平均句长",
            "平均词长",
            "超出视图",
        ],
    ]
    result = [[line(h), line(["---", "---"] + ["---:"] * (len(h) - 2))] for h in headers]

    def p(obj):
        return pp(obj["estimate"])

    def z(obj):
        return p(obj) + " " + bounds(obj["ci95"])

    for d, group in data["empty"]["domains"].items():
        for name, cell in group["detectors"].items():
            r = cell["results"]
            m = cell["misses"].values()
            a = r["active"]["auroc"]
            prefix = [d, data["names"][name]]
            result[0].append(
                line(
                    prefix
                    + [
                        z(a),
                        bounds(a["simultaneous95"]),
                        p(r["active_Q"]["auroc"]),
                        p(r["active_DS"]["auroc"]),
                        z(r["active_interaction"]["auroc"]),
                    ]
                )
            )
            result[1].append(
                line(
                    prefix
                    + [
                        p(r["all_R_with"]["auroc"]),
                        z(r["all_R_empty"]["auroc"]),
                        p(r["all"]["auroc"]),
                        z(r["active"]["fnr"]),
                        f'{sum(i["left"] for i in m)} / {sum(i["right"] for i in m)}',
                    ]
                )
            )
            t = data["style"]["domains"][d][name]["results"]
            result[2].append(
                line(
                    prefix
                    + [
                        fmt(t[k + "_formal_plain"]["auroc"])
                        for k, fmt in zip(
                            ["old", "first", "final", "final-old", "final-first"], [p, p, z, z, p]
                        )
                    ]
                )
            )
    for stage, s in zip(["old", "first", "final"], ["原版", "首次", "最终"]):
        for k, v in zip(["neutral", "formal", "plain"], ["中性", "正式", "通俗"]):
            b = data["style"]["quality"][stage][k]
            result[3].append(
                line(
                    [
                        s,
                        v,
                        b["words_ok"],
                        b["above"],
                        b["excess"],
                        b["failed"],
                        f'{b["edit"]:.1%}',
                        f'{b["mean_sentence"]:.2f}',
                        f'{b["mean_word"]:.2f}',
                        b["truncated"],
                    ]
                )
            )
    return ["\n".join(t) for t in result]


def main():
    data, lines = dataset()
    PUB.mkdir(parents=True, exist_ok=True)
    save_text(PUB / "READING_ZH.md", "\n".join(lines).rstrip() + "\n")
    view = (HERE / "source/report.html").read_text(encoding="utf8")
    js = (HERE / "source/report.js").read_text(encoding="utf8")
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    save_text(PUB / "INDEX.html", view.replace("__CODE__", js).replace("__DATA__", payload))
    text = (HERE / "source/findings.md").read_text(encoding="utf8")
    for i, t in enumerate(tables(data)):
        key = f"__TABLE{i}__"
        require(text.count(key) == 1, "Missing table")
        text = text.replace(key, t)
    save_text(PUB / "FINDINGS_ZH.md", text)
    print("CASE FILES", len(payload))


if __name__ == "__main__":
    main()
