# 每域 5 题小试　·　数据与复算

[交互报告](deliverables/PILOT.html) · [结论与费用](deliverables/PILOT_ZH.md) · [实验协议](../../experiments/PROTOCOL_ZH.md) · [补充核查方案](SENSITIVITY_ZH.md) · [项目首页](../../README.md)

## 从哪一层开始看

| 使用场景 | 入口 |
| --- | --- |
| 看两条路线的主要结果 | [交叉修订](deliverables/CROSS_ZH.md) · [Style](deliverables/STYLE_ZH.md) · [内容核读](deliverables/CONTENT_AUDIT_ZH.md) |
| 查看每个来源、版本和检测器 | [交叉修订 HTML](../../experiments/cross/n05/deliverables/REPORT.html) · [Style HTML](../../experiments/style/n05/deliverables/REPORT.html) |
| 复算 AUROC、漏检率和有向均分 | [交叉修订指标](../../experiments/cross/n05/results/metrics.json) · [Style 指标](../../experiments/style/n05/results/metrics.json) · [六检测器阈值](../../reference/detectors.json) |
| 复核原文、生成结果与输入文本 | [冻结原文](../../reference/answers.jsonl) · [交叉修订全文与分数](../../experiments/cross/n05/results/scored.json) · [Style 全文与分数](../../experiments/style/n05/results/scored.json) |
| 导出概览数据 | [差值表 CSV](results/effects.csv) · [历史选题敏感性](results/preflight.json) · [前 64 个 token 重评](results/prefix_effects.json) |
| 核查请求、分数、配对区间和重复性 | [交叉修订审计](results/cross_audit.json) · [Style 审计](results/style_audit.json) · [审计代码](source/audit.py) |
| 看词数、编辑率与分层质量 | [交叉修订](results/cross_quality.json) · [Style](results/style_quality.json) · [复算代码](source/quality_audit.py) |

交互页是本地单文件，图表、题目、初稿、修订意见、全文和检测输入已嵌入。页面内其余报告和 CSV 使用相对链接。迁移时保留项目结构。含文本的报告和响应档案按本地研究材料保管。

### CSV 口径

9 个交叉修订对比、14 个 Style 对比 × 2 个域 × 6 个检测器 × 2 项指标，共 552 行。每一行给出一个对比在一个域、一个检测器和一项指标下的结果。带 `_pp` 的数值单位为百分点。JSON 内保留原始精度与比例。显示值按单元格分别舍入，计算使用完整精度。

- `delta_pp` 为左减右。AUROC 越大，机器文本按冻结方向排在人答之前的概率越高。同分各计一半。FNR 越大，漏检越多。
- `ci_low_pp` 和 `ci_high_pp` 是 10,000 次成组配对抽样的分位点。两个种子的结果单列。逐题删除固定人答池，输出五个估计的最小值和最大值。
- `same_sign_loo` 要求删去任意一题后与原点估计严格同号。`sign_flip_tail` 是固定人答时整题翻转符号的双侧尾部比例，依赖额外对称性假设。每域仅 32 种翻转，最小为 0.0625。
- Style 的 `gap_change` 看 D 减 M 在改写后的有向差值相对原文怎样变，`gap_vs_neutral` 把参照改为中性版。`generator_gap_change` 先求 Qwen 来源减 DeepSeek 来源，再比较改写前后。D 是直接写作，M 是同模型审阅和修订后的历史答案。差距是否缩小要比较绝对值。

## 离线复算

在 v32 根目录运行。使用项目自带的输入、模型及本次归档。无需 API 密钥。以下命令按依赖顺序执行，遇到校验错误后先核对输入。

~~~powershell
$py = 'F:/Anaconda/envs/harness/python.exe'
$src = 'analysis/pilot_05/source'
& $py -I -B -X utf8 v32.py status --route both --n 5 --protocol basic
& $py -I -B -X utf8 "$src/preflight.py"
& $py -I -B -X utf8 "$src/audit.py" cross
& $py -I -B -X utf8 "$src/audit.py" style
& $py -I -B -X utf8 "$src/quality_audit.py"
& $py -I -B -X utf8 "$src/prefix.py" summary
& $py -I -B -X utf8 "$src/build_report.py"
& $py -I -B -X utf8 "$src/verify_release.py"
~~~

- [preflight.py](source/preflight.py)核对两份清单、问题、模型、采样参数、输入正文和配对约束。另枚举历史 40 道题中每域 658,008 个五题子集，固定本域 100 份人答。
- [audit.py](source/audit.py)从每个任务的请求和响应核对到主视图六检测器缓存，独立使用有向分数秩和人答出现次数复算主报告。交叉修订核对 1,158 项，Style 核对 3,360 项，每项包含点估计和两个区间端点。这里还包括有向均分、域间差值和 Desklib 减 Fast-GPT2 的配对效应。容差 10⁻¹²。
- [prefix.py](source/prefix.py)使用同一批原文和人答，将输入改成前至多 64 个 token。使用同一批抽样直接估计两种视图的 AUROC 差值之差。阈值不用于短视图。
- [verify_release.py](source/verify_release.py)重建 520 份答案在 128、64 两个上限下的输入，检查分数、跨路线回执唯一性、页面嵌入数据、CSV 与本地链接，写入 `results/validation.json`。该文件同时列出本次复核的交付物和主要实验文件的 SHA-256。
- 复算要求两条路线的 `local/experiments/` 记录、`experiments/*/n05/results/`、短输入缓存均在本项目内。只想看报告时直接打开 HTML。

若要从现有生成记录重建主评分与短输入缓存，在上面的 preflight 和 audit 之间执行下列命令。已有缓存经校验后复用。依赖本机 CUDA 环境，评分不连接生成服务。

~~~powershell
& $py -I -B -X utf8 v32.py evaluate --route both --n 5 --protocol basic
& $py -I -B -X utf8 "$src/prefix.py" people
& $py -I -B -X utf8 "$src/prefix.py" cross
& $py -I -B -X utf8 "$src/prefix.py" style
~~~
