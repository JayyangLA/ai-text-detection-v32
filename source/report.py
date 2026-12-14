"""Readable, portable HTML reports. No external fonts, trackers or CDN assets."""

import os
from collections import Counter
from html import escape
from uuid import uuid4

from project import DOMAINS, SPECS
from workflow import atomic_json

TITLES = {"baseline": "继承基线", "cross": "交叉修订", "empty": "空反馈对照", "style": "写作风格"}
NOTES = {
    "baseline": "以下数据来自冻结的 D、S、R、M 答案。先看同一数据集下两种生成器的差距，再展开每个检测器的配对结果。",
    "cross": "Q 和 DS 分别代表 Qwen 与 DeepSeek。箭头左侧模型提供初稿和审阅，右侧模型修订。来源效应同时含审阅差异。",
    "empty": "两种来源均清空内容建议，保留程序词数检查。相同的空反馈请求复用交叉修订结果。",
    "style": "每次都从原始 D 或 M 独立改写。用中性改写控制再次生成，比较正式与通俗、改写前后 D 和 M 的差距。",
}
CSS = """
*{box-sizing:border-box}body{margin:0;color:#132e38;background:#f4f6f6;font:15px/1.65 system-ui,"Microsoft YaHei",sans-serif}
main{max-width:1150px;margin:auto;padding:32px 22px 80px}header{background:#0e3540;color:#fff;border-radius:17px;padding:30px 36px}
h1{font-size:clamp(24px,4vw,38px);margin:.3em 0}header p{color:#dae7e9;max-width:760px}header small{color:#99dbca;font-weight:bold;letter-spacing:2px}
nav{display:flex;gap:10px;flex-wrap:wrap}a{color:inherit}nav a{color:#c6f5e7;text-decoration:none;border:1px solid #477780;padding:4px 13px;border-radius:6px}
h2{font-size:23px;margin:32px 0 8px}h3{margin:12px 0 4px}p{margin:.45em 0 1em}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:12px;margin:16px 0}.cards div,article,details{border-radius:13px;background:white;border:1px solid #dce5e5;padding:14px 18px}
.cards b{display:block;font-size:24px;font-variant-numeric:tabular-nums}small,.sub{color:#496471}details{margin:10px 0;padding:12px 18px}summary{cursor:pointer;font-size:17px;font-weight:650}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;white-space:nowrap;font-size:14px;font-variant-numeric:tabular-nums}
th,td{padding:8px 12px;text-align:right;border-bottom:1px solid #e4eaeb}th:first-child,td:first-child{text-align:left}th{color:#506770;font-weight:600;background:#f5f8f9}
tbody tr:hover{background:#edf8f6}i{display:block;width:100%;height:4px;background:#e1edeb;border-radius:3px;overflow:hidden}i b{display:block;background:#09847d;height:100%}
.tight{letter-spacing:0;color:#59707c;font-size:12px}mark{background:#d6f4ea;color:#085d5b;padding:2px 6px;border-radius:4px}.note{border-left:4px solid #cc8441;padding:5px 14px;background:#fff9ef;margin:16px 0}
@media print{body{background:white}main{padding:0}header{color:#132e38;background:white;padding:0}header p,header small{color:#254650}nav{display:none}article,details{break-inside:avoid}.scroll{overflow:visible}}
"""


def save_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix("." + uuid4().hex + ".tmp")
    temp.write_text(text, encoding="utf8")
    os.replace(temp, path)


def table(headers, rows):
    return (
        '<div class="scroll"><table><thead><tr>'
        + "".join(f"<th>{x}</th>" for x in headers)
        + "</tr></thead><tbody>"
        + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
        + "</tbody></table></div>"
    )


def interval(x, scale=100):
    a, b = x["ci95"]

    def number(value):
        if abs(value) < 1e-12:
            return "0.00"
        return f"{scale*value:+.2f}" if abs(scale * value) >= 0.005 else f"{scale*value:+.2g}"

    return f"{number(x['estimate'])} <span class='tight'>[{number(a)}, {number(b)}]</span>"


def display(label):
    names = {
        "interaction": "交互效应 (A − B) − (C − D)",
        "reviser_average": "平均修订器效应",
        "source_average": "平均来源效应",
        "reviser_given_Q": "Q 初稿，换修订器 A − B",
        "reviser_given_DS": "DS 初稿，换修订器 C − D",
        "source_given_Q": "Q 修订，换来源 A − C",
        "source_given_DS": "DS 修订，换来源 B − D",
        "generator_gap_M_minus_D": "M 与 D 的生成器差距之差",
    }
    label = names.get(label, label)
    for old, new in [
        (">", " → "),
        (" - ", " − "),
        ("draft", "初稿"),
        ("archived M", "历史 M"),
        ("generator_gap_change_", "生成器差距变化 · "),
        ("gap_change_", "D 和 M 差距变化 · "),
        ("gap_vs_neutral_", "相对中性改写的差距变化 · "),
        ("original", "原文"),
        ("neutral", "中性"),
        ("formal", "正式"),
        ("plain", "通俗"),
    ]:
        label = label.replace(old, new)
    return escape(label)


def overview(group):
    for label, cell in group["cells"].items():
        u = cell["auroc"]["estimate"]
        fnr = cell["fnr"]["estimate"]
        yield (
            display(label),
            f"{u:.4f}<i><b style='width:{100*u:.2f}%'></b></i>",
            f"{fnr:.2%}",
            f"{cell['misses']} / {cell['n']}",
            f"{cell['mean_signed_score']['estimate']:.5f}",
        )


def effect_table(effects):
    return table(
        ["对比项", "Δ AUROC · pp", "Δ FNR · pp", "Δ 有向分数"],
        (
            (
                display(label),
                interval(x["auroc"]),
                interval(x["fnr"]),
                interval(x["mean_signed_score"], 1),
            )
            for label, x in effects.items()
        ),
    )


def render(stats, path, qc=None, rows=()):
    route = stats["route"]
    n = len(stats["questions"]["ASQA"])
    title = "v32 · " + TITLES[route]
    if "first_question_number" in stats:
        start = stats["first_question_number"]
        title += f" · 每域第 {start} 至 {start+n-1} 题"
    elif route == "cross" and n == 40:
        title += " · 每域 40 题合并"
    if stats.get("protocol") == "v32.style.2":
        title += " 2 · " + ("首次改写" if stats["selection"] == "first" else "纠偏流程的最终输出")
    intro = "v3 历史数据复算" if route == "baseline" else "v32 探索性实验"
    parts = [
        f'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title><style>{CSS}</style><main id="top">',
        f"<header><small>AI TEXT DETECTION　/　{intro}</small><h1>{title}</h1><p>{NOTES[route]}</p>",
        '<nav><a href="#ASQA">ASQA</a><a href="#LFRQA">LFRQA</a><a href="#compare">跨域差异</a></nav></header>',
    ]
    count = len(rows) if rows else 1280
    parts += (
        ['<section class="cards">']
        + [
            f"<div><small>{label}</small><b>{v}</b></div>"
            for label, v in [
                ("每域题数", n),
                (
                    "历史答案"
                    if route == "baseline"
                    else ("本表终稿" if n > 5 or stats.get("protocol") else "新增答案"),
                    f"{count:,}",
                ),
                ("每题种子", 2),
                ("本地检测器", 6),
                ("按题重抽样", f"{stats['replicates']:,}"),
            ]
        ]
        + ["</section>"]
    )
    parts.append(
        "<p>检测输入取前至多 128 个 GPT-2 token。D 直接写作，S 先规划，R 先检索，M 审阅后修订。Q 为 Qwen，DS 为 DeepSeek。各项差值都按左减右，AUROC 越高越容易区分，FNR 越高漏检越多。区间为未校正的配对 95% 百分位区间。</p>"
    )
    if n <= 5:
        parts.append(
            '<div class="note">小试用于检查流程和波动。每域只有少量独立问题，请勿按答案数推断样本量。</div>'
        )
    if route == "cross" and n in (35, 40):
        parts.append(
            '<div class="note">'
            + (
                "累计值包含每域 5 题小试。共 640 份，其中 80 份复用，560 份新生成。"
                if n == 40
                else "这里只统计每域第 6 至 40 题，已排除每域前 5 题小试。"
            )
            + "两域均沿用原 100 份人答。ASQA 中一份历史截断初稿影响两份修订，主表全部保留。</div>"
        )
    if stats.get("protocol") == "v32.style.2":
        parts.append(
            '<p class="note">本表按所选阶段统计。首次改写和最终输出存在重叠，完整请求用量见本次流程记录。</p>'
        )
    if qc:
        parts.append(
            "<h2>全文质量与修改程度</h2><article><p>异常标记全部保留。长度以空白分词，句长与可读性用英文启发式规则估计。实体和数字匹配不能证明事实正确。</p>"
        )
        parts.append(
            table(
                [
                    "组别",
                    "份数",
                    "词数 ±10% 内",
                    "词编辑率",
                    "Δ 平均句长",
                    "Δ ARI",
                    "数字变化",
                    "否定变化",
                ],
                (
                    (
                        display(k),
                        v["n"],
                        f"{v['within_10pct']:.1%}",
                        f"{v['word_edit_fraction']:.1%}",
                        f"{v['delta']['mean_sentence']:+.2f}",
                        f"{v['delta']['ari']:+.2f}",
                        v["flags"].get("numbers", 0),
                        v["flags"].get("negation", 0),
                    )
                    for k, v in qc["summary"].items()
                ),
            )
        )
        if route == "baseline":
            parts.append(
                "<p>此表比较冻结初稿 D 与历史修订稿 M。320 份初稿中有 1 份在生成时达到长度上限。修改程度按全文计算，检测仅用主视图。</p>"
            )
        else:
            counts = Counter()
            for r in rows:
                counts.update(r["usage"])
            parts.append(
                f"<p>按任务汇总输入 {counts['prompt_tokens']:,} tokens，输出 {counts['completion_tokens']:,} tokens。含复用任务，实际请求以调用记录为准。输出被截断 {sum(r['finish']!='stop' for r in rows)} 份。</p>"
            )
        parts.append(
            '<p><a href="../results/quality.json">逐份核验</a>　<a href="../results/paired_changes.json">逐份分数变化</a></p></article>'
        )
    for domain in DOMAINS:
        parts.append(f'<h2 id="{domain}">{domain}</h2>')
        key = {"baseline": "generator_gap_M_minus_D", "style": "Q/D | formal - plain"}.get(
            route, "interaction"
        )
        desc = {
            "baseline": "审阅前后，两个生成器的差距变化了多少？　(Q − DS)<sub>M</sub> − (Q − DS)<sub>D</sub>",
            "style": "Qwen 直接写作，正式减通俗",
        }.get(route, "交互效应，(Q→Q − Q→DS) − (DS→Q − DS→DS)")
        parts.append(
            "<article><h3>"
            + desc
            + '</h3><p class="sub">以百分点表示。域内使用同一套人类参照和冻结阈值。实际 FPR 来自 100 份人类测试答案。</p>'
        )
        top = []
        details = []
        for name, detector in stats["detectors"].items():
            label = SPECS[name]["display_name"]
            group = detector["domains"][domain]
            effect = group["effects"][key]
            top.append(
                [label, interval(effect["auroc"]), interval(effect["fnr"]), f"{group['human_fpr']:.0%}"]
            )
            details.append(
                f"<details><summary>{label}　<small>阈值 {group['threshold']:.8f} · 各条件与全部差值</small></summary>"
            )
            details.append(table(["条件", "AUROC", "FNR", "漏检 / 总数", "有向均分"], overview(group)))
            details.append("<h3>配对比较</h3>" + effect_table(group["effects"]) + "</details>")
        parts.append(table(["检测器", "Δ AUROC · pp", "Δ FNR · pp", "实际 FPR"], top) + "</article>")
        parts.extend(details)
    parts.append(
        '<h2 id="compare">跨域差异</h2><p>LFRQA 减 ASQA。两个题库独立抽样，FNR 使用各自领域的阈值。每个分数只在同一检测器内比较。</p>'
    )
    for name, det in stats["detectors"].items():
        parts.append(
            f"<details><summary>{SPECS[name]['display_name']}</summary>"
            + effect_table(det["LFRQA_minus_ASQA"])
            + "</details>"
        )
    parts.append(
        '<p class="sub">完整精度与检测器间差值见 <a href="../results/metrics.json">metrics.json</a>　·　返回 <a href="#top">顶部</a></p></main></html>'
    )
    save_text(path, "\n".join(parts))


def paired_changes(archive, rows):
    """One change per answer and detector, keyed back to the blinded full-text review."""
    for r in rows:
        k = tuple(r[f] for f in ("domain", "model", "task_id", "seed", "source"))
        source = archive.ai[k]
        change = {}
        for name, spec in SPECS.items():
            threshold = spec["operating_points"][r["domain"]]["threshold"]
            a, b = [item["scores"][name] * spec["sign"] for item in (source, r)]
            change[name] = dict(
                before=a,
                after=b,
                delta=b - a,
                before_positive=a > threshold,
                after_positive=b > threshold,
            )
        yield dict(
            id=r["id"],
            domain=k[0],
            model=k[1],
            task_id=k[2],
            seed=k[3],
            source=k[4],
            variant=r["variant"],
            detectors=change,
        )


def export_results(folder, stats, qc=None, rows=None, archive=None):
    results = folder / "results"
    if rows is not None:
        atomic_json(results / "quality.json", qc)
        atomic_json(results / "scored.json", rows)
        if archive is not None:
            atomic_json(results / "paired_changes.json", list(paired_changes(archive, rows)))
    atomic_json(results / "metrics.json", stats)
    render(stats, folder / "deliverables/REPORT.html", qc, rows or ())
