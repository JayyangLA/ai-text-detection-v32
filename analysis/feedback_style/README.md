# 空反馈与 Style 2　·　2026-12-13

[交互总览](deliverables/INDEX.html) · [研究结论](deliverables/FINDINGS_ZH.md) · [核读记录](deliverables/READING_ZH.md) · [分析约定](PLAN_ZH.md) · [项目首页](../../README.md)

## 阅读顺序

- 空反馈页默认显示同一初稿、同一修订模型下保留意见减清空意见。选择“全部”可回到每域 40 题。点选检测器可查看实际漏检和两种条件下的修订模型差异。逐稿区可按有无意见、是否改变判定、固定样例筛选。
- [Style 2 页](deliverables/INDEX.html#style)先看三个版本的词数和纠偏，再看按同一原文配对的正式减通俗。先选语体，再筛选最终仍有标记的稿件。首次没有触发规则时，首次与最终显示同一份输出。检查“词数合规”和“规则全部通过”时要注意分母。
- 逐稿编号依次表示域、题序、初稿来源、种子及 D 或 M。D 为直接写作，M 为历史审阅修订。两条实验都从历史材料单独出发。

## 从汇总到单条数据

| 主题 | 数据与报告 |
| --- | --- |
| 空反馈 | [新增配对差](results/empty.csv) · [数值和用量](results/empty.json) · [输入与修订](results/empty_cases.json) · [分层报告](../../experiments/empty/n40/deliverables/REPORT.html) · [原审阅对照](../../experiments/cross/n40/deliverables/REPORT.html) |
| Style 2 | [跨阶段配对差](results/style.csv) · [数值和用量](results/style.json) · [三阶段全文](results/style_cases.json) · [旧版](../../experiments/style/n05/deliverables/REPORT.html) · [首次](../../experiments/style_v2/n05/first/deliverables/REPORT.html) · [最终](../../experiments/style_v2/n05/final/deliverables/REPORT.html) |
| 额外检查 | [空反馈的检测器差值和清空后 R 同时区间](results/empty_sensitivity.json) · [Style 的检测器差值](results/style_sensitivity.json) · [核验程序](source/verify.py)会生成 results/validation.json |

CSV 的 pp、low、high 为百分点和逐项 95% 区间，sim_low 与 sim_high 只在预定主比较中填写。JSON 保留比例。空反馈的 active 表示原本有意见的初稿，all 表示全部初稿。后缀 Q、DS 固定修订模型，source_Q、source_DS 则固定初稿来源。R_with 与 R_empty 分别为保留或清空意见时的 Qwen 减 DeepSeek，interaction 为两者之差。Style 2 中 old、first、final 表示旧版、首次、最终，final-first 表示逐轮直接求差。formal_plain 为正式减通俗，neutral_original 为中性减原文。

## 本地复算

在 v32 根目录运行。保留当前清单、回执和缓存时不需要密钥。前两条评分命令仅在需要重新导出原始报告时使用，后续脚本读取已完成的结果。全部统计以完整配对为前提。

~~~powershell
$py = 'F:/Anaconda/envs/harness/python.exe'
$s = 'analysis/feedback_style/source'
& $py -I -B -X utf8 v32.py evaluate --route empty --n 40
& $py -I -B -X utf8 v32.py evaluate --route style --protocol controlled
& $py -I -B -X utf8 "$s/test_paired.py"
& $py -I -B -X utf8 "$s/compile.py"
& $py -I -B -X utf8 "$s/sensitivity.py"
& $py -I -B -X utf8 "$s/window.py"
& $py -I -B -X utf8 "$s/publish.py"
& $py -I -B -X utf8 "$s/verify.py"
~~~

- [配对计算](source/paired.py)在每轮重新计算有建议的初稿总数。删题分析固定人答，删掉指定题的全部机答。额外[核算](source/sensitivity.py)按有向分数秩和人答出现频次直接计算，核对主要比较和变化区间。
- [检查程序](source/checks.py)从本机回执还原请求并核对初稿、词数、输入截取、检测器缓存、阈值和区间。分析沿用项目内既有独立统计实现。分阶段重跑可用 `compile.py empty` 或 `compile.py style`。
- [短输入检查](source/window.py)只在观察到正式与通俗的对比变化后增加。只算 AUROC，对人答和机答同时取前至多 64 个 GPT-2 token。复用小试同项目中的人答与旧稿缓存。首次和最终分支按输入摘要合并推理，再恢复到各自的配对位置。[短输入结果](results/window.json)列出两种窗口的阶段差和变化之差。
- [网页测试](source/test_ui.cjs)需在本机 Node 环境提供 Playwright 和 Chromium，可将 CHROME_PATH 指向本机 Chrome。测试只打开本地报告，并阻止外部请求。
- 含全文的交互页、实验数据与回执仅作本地研究。研究结论中的表格从汇总数据生成，正文针对本轮固定数据撰写。
