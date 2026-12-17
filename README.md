# AI 文本检测 v32 · 多模型协作与写作风格

**谁来修订、用什么语气写，会怎样影响 AI 文本检测？**

我们用 ASQA 和 LFRQA 两个数据集、六个检测器做了 12 组比较。**AUROC 越高，检测器越容易区分模型答案和人类答案。** 下文的差值都用百分点表示。

| 实验 | 样本 | 主要发现 |
| --- | --- | --- |
| **[多模型协作](analysis/cross_40/deliverables/CROSS.html)** | 每个数据集 40 题，先试 5 题，再用 35 题复验 | 复验中，**12 组有 11 组**在更换修订模型时，AUROC 的变化幅度大于更换初稿和审阅来源时。 |
| **[Style 风格改写](analysis/feedback_style/deliverables/INDEX.html#style)** | 每个数据集前 5 题，两轮各 240 份改写稿 | 收紧改写规则后，MAGE 在两个数据集上的结果都反转了。第一轮更容易识别通俗稿，第二轮更容易识别正式稿。 |

[浏览器阅读版](analysis/deliverables/README.html)　·　[跟着算一遍](analysis/deliverables/WALKTHROUGH.html)　·　[一页简报](analysis/deliverables/PROGRESS_ZH.md)　·　[交叉修订](analysis/cross_40/deliverables/FINDINGS_ZH.md)　·　[空反馈与风格改写](analysis/feedback_style/deliverables/FINDINGS_ZH.md)　·　[项目导航](WORKSPACE_PATHS.md)　·　[离线复算](RUNBOOK_ZH.md)

## 从 v3 到 v32，怎样分开看模型和写法的影响？

在 [v3 基线](analysis/baseline/deliverables/REPORT.html)中，从 Qwen3.6 Plus 换成 DeepSeek V4 Flash 后，48 组比较里有 47 组的 AUROC 下降。这 48 组覆盖 2 个数据集、4 种写作流程和 6 个检测器。

其中，审阅修订流程由同一个模型写初稿、提意见、改终稿。三个环节一起换，很难判断差异来自哪一步。v32 先把最后一次修订单独拿出来比较，另用 v3 原文研究写法。

![交叉修订使用 v3 初稿和审阅记录。Style 独立使用 v3 初稿 D 和历史修订稿 M。](analysis/deliverables/routes.svg)

## 01　多模型协作 · 谁写初稿，谁改终稿？

每道题由两个模型各用两个随机种子写出 4 份初稿。我们取出 v3 的 **320 份初稿**，把每份初稿连同问题、审阅意见和词数报告分别交给 Qwen 和 DeepSeek。两次请求只换模型，共得到 **640 份终稿**。

### 用一个例子读懂交叉修订

下图用 ASQA 后 35 题演示。每个百分数都是 Desklib 在这一批题上的 AUROC。

![横向固定初稿和意见，换修订模型。纵向固定修订模型，一起换初稿和审阅来源。](analysis/deliverables/cross-design.svg)

- **横着看谁改终稿。** 例如，Qwen 的初稿交给 Qwen 修订，AUROC 为 95.93%，交给 DeepSeek 则为 75.06%。两行分别相减后取平均，修订模型差为 **+22.16**。
- **竖着看谁写初稿、提意见。** 固定每列的修订模型，上下相减后取两列平均，来源差为 **+2.45**。这里初稿和意见一起换，无法单独估计审阅意见的作用。

两种差值都按 Qwen 减 DeepSeek 计算。[查看四个数的计算过程](analysis/deliverables/WALKTHROUGH.html)

### 其他检测器也有同样的结果吗？

[每个数据集前 5 题的小试](analysis/pilot_05/deliverables/CROSS_ZH.md)中，12 组的 Qwen 修订稿 AUROC 都更高。用各自剩下的 35 题复验时，可以从两个角度读图。

![每域后 35 题，换修订模型与换初稿及审阅来源的 AUROC 差值对比](analysis/deliverables/reviser.svg)

- **看幅度，比较两个点离零线的距离。** 11 组的修订模型差更大。唯一例外是 ASQA 的 RADAR（3.19 对 3.32）。
- **看方向，比较修订模型差与零的位置。** 11 组的 Qwen 修订稿 AUROC 更高，其中 8 组的同时 95% 置信区间完全高于零。唯一负值来自 ASQA 的 Fast-GPT2（−1.61），区间包含零。

<details><summary>复验数据 · 置信区间、固定阈值与实际检出数</summary>

ASQA 上，Desklib 的修订差为 +22.16 个百分点，同时 95% 区间为 [+12.94, +31.38]。LFRQA 上，修订差为 +26.57，同时 95% 区间为 [+18.33, +34.81]。

AUROC 衡量排序，实际检出数还取决于阈值。LFRQA 后 35 题中，每个模型各修订 140 份。Desklib 将分数严格高于 5.479930400848389 的答案判为机器生成，检出 DeepSeek 稿 32 份、Qwen 稿 115 份，相差 **83 份**。SuperAnnotate 在自己的固定阈值下只多检出 1 份。

[查看全部区间](analysis/cross_40/deliverables/FINDINGS_ZH.md) · [按题查看初稿和两份修订](analysis/cross_40/deliverables/CROSS.html#examples) · [合并 40 题的分层结果](experiments/cross/n40/deliverables/REPORT.html)

</details>

### 去掉审阅建议，两个修订模型还有差异吗？

**有。** 在两个数据集各 40 题的空反馈对照中，12 组的 Qwen 修订稿 AUROC 都更高，其中 8 组的同时 95% 置信区间完全高于零。这里仅清空内容建议，模型仍能看到问题、初稿、修订要求和词数报告。

![320 份初稿中，123 份删除建议后新生成 246 份终稿，197 份原本无建议，复用 394 份终稿。](analysis/deliverables/feedback-flow.svg)

**建议本身有什么影响？** 只看原本有建议的 123 份初稿，固定修订模型，用保留建议时的 AUROC 减去清空建议时的 AUROC。12 组中只有两组的同时 95% 置信区间不含零，且方向相反。两组都来自 LFRQA，Fast-GPT2 为 **+4.88**，Desklib 为 **−7.92**。

<details><summary>看一个例子 · 一条建议怎样改变两份终稿</summary>

[ASQA 第 27 题](analysis/feedback_style/deliverables/READING_ZH.md)的初稿写的是“第六集”。审阅意见建议核查是否为“第五集”，两个模型都改成了第五集。清空建议后，两者都保留了第六集。题库记录的是第三集。

[空反馈交互报告](analysis/feedback_style/deliverables/INDEX.html) · [配对结果与区间](analysis/feedback_style/deliverables/FINDINGS_ZH.md)

</details>

## 02　Style · 正式稿和通俗稿，哪种更容易被检测？

固定由 Qwen 改写，每份 v3 原文分别写成中性、正式和通俗三稿。中性稿用来观察轻微改述的影响，正式稿和通俗稿直接配对比较。**两轮都从相同的 v3 原文开始。**

![两轮各改写 80 个原文任务。第二轮保留 151 份首次稿，另外 89 份各纠偏一次，共 240 份最终稿。](analysis/deliverables/style-flow.svg)

<details><summary>实验设计 · 10 道题如何得到每轮 240 份改写稿</summary>

| 版本 | 怎么写 | 为什么保留这一版 |
| --- | --- | --- |
| 原文 Original | 沿用 v3 的 D 或 M | 给每份改写提供起点 |
| 中性 Neutral | 尽量保持原有语气，做少量改述 | 看单是再写一遍，检测结果会变多少 |
| 正式 Formal | 用更精确的词和完整分句 | 与通俗版比较同一内容的不同表达 |
| 通俗 Plain | 用常见词和直接的动词，必要时拆句 | 与正式版配对，减少原文差异的影响 |

ASQA 和 LFRQA 各 5 题，每题有 2 个来源模型、2 个种子和 D、M 两种原文，共 **80 个原文任务**。其中 4 对 D、M 正文相同，实际有 76 篇不同文本。两轮各保留 240 份改写稿，共用 **10 道独立题目**。

</details>

### 第一轮 · MAGE 更容易区分通俗稿，通俗稿也更长

通俗稿平均 106.7 词，正式稿平均 96.4 词。80 份通俗稿里有 **63 份超长**。

例如，[ASQA 第 1 题](analysis/pilot_05/deliverables/CONTENT_AUDIT_ZH.md)问谁铸造了魔戒。原文 90 词，按 ±10% 的要求最多写 99 词。通俗稿补了两句解释主题和象征意义的话，写到 **127 词**。检测器最多读前 128 个 token，扩写还可能把原有信息挤出检测范围。

### 第二轮 · 收紧规则后，MAGE 更容易区分正式稿

第二轮直接写明目标词数，要求通俗稿不补例子或总结，限制中性稿的改动幅度，并检查数字、单位和限定词。魔戒这道题的通俗稿缩到了 **92 词**。

下表把首次稿和纠偏后的最终稿分开。**AUROC 差值按正式稿减通俗稿计算**，正值表示正式稿更容易区分，负值表示通俗稿更容易区分。

| 同一批原文上的比较 | 第一轮 | 第二轮首次稿 | 第二轮最终稿 |
| --- | ---: | ---: | ---: |
| 单稿词数合规 | 133/240（55.42%） | 195/240（81.25%） | **220/240（91.67%）** |
| 同一原文的三稿词数均合规 | 10/80（12.5%） | 45/80（56.25%） | **62/80（77.5%）** |
| MAGE · ASQA（百分点） | −14.35 | **+16.25** | +14.14 |
| MAGE · LFRQA（百分点） | −16.06 | **+14.34** | +15.28 |

**两个数据集上的排序都在纠偏前反转了。** 第二轮首次改写时，三稿同时合规的组数从 10 增至 45，MAGE 已经对正式稿给出更高的 AUROC。纠偏又增加了 17 组合规稿，两个数据集的排序都没变。

![MAGE 正式减通俗的 AUROC 差值。ASQA 从负 14.35 变为正 14.14，LFRQA 从负 16.06 变为正 15.28](analysis/deliverables/style.svg)

<details><summary>改写检查 · 哪些稿件需要纠偏，哪些变化仍会漏掉？</summary>

用第二轮规则[回查第一轮的 240 份稿件](experiments/style_v2/deliverables/CHECKS.html)，107 份超长，另有 99 份词数合规却触发其他检查。第二轮给中性稿设定 20% 的词级编辑上限，对数字、单位、否定、条件和语气限定词进行检查，疑似专名变化单独标记。

纠偏后仍有 44 份触发至少一项检查，全部保留。检测分数不参与选稿。

| 检查项 | 第一轮 | 第二轮首次稿 | 第二轮最终稿 |
| --- | ---: | ---: | ---: |
| 通俗版过长稿件 | 63 份 | 15 份 | **6 份** |
| 中性版平均词编辑率 | 37.1% | 3.0% | **3.4%** |
| 正式版与通俗版的平均句长差（词） | 7.18 | 3.57 | 3.22 |
| 正式版与通俗版的平均词长差（字符） | 0.62 | 0.60 | 0.50 |

正式稿和通俗稿的平均句长差也从 7.18 词缩小到 3.22 词。个别改写还会改变原意。比如 [ASQA 第 4 题](analysis/feedback_style/deliverables/READING_ZH.md)把 *curb inflation*（抑制通胀）改成 *stop inflation*（阻止通胀），语气更强，规则却没有标出来。

</details>

### 如果检测器只读前 64 个 token 呢？

把人类答案和模型答案的输入上限一起从 128 缩到 64 个 token 后，MAGE 两轮之间的变化幅度明显缩小。ASQA 从 **28.49** 降到 **3.03** 个百分点，95% 置信区间跨零。LFRQA 从 **31.34** 降到 **14.85** 个百分点，区间仍高于零。

<details><summary>检测结果 · MAGE 在两个窗口下的差值与 95% 置信区间</summary>

每一列的风格差均按正式稿减通俗稿计算，单位为 AUROC 百分点。最后一列用第二轮最终稿的风格差减去第一轮的风格差，方括号内为配对变化的逐项 95% 区间。

| 数据集 | 窗口上限 | 第一轮 | 第二轮最终稿 | 两轮变化 [95% 区间] |
| --- | ---: | ---: | ---: | ---: |
| ASQA | 128 | −14.35 | +14.14 | +28.49 [+16.29, +41.48] |
| ASQA | 64 | −1.69 | +1.34 | +3.03 [−9.35, +16.93] |
| LFRQA | 128 | −16.06 | +15.28 | +31.34 [+23.21, +40.39] |
| LFRQA | 64 | −7.24 | +7.61 | +14.85 [+5.70, +23.09] |

在 128 token 窗口下，从第二轮首次稿到最终稿，ASQA 的差值变化为 −2.11 个百分点，LFRQA 为 +0.94，两项变化的逐项 95% 区间都包含零。

</details>

**六个检测器的结果有多一致？** 在默认的 128 token 窗口下，正式稿 AUROC 更高的组合从第一轮的 9/12 增至第二轮最终稿的 10/12。最终稿中有 5 组的同时 95% 置信区间完全高于零。MAGE 的变化最大，也对输入长度敏感。两轮共用 10 道题，篇幅、措辞和句长差一起变化，这次小试还无法分清它们各自对检测结果的影响。

[两轮逐稿对照](analysis/feedback_style/deliverables/INDEX.html#style) · [第一轮结果](analysis/pilot_05/deliverables/STYLE_ZH.md) · [第二轮规则](experiments/style_v2/README.md) · [短输入复查与完整区间](analysis/feedback_style/deliverables/FINDINGS_ZH.md)

## 数据与复现

**两轮改写共用一个 [Style 模块](source/style.py)。** 批量实验和多模型写作链默认使用 `controlled`，先检查首次稿，触发规则时由同一个模型纠偏一次。要复现第一轮，指定 `--protocol basic`。两种配置都从原文独立改写。

~~~powershell
# 公开仓库可直接运行的离线测试（安装依赖后）
python -I -B -X utf8 verification/test_style_unified.py

# 以下命令读取本地实验档案，只检查已有回执
python -I -B -X utf8 v32.py status --route style
python -I -B -X utf8 v32.py status --route style --protocol basic
~~~

[运行指南](RUNBOOK_ZH.md)列出了两种配置的结果目录、请求预算和断点恢复方法。

权重、原始数据和逐稿报告保存在本机。请在完整项目目录中打开这些链接，HTML 报告支持离线阅读。

- **基线**　1,280 份模型答案和 400 份人类答案。复算的 96 组指标与 144 个配对区间均与历史值吻合。[基线结果](analysis/baseline/results/metrics.json) · [验证记录](verification/REPORT_ZH.md)
- **统计**　每个数据集使用 100 份人类测试答案，另有 100 份用于校准。按题配对重抽 10,000 次，同一题的各版本一起抽取。同时区间把一组实验中的 12 项比较一起考虑。[实验协议](experiments/PROTOCOL_ZH.md)
- **复算**　[前 5 题](analysis/pilot_05/README.md) · [后 35 题与合并结果](analysis/cross_40/README.md) · [空反馈与风格改写](analysis/feedback_style/README.md) · [图表代码](analysis/source/readme_figures.py)

在项目根目录使用已安装依赖的 Python 3.11 环境执行以下命令，均为离线检查。

~~~powershell
python -I -B -X utf8 v32.py verify --assets
python -I -B -X utf8 analysis/source/readme_figures.py --check
~~~

[环境与完整验证步骤](RUNBOOK_ZH.md)　·　[数据、源码和报告位置](WORKSPACE_PATHS.md)
