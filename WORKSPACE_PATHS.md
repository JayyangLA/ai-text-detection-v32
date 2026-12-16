# v32 项目导航

[项目首页](README.md) · [浏览器阅读版](analysis/deliverables/README.html) · [交互讲解](analysis/deliverables/WALKTHROUGH.html) · [一页简报](analysis/deliverables/PROGRESS_ZH.md) · [实验协议](experiments/PROTOCOL_ZH.md) · [离线复算](RUNBOOK_ZH.md) · [验证记录](verification/REPORT_ZH.md)

## 01　多模型协作

| 想了解什么 | 报告和原始数据 |
| --- | --- |
| 同一份初稿交给两个模型，检测结果相差多少 | [交叉修订总览](analysis/cross_40/deliverables/CROSS.html) · [研究结论](analysis/cross_40/deliverables/FINDINGS_ZH.md) · [13 份初稿逐题核读](analysis/cross_40/deliverables/READING_ZH.md) |
| 如何区分小试和复验 | [每域前 5 题](experiments/cross/n05/deliverables/REPORT.html) · [后 35 题](experiments/cross/rest35/deliverables/REPORT.html) · [合并 40 题](experiments/cross/n40/deliverables/REPORT.html) · [分组记录](analysis/cross_40/results/cohorts.json) |
| 比较不同检测器与输入长度 | [配对差值 CSV](analysis/cross_40/results/contrasts.csv) · [完整统计](analysis/cross_40/results/summary.json) · [复算方法](analysis/cross_40/README.md) |
| 清空内容建议后，修订差是否保留 | [空反馈对照](analysis/feedback_style/deliverables/INDEX.html) · [分层报告](experiments/empty/n40/deliverables/REPORT.html) · [配对差值 CSV](analysis/feedback_style/results/empty.csv) · [逐稿数据](analysis/feedback_style/results/empty_cases.json) |
| 核查发送给修订模型的输入 | [成对请求](experiments/cross/n05/example_requests.json) · [交叉修订清单](experiments/cross/n40/plan.json) · [空反馈清单](experiments/empty/n40/plan.json) |

## 02　Style 风格改写

| 想了解什么 | 报告和原始数据 |
| --- | --- |
| 为什么调整改写规则 | [第一轮发现](analysis/pilot_05/deliverables/STYLE_ZH.md) · [两轮对照](analysis/feedback_style/deliverables/INDEX.html#style) · [用新规则检查第一轮的 240 份稿件](experiments/style_v2/deliverables/CHECKS.html) |
| 新版改动了哪些规则 | [基础提示词](skills/style/SKILL.md) · [受控改写设计](experiments/style_v2/README.md) · [新版提示词](skills/style_v2/) · [检查与纠偏](source/style_controls.py) |
| 对比三个阶段的六检测器结果 | [第一轮](experiments/style/n05/deliverables/REPORT.html) · [第二轮首次稿](experiments/style_v2/n05/first/deliverables/REPORT.html) · [第二轮最终稿](experiments/style_v2/n05/final/deliverables/REPORT.html) |
| 检查原文、改写和输入窗口 | [三阶段全文](analysis/feedback_style/results/style_cases.json) · [配对差值 CSV](analysis/feedback_style/results/style.csv) · [词数与检测统计](analysis/feedback_style/results/style.json) · [短输入结果](analysis/feedback_style/results/window.json) |
| 核查改写输入与归档 | [第一轮任务](experiments/style/n05/plan.json) · [第二轮任务](experiments/style_v2/n05/plan.json) · [首次稿与纠偏记录](experiments/style_v2/n05/results/steps.json) |

## 两项实验共用的材料

| 内容 | 入口 |
| --- | --- |
| 前 5 题小试 | [交互报告](analysis/pilot_05/deliverables/PILOT.html) · [结果](analysis/pilot_05/deliverables/PILOT_ZH.md) · [50 份核读记录](analysis/pilot_05/deliverables/CONTENT_AUDIT_ZH.md) · [统计与复算](analysis/pilot_05/README.md) |
| 空反馈与第二轮改写 | [研究结论](analysis/feedback_style/deliverables/FINDINGS_ZH.md) · [逐稿核读](analysis/feedback_style/deliverables/READING_ZH.md) · [统计与复算](analysis/feedback_style/README.md) |
| v3 基线 | [历史报告](analysis/baseline/deliverables/REPORT.html) · [复算指标](analysis/baseline/results/metrics.json) · [模型答案和审阅意见](reference/answers.jsonl) · [人类答案](reference/humans.jsonl) |
| 数据与检索 | [题序](data/design.json) · [题库](data/questions.json) · [LoTTE](data/lotte/) · [BM25 复算](source/retrieve.py) · [资产来源](reference/origins.json) · [文件摘要](reference/frozen.json) |
| 检测与统计 | [模型](models/) · [辅助资源](resources/) · [方向和阈值](reference/detectors.json) · [检测实现](source/scoring.py) · [全文检查](source/quality.py) · [配对统计](source/statistics_v32.py) |
| 程序入口 | [统一命令行](v32.py) · [Style 模块](source/style.py) · [批量检查与导出](source/style_batch.py) · [旧命令兼容入口](style_v2.py) · [写作流程](source/writing.py) · [首页图表](analysis/source/readme_figures.py) · [讲解页生成脚本](analysis/source/walkthrough.py) |

每组实验的 `plan.json` 记录任务，`results/` 保存评分和统计，`deliverables/` 保存阅读材料。生成回执在本机 `local/`。移动项目时保留目录结构。
