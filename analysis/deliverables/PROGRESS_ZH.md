# v32 两项实验简报

[项目首页](../../README.md) · [交叉修订交互报告](../cross_40/deliverables/CROSS.html) · [空反馈对照](../feedback_style/deliverables/INDEX.html) · [Style 两轮对照](../feedback_style/deliverables/INDEX.html#style)

在 v3 中，从 Qwen 换到 DeepSeek 后，48 组比较中有 47 组的 AUROC 下降。v32 沿用同一套题目、人类答案和六个检测器，分别看**谁写终稿**和**终稿怎么写**。AUROC 越高，检测器越容易区分模型答案和人类答案。

## 1　多模型协作

v3 让同一模型起草、审阅和修订。v32 固定初稿和意见，分别让 Qwen 与 DeepSeek 修订。ASQA、LFRQA 各 40 题，320 份初稿得到 640 份终稿。每个数据集先看前 5 题，再单独分析后 35 题。

**后 35 题的复验中，12 组有 11 组对修订模型更敏感。** 例如 ASQA 上的 Desklib，换初稿和审阅来源时 AUROC 相差 2.45 个百分点，换修订模型时相差 22.16 个百分点。

按 Qwen 减 DeepSeek 比较修订稿，11 组为正，其中 8 组的同时 95% 置信区间完全高于零。清空审阅建议后，用每域全部 40 题比较，12 组都为正，8 组的同时区间高于零。

[后 35 题的完整结果](../cross_40/deliverables/FINDINGS_ZH.md) · [空反馈的 123 份有建议初稿](../feedback_style/deliverables/FINDINGS_ZH.md)

## 2　Style 风格改写

每个数据集各用 5 道题，取 v3 的直接初稿和历史修订稿，统一让 Qwen 改成中性、正式和通俗三版。两轮各 240 份改写稿，来自同一批 80 个原文任务。

Style 1 已要求词数控制在原文 ±10% 以内，但通俗版常在拆短句的同时补写解释。Style 2 明确每篇的目标词数，限制中性改写幅度，检查数字、单位、条件与语气，最多纠偏一次。

| 同一批原文 | Style 1 | Style 2 首次 | Style 2 最终 |
| --- | ---: | ---: | ---: |
| 三版都符合词数要求 | 10 / 80 | 45 / 80 | **62 / 80** |
| 通俗版过长 | 63 份 | 15 份 | **6 份** |
| 正式版与通俗版平均句长差 | 7.18 词 | 3.57 词 | 3.22 词 |

**篇幅控制改善的同时，两种写法的句长差也缩小了。** MAGE 在两域均从通俗稿 AUROC 更高变为正式稿更高。反转发生在首次改写时。缩短检测输入后，变化幅度减小。两轮共用 10 道题，适合说明改写规则怎样影响检测结果，难以单独估计语体的作用。

[Style 1 的原文样例](../pilot_05/deliverables/CONTENT_AUDIT_ZH.md) · [Style 2 的纠偏规则](../../experiments/style_v2/README.md) · [两轮检测与短输入对照](../feedback_style/deliverables/FINDINGS_ZH.md)
