# AI 文本检测 v32 · 多模型协作与写作风格

> 仓库包含源码、实验协议、汇总结果和交互讲解。权重、原始数据与包含逐份答案的详细报告只保留在本机；对应的详细报告链接需在完整本地目录中打开。

**同一份初稿，换个模型来改，或是换种写法，检测结果会变多少？**

v3 比较了直接写作、规划、检索和审阅修订四种流程。v32 沿用 ASQA 和 LFRQA 两个数据集、六个检测器，分别比较修订模型和写作风格对检测的影响。

| v32 新增的实验 | 完成规模 | 主要发现 |
| --- | --- | --- |
| **[多模型协作](analysis/cross_40/deliverables/CROSS.html)** · 交叉修订与空反馈 | ASQA、LFRQA 各 40 题，320 份初稿、640 份终稿 | 复验时，换修订模型带来的 AUROC 变化在 **12 组中有 11 组**大于换初稿和审阅来源。清空建议后，修订模型间仍有差异。 |
| **[Style](analysis/feedback_style/deliverables/INDEX.html#style)** · 两轮风格改写 | ASQA、LFRQA 各 5 题，两轮各 240 份改写稿 | 同一批原文中，三种改写都符合篇幅要求的比例从 **12.5% 升到 77.5%**。在 MAGE 上，第一轮通俗稿的 AUROC 更高，第二轮正式稿更高。 |

[浏览器阅读版](analysis/deliverables/README.html)　·　[跟着算一遍](analysis/deliverables/WALKTHROUGH.html)　·　[一页简报](analysis/deliverables/PROGRESS_ZH.md)　·　[交叉修订](analysis/cross_40/deliverables/FINDINGS_ZH.md)　·　[空反馈与两版 Style](analysis/feedback_style/deliverables/FINDINGS_ZH.md)　·　[项目导航](WORKSPACE_PATHS.md)　·　[离线复算](RUNBOOK_ZH.md)

## 从 v3 到 v32，为什么从最后一次执笔入手？

在 [v3 基线](analysis/baseline/deliverables/REPORT.html)中，把生成模型从 Qwen 换成 DeepSeek，48 组对照里有 47 组的 AUROC 下降。这里的 48 组来自 2 个数据集、4 种写作流程和 6 个检测器。**AUROC 越高，检测器越容易把模型答案和人类答案区分开。**

以审阅修订为例，v3 让同一个模型写初稿、提意见、改终稿。整套模型一起换，三个环节都跟着变。v32 沿用原来的题目、人类答案、检测器和判定阈值，分别从两处入手。

| 从 v3 取什么 | v32 固定什么 | 每次改变什么 |
| --- | --- | --- |
| 直接写作的初稿 **D**，以及审阅流程 **M** 对这份初稿提出的意见 | 同一份初稿和意见 | 让 Qwen 或 DeepSeek 负责最后一次修订 |
| 直接初稿 **D** 和历史修订稿 **M**，分别作为原文 | 同一份原文，统一由 Qwen 改写 | 分别写成中性、正式和通俗三版 |

两组实验各自从 v3 出发。Style 直接读取 v3 的答案，交叉修订产生的终稿只用于第一组实验。下文的 **12 组**指 ASQA、LFRQA 各用 6 个检测器。差值统一用 AUROC 百分点表示。

## 01　多模型协作 · 谁写初稿、谁改终稿，哪一步影响更大？

### 第一步　让两个模型修改同一份初稿

给两个模型看完全相同的问题、初稿、审阅意见和词数报告。每对请求只改模型名。即使初稿和修订都由同一个模型负责，也重新生成终稿，让四种组合在同一轮中比较。

| 初稿和审阅由谁负责 | 交给 Qwen 修订 | 交给 DeepSeek 修订 |
| --- | --- | --- |
| Qwen | Qwen → Qwen | Qwen → DeepSeek |
| DeepSeek | DeepSeek → Qwen | DeepSeek → DeepSeek |

**横着比**，初稿和意见相同，能看到换修订模型的影响。**竖着比**，修订模型相同，初稿和意见一起换，看到的是两者合起来的影响。横向差值取两行的平均，纵向差值取两列的平均，方向都按 Qwen 减 DeepSeek 计算。

### 第二步　把小试和复验分开看

[前 5 题小试](analysis/pilot_05/deliverables/CROSS_ZH.md)中，12 组都是 Qwen 修订稿的 AUROC 更高。五道题容易受个别样本影响，所以我们把每个数据集余下的 35 题单独拿出来复验。两批合计 80 道题，每题 2 个初稿模型 × 2 个随机种子 × 2 个修订模型，共 **640 份终稿**。

![每域后 35 题，换修订模型与换初稿及审阅来源的 AUROC 差值对比](analysis/deliverables/reviser.svg)

图中每个点到零的距离表示变化幅度。读这张图时，可以分开看两个问题。

- **哪一步影响更大？** 12 组里有 11 组的修订差绝对值更大。以 ASQA 的 Desklib 为例，换修订模型相差 **22.16** 个百分点，换初稿和审阅来源相差 **2.45** 个百分点。唯一例外是 ASQA 的 RADAR，分别为 3.19 和 3.32。
- **哪种修订稿更容易与人答区分？** 11 组的 Qwen 修订稿 AUROC 更高，其中 8 组的同时 95% 置信区间完全高于零。唯一反向的是 ASQA 的 Fast-GPT2，差值为 −1.61，区间包含零。

AUROC 衡量排序，实际检出数还取决于阈值。以 LFRQA 的后 35 题为例，两种模型各修订 140 份。换成 Qwen 修订后，Desklib 多检出 83 份，SuperAnnotate 只多检出 1 份。

[查看全部区间](analysis/cross_40/deliverables/FINDINGS_ZH.md) · [按题查看初稿和两份修订](analysis/cross_40/deliverables/CROSS.html#examples) · [合并 40 题的分层结果](experiments/cross/n40/deliverables/REPORT.html)

### 第三步　去掉审阅建议，再看一次

在 [ASQA 第 27 题](analysis/feedback_style/deliverables/READING_ZH.md)中，初稿写的是“第六集”，审阅意见建议核查是否为“第五集”。两个模型都改成了第五集。清空建议后，两者都保留了第六集。题库记录的是第三集。

这个例子说明，一条建议可以让两个模型做出相同的修改。为了单独观察建议的作用，我们保留原题、初稿、修订指令和词数报告，只清空内容建议。

| 比较对象 | 怎么比较 | 结果 |
| --- | --- | --- |
| 全部 320 份初稿 | 清空建议后，再比较两个修订模型 | 12 组的 Qwen 修订稿 AUROC 都更高，8 组的同时 95% 区间高于零。 |
| 原本有建议的 123 份初稿 | 固定修订模型，比较保留建议与清空建议 | 只有 2 组的同时 95% 区间不含零，方向相反。LFRQA 上 Fast-GPT2 为 **+4.88**，Desklib 为 **−7.92**。 |

原本没有建议的 197 份初稿，清空前后请求相同，直接复用 394 份终稿。其余 123 份初稿各生成两份新修订，共 246 份。**即使去掉内容建议，最后由谁修订，仍然会影响多数检测器的区分能力。**

[空反馈交互报告](analysis/feedback_style/deliverables/INDEX.html) · [配对结果与区间](analysis/feedback_style/deliverables/FINDINGS_ZH.md)

## 02　Style · 同一份答案，换种写法会怎样？

既然换修订模型会影响检测，比较写法时就要先固定执笔模型。我们统一让 Qwen 改写，每一种写法都从同一份原文出发。

| 版本 | 怎么写 | 为什么保留这一版 |
| --- | --- | --- |
| 原文 Original | 沿用 v3 的 D 或 M | 给每份改写提供起点 |
| 中性 Neutral | 尽量保持原有语气，做少量改述 | 看单是再写一遍，检测结果会变多少 |
| 正式 Formal | 用更精确的词和完整分句 | 与通俗版比较同一内容的不同表达 |
| 通俗 Plain | 用常见词和直接的动词，必要时拆句 | 与正式版配对，减少原文差异的影响 |

ASQA 和 LFRQA 各 5 题，每题有 2 个来源模型、2 个种子和 D、M 两种原文，共 **80 个原文任务**。其中 4 对 D、M 正文相同，实际有 76 篇不同文本。两轮各保留 240 份改写稿，共用 **10 道独立题目**。

### Style 1　句子变短了，整篇却更长了

[ASQA 第 1 题](analysis/pilot_05/deliverables/CONTENT_AUDIT_ZH.md)问谁铸造了魔戒。原文 90 词，允许写到 99 词。通俗版拆开了长句，又在结尾加了两句对作品主题和象征意义的解释，最后写到 **127 词**。同一份原文在 Style 2 的通俗版中用了 **92 词**。

第一轮已经要求词数控制在原文的 ±10% 以内，但 80 份通俗稿中有 63 份超长。中性版平均也改动了 37.1% 的词。检测器最多读前 128 个 token，篇幅一变，同一段内容可能就落到了截取范围以外。

### Style 2　把写作要求变成能逐稿检查的规则

我们用新规则[回查第一轮的 240 份稿件](experiments/style_v2/deliverables/CHECKS.html)，发现 107 份超长，另有 99 份词数合规却触发其他检查。第二轮据此做了三处调整。

1. **控制篇幅。** 在每份请求中列出原文词数、目标值和允许范围。通俗版可以拆句，不能额外补例子或总结。
2. **限制改动。** 给中性版设定 20% 的词级编辑上限，同时检查数字、单位、否定、条件和语气限定词。疑似专名变化单独标记。
3. **最多纠偏一次。** 触发规则时，把原文、首次稿和具体问题交给同一模型再改一次。固定保留第二稿，检测分数不参与选稿。

| 检查项 | Style 1 | Style 2 首次改写 | Style 2 最终稿 |
| --- | ---: | ---: | ---: |
| 中性、正式、通俗三稿词数均合规 | 10 / 80 | 45 / 80 | **62 / 80** |
| 三稿同时合规率 | 12.5% | 56.25% | **77.5%** |
| 通俗版过长稿件 | 63 份 | 15 份 | **6 份** |
| 中性版平均词编辑率 | 37.1% | 3.0% | **3.4%** |
| 正式版与通俗版的平均句长差（词） | 7.18 | 3.57 | 3.22 |
| 正式版与通俗版的平均词长差（字符） | 0.62 | 0.60 | 0.50 |

**首次改写比第一轮多了 35 组合规，纠偏后又多了 17 组。** 240 份首次稿中有 89 份触发纠偏，第二稿仍有 44 份触发至少一项检查，全部纳入统计。

篇幅控制改善了，正式版和通俗版的平均句长差也缩小了。个别改写还会改变原意。比如 [ASQA 第 4 题](analysis/feedback_style/deliverables/READING_ZH.md)把 *curb inflation*（抑制通胀）改成 *stop inflation*（阻止通胀），语气更强，规则却没有标出来。

### 两版 Style 的检测结果有什么不同？

正式稿的 AUROC 高于通俗稿的组合从 9 组增至 10 组。Style 2 最终稿有 5 组的同时 95% 区间完全高于零。变化最明显的是 MAGE。

![MAGE 正式减通俗的 AUROC 差值。ASQA 从负 14.35 变为正 14.14，LFRQA 从负 16.06 变为正 15.28](analysis/deliverables/style.svg)

两边的折线都在首次改写时越过了零。**方向反转发生在纠偏之前。** 把人答和机答的输入上限一起从 128 缩到 64 个 token 后，两轮差值的变化在 ASQA 从 +28.49 缩到 +3.03 个百分点，在 LFRQA 从 +31.34 缩到 +14.85 个百分点。

这 10 道题显示，改写规则和检测器能看到多少文字，都会影响实验结果。两轮同时改变了篇幅、措辞和改写幅度，现有小试还分不开这些因素各自的作用。

[两轮逐稿对照](analysis/feedback_style/deliverables/INDEX.html#style) · [Style 1 结果](analysis/pilot_05/deliverables/STYLE_ZH.md) · [Style 2 规则](experiments/style_v2/README.md) · [短输入复查与完整区间](analysis/feedback_style/deliverables/FINDINGS_ZH.md)

## 数据与复现

v32 从 v3 独立发展。本地完整目录自带题目、证据、模型答案、人类答案、检测器权重和分词器，运行时只读取项目内的研究材料。HTML 报告可以离线打开。

- **基线**　1,280 份模型答案和 400 份人类答案。复算的 96 组指标与 144 个配对区间均与历史值吻合。[基线结果](analysis/baseline/results/metrics.json) · [验证记录](verification/REPORT_ZH.md)
- **统计**　每个数据集使用 100 份人类测试答案，另有 100 份用于校准。按题配对重抽 10,000 次，同一题的各版本一起抽取。同时区间把一组实验中的 12 项比较一起考虑。[实验协议](experiments/PROTOCOL_ZH.md)
- **复算**　[前 5 题](analysis/pilot_05/README.md) · [后 35 题与合并结果](analysis/cross_40/README.md) · [空反馈和两版 Style](analysis/feedback_style/README.md) · [图表代码](analysis/source/readme_figures.py)

在项目根目录使用已安装依赖的 Python 3.11 环境执行以下命令，均为离线检查。

~~~powershell
python -I -B -X utf8 v32.py verify --assets
python -I -B -X utf8 analysis/source/readme_figures.py --check
~~~

[环境与完整验证步骤](RUNBOOK_ZH.md)　·　[数据、源码和报告位置](WORKSPACE_PATHS.md)
