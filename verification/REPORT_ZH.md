# v32 验证记录

2026-12-13 · Windows · Python 3.11.17 · NVIDIA GeForce RTX 3050 Laptop GPU

## 文件与历史输入

- [文件及计划核验](results/checks.json)覆盖 43 个检测器资产、879 个冻结输入和辅助文件。核对了哈希和硬链接，项目内资源路径按项目根目录解析。
- [请求回放](tests.py)用[历史中间文本与摘要](fixtures/historical.json)逐项验证 320 份 D 写作、320 份 R 写作、320 份 S 规划、320 份 S 写作、320 份 M 审阅及 320 份 M 修订，共 1,920 个请求。320 份校验后的审阅记录也逐一匹配。
- 两个 LoTTE 分片合计 638,509 篇文档，分成 1,252,186 个有效片段。使用 PyArrow 23.0.1 对前后各 20 道 LFRQA 题重新计算 BM25，两个结果文件均与冻结内容相等。ASQA 使用随项目保存的证据快照。
- [基线复算](../analysis/baseline/results/metrics.json)覆盖 2 个域 × 2 个生成器 × 4 个工作流 × 6 个检测器，共 96 组 AUROC 和 FNR。核对了 12 个阈值、误报数和 144 个单组件效应的点估计及区间，误差容限 10⁻¹²。

## 检测器验证

[控制样本记录](results/detectors.json)包含 8 份机器答案，覆盖两个域、两种生成器、D 与 M，48 个原始分数逐值一致。另对 1,680 份文本重建全部检测视图，并对 1,666 段不同的输入实际推理，按原始记录逐条比较。

| 检测器 | 逐值相同 | 最大绝对误差 | 阈值判定改变 |
| --- | ---: | ---: | ---: |
| Fast-GPT2 | 1,680 / 1,680 | 0 | 0 |
| Desklib | 1,680 / 1,680 | 0 | 0 |
| RoBERTa | 1,680 / 1,680 | 0 | 0 |
| SuperAnnotate | 1,680 / 1,680 | 0 | 0 |
| RADAR | 1,680 / 1,680 | 0 | 0 |
| MAGE | 1,677 / 1,680 | 0.0000032783 | 0 |

[全量重评分记录](results/full_scores.json)保留设备、依赖、每个模型的差异与有序分数摘要。MAGE 三处差异均小于原实验的 10⁻⁵ 复核容限。统计分析继续读取冻结值。

## 新模块验证

14 项自动化测试覆盖角色路由、提示词隔离、空反馈复用、配对输入、长度边界、内容变化、AUROC 同分、阈值相等、交互符号、预算上限、断点、失败恢复、损坏记录与不完整配对等情形。

[端到端离线小试](results/smoke.json)阻断网络和项目之外的工作区文件访问，用未改写原文模拟响应。测试 80 份交叉修订、240 份 Style 和 80 份空反馈。342 个模拟请求、58 次复用，共 2,400 个分数检查，最大误差为 0。重复评分也命中缓存。交互效应与正式减通俗的对照均为 0。

## 真实生成与统计复核

2026-12-13，ASQA 与 LFRQA 各 5 题。320 次请求均一次完成，六个本地检测器共提供 1,920 个主视图任务分数。每个批次另含 8 份控制输入，主视图控制分数最大绝对误差为 0。按有向分数排序和重抽样人答频数独立复核 [cross](../analysis/pilot_05/results/cross_audit.json) 的 1,158 个和 [Style](../analysis/pilot_05/results/style_audit.json) 的 3,360 个点估计及区间，含有向均分、跨域和跨检测器比较，误差均在 10⁻¹² 内。

[小试复算说明](../analysis/pilot_05/README.md)列出主报告、固定样本核读、64-token 对照及复核程序。已根据返回用量估算公开价格，未核对实际账单。

在断开网页外部请求的 Chrome 中检查[交互总览](../analysis/pilot_05/deliverables/PILOT.html)。23 个对比的 AUROC 和 FNR 视图均能切换。逐题区检查了 10 题 × 2 种来源 × 2 个种子 × 3 组版本 × 6 个检测器的 720 种组合，核对了每组文本数和批注的显示范围。页面在 320、375、390、620、640、1061、1200、1536 像素宽度下均没有页面级横向溢出。宽表可单独横向滚动。

Windows 沙箱临时盘的原子替换曾使三项回归测试报 WinError 650。正常临时目录复测通过后，测试和模拟检查改用本项目 verification 目录下的独立临时文件夹，沙箱中重新运行 14 项测试和 2,400 个模拟分数检查均通过。

## 每域 40 题交叉修订复验

- 复用小试的 80 份终稿，新增的 560 份各有一条独立成功回执，无重试。合并后的 320 对请求逐对核查，除目标模型外输入完全一致。ASQA 第 35 题保留一份触及输出上限的历史初稿及其两份修订。后 35 题、前 5 题及合并 40 题分别计算。
- 主视图的 640 份终稿共 3,840 个机答分数。前 5 题的 480 个分数与原记录逐值一致。短输入共 5,040 个分数，包含两域共 200 份人答、640 份机答。复用 280 份小试文本的短输入分数，新增 560 份分四批重评。两种输入上限均核对了分词、样本和控制分数。
- [独立复算](../analysis/cross_40/source/estimates.py)通过三组各 1,158 项点估计及区间，误差不超过 10⁻¹²。另按[预先写定的方案](../analysis/cross_40/PLAN_ZH.md)计算 12 个主要对比的同时区间、两批结果差值及 64 与 128 个 token 的配对变化。
- [交互报告](../analysis/cross_40/deliverables/CROSS.html)在阻断外部请求的 Chrome 中测试 54 种筛选组合、648 次检测器明细选择。1,920 种逐题组合均核对页面显示的初稿和终稿，交替测试主视图与全文。另查 160 个分组内题号跳转和 13 个批注入口。320 至 1,536 像素共 9 种宽度均无页面横向溢出。

## Style 2 离线开发阶段

[新版写作流程](../experiments/style_v2/README.md)独立保存首次稿、纠偏稿和各阶段检查。旧版 240 份改写中 206 份触发新版规则。核对了[逐稿对照](../experiments/style_v2/deliverables/CHECKS.html)中 240 份原文和改写的词序、筛选及页面显示。回放只衡量旧稿触发规则的频次。

14 项原有回归测试、[10 项 Style 2 测试](test_style_v2.py)和[5 项交叉修订复验测试](../analysis/cross_40/source/test_extension.py)均通过。另用[最终验证程序](../analysis/cross_40/source/verify_release.py)核对原小试文件的哈希、1,044 行 CSV、中文结论的 36 行数据、两份交互页中的稿件及本地链接。具体文件摘要见[验证清单](../analysis/cross_40/results/validation.json)。

## 空反馈与 Style 2 真实复验

- [已完成两组实验](../analysis/feedback_style/deliverables/FINDINGS_ZH.md)。空反馈 247 次尝试中有 1 次网络故障未返回，获准恢复后共取得 246 份独立有效回执，另复用 394 份原交叉修订。Style 2 共有 240 份首次稿、89 次纠偏，未触发纠偏的 151 份直接进入最终版本。成功回执合计 575 个，均正常结束。没有账单权限确认故障请求是否扣费。
- 核对空反馈 640 份、Style 新版两阶段各 240 份的主视图，共 6,720 个分数位置，含跨条件和跨阶段复用。独立复核原报告 1,158 + 3 × 3,360 = 11,238 个点估计与区间，其中 3,360 项属于旧版 Style。额外用累计秩计算检查条件子集、修订差与跨版变化。
- [短输入检查](../analysis/feedback_style/source/window.py)复用旧版与测试人答的本地评分。新版首次与最终两种语体共 320 份，前 64 个 token 有 192 个不同输入，六个检测器分别推理并核对 8 个控制样本。逐项还原三个阶段的主视图正式减通俗 AUROC 及区间。
- [6 项统计测试](../analysis/feedback_style/source/test_paired.py)覆盖分母变化、同分、阈值、完全复用、错误复用和方向计数。[网页测试](../analysis/feedback_style/source/test_ui.cjs)覆盖 816 次检测器明细切换和 1,760 个配对显示，检查全文与输入截取的逐字一致、判定和批注。检查了 320 至 1,536 像素共 9 种页面宽度。

## 2026-12-15 交付复核

本次核对了项目内 879 个冻结文件与 43 个模型文件，复算 96 组基线指标和 144 个区间。四组测试共 35 项通过。三份交付校验覆盖 552、1,044 和 1,440 行 CSV。浏览器阅读版已检查 320 至 1,536 像素的 9 种宽度，两个实验入口分别打开对应页面。

整理前后，3,081 份实验清单、归档、回执和统计文件的合并 SHA-256 一致。范围为 experiments、analysis、reference、local/experiments、local/style_v2 中的 JSON、JSONL 和 CSV，排除表单目录、未运行的清单目录和 validation.json。按 Windows 路径排序，依次拼入每个文件的 UTF-8 相对路径（正斜线）及 SHA-256 二进制摘要，所得摘要为 5ac4e5ea36e7b3a844720cb79f107a73d4cb7590e4f684189ffe05df353a0cdc。

[交叉修订图](../analysis/deliverables/reviser.svg)和 [Style 图](../analysis/deliverables/style.svg)分别由[配对差值表](../analysis/cross_40/results/contrasts.csv)和[三阶段结果](../analysis/feedback_style/results/style.csv)生成。可用[图表脚本](../analysis/source/readme_figures.py)的 `--check` 参数逐字核查。

[空反馈与 Style 2 分析约定](../analysis/feedback_style/PLAN_ZH.md)的交付文本删去一行未执行事项。原文 SHA-256 为 `eeb630f170771a55d57ccb7961baf9278c2447e3f483042cb7b3e1294c88db4b`，删节版为 `63c6378ba6096b28315f00af9110feffaba7063cacaa1c1285b815d6ea370623`。样本、任务清单、比较方向和区间算法沿用原约定。

[小试校验](../analysis/pilot_05/results/validation.json) · [交叉修订校验](../analysis/cross_40/results/validation.json) · [空反馈和 Style 校验](../analysis/feedback_style/results/validation.json)

[运行命令](../RUNBOOK_ZH.md) · [项目首页](../README.md)
