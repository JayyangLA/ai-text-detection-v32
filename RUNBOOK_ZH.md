# v32 离线复算与验证

[项目首页](README.md) · [文件导航](WORKSPACE_PATHS.md) · [验证记录](verification/REPORT_ZH.md)

直接阅读 [交叉修订](analysis/cross_40/deliverables/CROSS.html)、[空反馈](analysis/feedback_style/deliverables/INDEX.html) 和 [Style 两轮对照](analysis/feedback_style/deliverables/INDEX.html#style) 只需本地浏览器。以下命令都使用已保存的研究材料，无需 API 密钥。

## 环境

建议从项目根目录执行。以下按本机已验证的独立 harness 环境写命令。迁移时将整个目录一起复制，换成相应 Python 路径即可。程序根据 `v32.py` 的位置定位资源。

~~~powershell
$py = 'F:/Anaconda/envs/harness/python.exe'
& $py -I -B -X utf8 v32.py --help
~~~

本机实测 Python 3.11.17、PyTorch 2.14.1+cu126、Transformers 5.19.0、NumPy 2.4.6，显卡为 RTX 3050 Laptop。跨机器复建可用[依赖清单](requirements.txt)。先准备匹配设备的 PyTorch。项目附带的检测辅助包包含 Windows CPython 3.11 扩展，其他系统需要为目标平台安装匹配的依赖并重新验证控制样本。

## 1　检查已有样本

~~~powershell
& $py -I -B -X utf8 v32.py status --route cross --n 40
& $py -I -B -X utf8 v32.py status --route empty --n 40
& $py -I -B -X utf8 v32.py status --route style --n 5
& $py -I -B -X utf8 style_v2.py status
~~~

| 批次 | 统计单位 | 成功生成次数 |
| --- | --- | ---: |
| 交叉修订 | 两域合计，前 5 题有 80 份终稿，后 35 题有 560 份 | 640 |
| 空反馈 | 复用 394 份终稿，另有 123 份初稿各修订两次 | 246 |
| Style 1 | 80 个原文任务各生成三版 | 240 |
| Style 2 | 240 份首次稿，89 份触发一次纠偏 | 329 |
| 合计 | 另有 1 次空反馈请求因网络中断没有回执 | 1,455 |

交叉修订的 `rest35` 指每域第 6 至 40 题。命令行的 `--n 35` 指第 1 至 35 题，两者样本不同。Style 2 首次稿和最终稿共用 151 份输出。统计时按照任务配对，计算生成次数时按成功回执去重。

## 2　核对基线、图表和交付文件

~~~powershell
& $py -I -B -X utf8 v32.py verify --assets
& $py -I -B -X utf8 analysis/source/readme_figures.py --check
& $py -I -B -X utf8 analysis/pilot_05/source/verify_release.py
& $py -I -B -X utf8 analysis/cross_40/source/verify_release.py
& $py -I -B -X utf8 analysis/feedback_style/source/verify.py
~~~

第一条命令检查本地模型和冻结文件，复算基线并核对各批清单。第二条从两份 CSV 重建图表并与首页图片逐字比较，去掉 `--check` 可重新导出 SVG。最后三个脚本按顺序检查报告、表格、逐稿数据和链接，在各自的 `results/validation.json` 记录摘要。复算会更新报告与验证清单，保留原始请求和检测分数。

[浏览器阅读版](analysis/deliverables/README.html)与项目首页共用一份 Markdown。仅重新排版时需要本机已有的 markdown-it-py 4.2.0。执行 [build_readme.py](analysis/source/build_readme.py) 导出 HTML，附加 --check 可检查网页与首页是否同步。

## 3　重建统计与交互报告

| 执行顺序 | 入口 | 复算内容 |
| --- | --- | --- |
| 1 | [前 5 题小试](analysis/pilot_05/README.md) | 交叉修订、Style 1、选题敏感性和 64-token 输入 |
| 2 | [后 35 题与合并 40 题](analysis/cross_40/README.md) | 还原题序分组、修订差与来源差，复查初稿和终稿 |
| 3 | [Style 2 旧稿回查](experiments/style_v2/README.md) | 对 240 份 Style 1 稿件执行相同规则 |
| 4 | [空反馈和 Style 2](analysis/feedback_style/README.md) | 核对有建议子集、清空前后的配对、三阶段改写和输入长度 |

各页列出完整命令。本机回执在 `local/experiments/`、`local/style_v2/`。包含研究原文的报告、逐条分数和请求档案只在本地使用。

## 4　程序测试与检测端复核

~~~powershell
& $py -I -B -X utf8 verification/tests.py
& $py -I -B -X utf8 verification/test_style_v2.py
& $py -I -B -X utf8 analysis/cross_40/source/test_extension.py
& $py -I -B -X utf8 analysis/feedback_style/source/test_paired.py
~~~

另外三种检查使用本地模型和 CUDA。按需要在同一环境中执行。

- `v32.py verify --assets --detectors` 重建检测输入并重评 8 份控制样本。
- [smoke.py](verification/smoke.py) 用原文模拟返回，实际执行六检测器评分，阻止网络连接和读取相邻项目。
- [check_all.py](verification/check_all.py) 复核全部 1,680 份基线文本，单独写入验证摘要。

LFRQA 的历史检索可用装有 PyArrow 的 Python 执行 [source/retrieve.py](source/retrieve.py)。其余实验直接读取项目内的冻结证据。
