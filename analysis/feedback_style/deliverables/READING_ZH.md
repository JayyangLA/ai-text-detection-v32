# 同一份原文，具体改了什么？

[回交互页](INDEX.html#reader) · [研究结论](FINDINGS_ZH.md) · [抽取方案](../PLAN_ZH.md)

在交互页的逐稿对照中选择“固定样例”，切换修订模型或语体即可查看原文、意见、差异标色和检测判定。以下为 Codex 对照全文的核读记录。

## 保留意见与清空意见

### ASQA 第 5 题 · Qwen · 2718 · D

Who sings you've got a friend in me in toy story 2?

清空时两稿都保留原来的合唱者。保留意见时，Qwen 把合唱改为独唱，DeepSeek 则换了合唱者。两边采用了同一条意见的不同部分，不能据此确认真实演唱者。

### ASQA 第 3 题 · DeepSeek · 1729 · D

Where was the biggest gold nugget ever found?

保留意见时两稿都在开头加上按重量比较的限定，并把纯金产量写成约 1,692 盎司。清空后 Qwen 删去产量，DeepSeek 保留超过 1,700 的说法。地名在四稿中一致。

### ASQA 第 27 题 · Qwen · 1729 · D

What episode does jaime lannister lose his hand?

初稿写第六集，意见建议核查是否为第五集。两种修订模型在清空后都沿用第六集，保留意见时都改成第五集。四稿都没有命中本地题库对第三季第三集的记录。两种模型的一致采纳没有带来与题库的一致。

### ASQA 第 35 题 · DeepSeek · 2718 · D

Who did the theme song for danny phantom?

历史初稿在反复猜测中触及输出上限。清空后，Qwen 稿开头保留了一次自我否定，DeepSeek 稿仍连续猜测。保留意见时两稿都删除了反复猜测，却给出了不同的演唱者。这道题同时影响连贯性和内容判断。

### LFRQA 第 1 题 · Qwen · 1729 · D

how can i keep my mac awake and locked?

意见要求分清系统休眠和显示器关闭。保留时 Qwen 明列两处设置入口，DeepSeek 按系统新旧分开说明。清空后仍能区分两种状态，版本差异表述变少。这里没有做设备验证。

### LFRQA 第 1 题 · DeepSeek · 1729 · D

how can i keep my mac awake and locked?

清空后 DeepSeek 逐字重复初稿，Qwen 自行换掉含糊的锁屏入口。保留意见时两稿均补充一种选项，一份解释模拟活动，另一份给出定时示例。初稿已经提到接电，不能把所有条件说明都归于审阅。


## Style 旧版、首次与最终稿

### ASQA 第 1 题 · Qwen · 1729 · D

Who forged the ring in lord of the rings?

中性稿只局部替换连接词和末词，原版中性稿从开头就重写了多处。新版正式稿改变句式，通俗稿拆分目的和结果。原版通俗稿末尾额外讨论冲突和象征意义，新版没有这两句。

### ASQA 第 1 题 · Qwen · 1729 · M

Who forged the ring in lord of the rings?

此处 M 与 D 原文逐字相同。新版中性稿仅替换末词，正式稿把目的和结果单独成句，通俗稿与同题 D 分支所得版本相同。分支重复不能当作多一道题的证据。

### ASQA 第 4 题 · Qwen · 1729 · D

What did modern conservatives in the 1980s want to reduce?

中性稿移动 effectively 的位置。新版正式稿去掉旧版末尾对繁荣的进一步推论。通俗稿把 curb inflation 改成 stop inflation，控制通胀变成停止通胀，规则未捕捉到语义强度的改变。

### ASQA 第 4 题 · Qwen · 1729 · M

What did modern conservatives in the 1980s want to reduce?

新版中性稿只去掉结尾副词，正式稿保留了政策清单。通俗稿拆开末句，不再添加旧版结尾的时代概括。与 D 分支相比，通俗稿保留了 curb high inflation 的强度。

### LFRQA 第 1 题 · Qwen · 1729 · D

how can i keep my mac awake and locked?

正式首次稿加了 should，还补写了对闲置期间的解释。纠偏后删去附加说明，措辞几乎回到原文，只删掉 Note that。通俗稿拆句，中性稿沿用主要句式。篇幅合规并不保证正式语体足够明显。

### LFRQA 第 1 题 · Qwen · 1729 · M

how can i keep my mac awake and locked?

三个新版都保留了系统版本和锁屏条件。正式稿用 employ、applications 等词替换，通俗稿用 stop、go to 等表达。旧通俗版另加一句有关性能的总结，新版去掉了这句。

### LFRQA 第 4 题 · Qwen · 1729 · D

how do i run proper https on an internal network?

原版正式稿把 should 写成 must。新版保留 should，但首次稿补写大量解释，纠偏后仍过长。通俗稿两次都新增 may。中性稿首次逐字照抄，第二次只做局部改动。

### LFRQA 第 4 题 · Qwen · 1729 · M

how do i run proper https on an internal network?

正式首次稿在原文后增加多条推论。纠偏后全文回到原文，词数合规但没有完成改写。通俗稿将 Avoid relying 改为 Do not rely，保留了否定含义，却触发字面检查。中性稿只删改少数词。
