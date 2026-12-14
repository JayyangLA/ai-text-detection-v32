# 交叉修订扩展　·　数据与复算

[交互总览](deliverables/CROSS.html) · [主要发现](deliverables/FINDINGS_ZH.md) · [固定样本核读](deliverables/READING_ZH.md) · [分析约定](PLAN_ZH.md) · [项目首页](../../README.md)

## 三份报告的关系

| 分组 | 每域题序 | 独立题数合计 | 终稿 | 结果 |
| --- | --- | ---: | ---: | --- |
| 本次复验 | 6–40 | 70 | 560 | [后 35 题分层报告](../../experiments/cross/rest35/deliverables/REPORT.html) · [指标](../../experiments/cross/rest35/results/metrics.json) |
| 原试验 | 1–5 | 10 | 80 | [小试报告](../../experiments/cross/n05/deliverables/REPORT.html) · [指标](../../experiments/cross/n05/results/metrics.json) |
| 合并 | 1–40 | 80 | 640 | [全量分层报告](../../experiments/cross/n40/deliverables/REPORT.html) · [指标](../../experiments/cross/n40/results/metrics.json) |

每份初稿控制相同问题、初稿、意见和种子，两个修订请求只改变目标模型。每题有两个初稿来源、两个随机种子，每份初稿得到两个终稿。合并报告的 640 份包含原先 80 份，不能与另外两份报告相加。新题序来自 v3 已用过的题库。

- [冻结分组](results/cohorts.json)记录题号、建议数量、截断输入和任务摘要。[后 35 题清单](../../experiments/cross/rest35/plan.json)是全量计划的子集。命令行的 --n 35 指前 35 题，不能用来复算这个子集。
- [完整数据](results/summary.json)含逐题贡献、抽样区间、删题、种子、两批差值、短输入敏感性、分层反馈、控制分数和 API 用量。[对比表](results/contrasts.csv)含三组 × 两域 × 六检测器 × 29 项，共 1,044 行。每个检测器有 9 种对比、3 项指标，另有 64-token 视图与变化的两项 AUROC。pp 的单位是百分点，native 沿用每个检测器的有向分数单位。
- [逐份文本与分数](../../experiments/cross/rest35/results/scored.json) · [全文质量](../../experiments/cross/rest35/results/quality.json) · [相对初稿的变化](../../experiments/cross/rest35/results/paired_changes.json)。主评分由合并样本统一执行，后 35 题复用对应的本地分数，不重复请求模型。

## 如何解读

在[交互总览](deliverables/CROSS.html#effectPanel)点选某个检测器，展开“逐题查看差值”。每个格子显示这道题在所选对比中的贡献，所有格子的均值就是图中实点的值。点击格子会跳到对应的初稿、审阅意见与两份终稿。带星号的题自动选中核读过的来源与种子，也可从[逐题阅读区](deliverables/CROSS.html#examples)直接跳到任一带批注样例。单个种子的文字只展示该题的一份配对。

R 是两种初稿来源等权的修订器差，S 是两种修订器等权的来源差。来源同时包含初稿和审阅。方向都按 Qwen 减 DeepSeek。AUROC 越高表示冻结方向下机器文本更常排在人答之前。FNR 越高表示固定阈值下漏检越多。一组 R 可以为正而另一指标没有改善。不同数据集使用不同的人答阈值。

主分析的重抽样单位是题目。保留两种来源和两个种子的配对，人答中的匹配项跟随题目一同抽样。100 份人类测试答案与校准池互斥。每个检测器按本域冻结阈值和严格大于规则判定。表中用完整精度计算，显示值分别舍入。

“后 35 减前 5”单独分层抽样，两个组共用人答，比较两批差值。前 5 题的组合很少，难以精确估计批次差异。主要的 12 个修订器 AUROC 差值另报基于重抽样最大标准化偏差的同时 95% 区间。其他对比为逐项区间。使用同一批机答改成短输入时，人答也重新评分。这个检查同时改变可见内容和长度，只比较排序。

## 离线复算

以下命令在 v32 根目录执行，使用本地档案，不提交生成请求。第一个脚本冻结并复核分组。若已保留主报告和所有短视图缓存，可直接运行 compile_cross、dashboard 和 verify_release。

~~~powershell
$py = 'F:/Anaconda/envs/harness/python.exe'
$src = 'analysis/cross_40/source'
& $py -I -B -X utf8 "$src/frozen.py"
& $py -I -B -X utf8 v32.py status --route cross --n 40
& $py -I -B -X utf8 v32.py evaluate --route cross --n 40
& $py -I -B -X utf8 "$src/short.py"
& $py -I -B -X utf8 "$src/compile_cross.py"
& $py -I -B -X utf8 "$src/dashboard.py"
& $py -I -B -X utf8 "$src/verify_release.py"
& $py -I -B -X utf8 "$src/test_extension.py"
~~~

[本地评分](source/short.py)复用同项目小试的 200 份人答和 80 份机答短视图缓存，新增 560 份按清单固定分成四批，每批 140 份。每个检测器、每一批都带八个冻结控制样本。每个阶段的输入和返回均需完整。若设备、版本、文件摘要不同，应先追查差异，保留原缓存。

[独立统计](source/estimates.py)使用有向分数秩与人答出现频次计算 AUROC，并重建 FNR 和有向均分的配对抽样。三组各核对 1,158 个点估计及区间，涵盖域内条件、对比、跨域和 Desklib 减 Fast-GPT2。容差 10⁻¹²。[汇总程序](source/compile_cross.py)另核对回执、分词、检测缓存、阈值判定和小试复用。[最终验证程序](source/verify_release.py)检查旧档案、图表数据、本地链接和 CSV，写入 results/validation.json。

[核验清单](results/validation.json)记录文件摘要和检查数量。验证程序按[表格计算规则](source/finding_tables.py)重建中文结论的三张主表，逐行对照汇总数据，并从冻结文本和有向分数检查交互页中的每一份稿件。逐题页包含完整模型文本，报告和请求记录均在本机。目录随 v32 整体迁移即可。
