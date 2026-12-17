"""Build the README figures from local estimates. Run with --check for a read-only audit."""

import csv
import json
from decimal import Decimal, ROUND_HALF_UP
from html import escape
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'deliverables'
DOMAINS = ('ASQA', 'LFRQA')
NAMES = dict(desklib='Desklib', mage='MAGE', superannotate='SuperAnnotate',
             fast_gpt2='Fast-GPT2', radar='RADAR', roberta='RoBERTa')
INK, MUTED, RULE, AXIS = '#19233B', '#46546D', '#E5EAF3', '#9BAAC3'
INDIGO, REVISER, SOURCE = '#403990', '#294E9B', '#9B4219'
NEUTRAL, FORMAL, PLAIN = '#516681', '#62419A', '#007565'
BG = '#FFFFFF'


def estimates(path, terms, field, group=None):
    with (ROOT / path).open(encoding='utf-8-sig', newline='') as f:
        rows = [r for r in csv.DictReader(f) if r.get('group') == group
                and r['metric'] == 'auroc' and r['effect'] in terms]
    values = {(r['domain'], r['detector'], r['effect']): float(r[field]) for r in rows}
    if len(rows) != len(values) or len(values) != len(DOMAINS) * len(NAMES) * len(terms):
        raise ValueError(f'Incomplete or duplicated estimates in {path}')
    return values


def signed(v):
    value = Decimal(str(round(v, 9))).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
    return f'{value:+.2f}'.replace('-', '−')


class Figure:
    show_title = True

    def __init__(self, h, title, desc):
        self.items = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="{h}" '
            f'viewBox="0 0 1040 {h}" role="img" aria-labelledby="title desc">',
            f'<title id="title">{title}</title><desc id="desc">{desc}</desc>',
            '<style>text{font-family:Arial,"Microsoft YaHei","PingFang SC",sans-serif;'
            'font-variant-numeric:tabular-nums;paint-order:stroke;stroke:white;stroke-width:3px;stroke-linejoin:round}</style>',
            f'<rect width="1040" height="{h}" fill="{BG}"/>',
        ]
        if self.show_title:
            self.text(29, 41, title, 24, INK, 700)

    def text(self, x, y, value, size=17, color=INK, weight=400, anchor='start'):
        self.items.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
                          f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>')

    def line(self, x, y, x2, y2, color=RULE, width=1):
        self.items.append(f'<line x1="{x}" y1="{y}" x2="{x2}" y2="{y2}" '
                          f'stroke="{color}" stroke-width="{width}"/>')

    def band(self, x, y, w, h):
        self.items.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="#F4F7FB"/>')

    def bar(self, x, y, w, fraction, color):
        for width, fill in [(w, '#EAF0F7'), (round(w * fraction, 2), color)]:
            self.items.append(f'<rect x="{x}" y="{y}" width="{width}" height="8" rx="4" fill="{fill}"/>')

    def marker(self, x, y, color, diamond=False):
        if diamond:
            self.items.append(f'<path d="M{x} {y-6.5}l6.5 6.5 -6.5 6.5 -6.5 -6.5Z" '
                              f'fill="{color}" stroke="white" stroke-width="1.3"/>')
        else:
            self.items.append(f'<circle cx="{x}" cy="{y}" r="6.5" fill="{color}" '
                              'stroke="white" stroke-width="1.3"/>')

    def save(self, name):
        path = OUT / name
        data = '\n'.join(self.items + ['</svg>', ''])
        if '--check' in sys.argv:
            if path.read_text(encoding='utf8') != data:
                raise ValueError(f'Outdated figure: {name}')
        else:
            path.write_text(data, encoding='utf8', newline='\n')
        print(name, 'OK')


def cross():
    reviser, source = 'reviser_average', 'source_average'
    path = 'cross_40/results/contrasts.csv'
    vals = estimates(path, (reviser, source), 'value', 'rest')
    larger = sum(abs(vals[d, n, reviser]) > abs(vals[d, n, source]) for d in DOMAINS for n in NAMES)
    assert larger == 11 and all(-5 <= v <= 30 for v in vals.values())

    f = Figure(521, '12 组中有 11 组：更换修订模型的 AUROC 变化更大',
               '每域后 35 题。比较 Qwen 减 DeepSeek 的 AUROC 差值。修订差用蓝色圆点，来源差用橙色菱形。仅 ASQA 的 RADAR 来源差绝对值更大。')
    f.text(29, 71, '每域后 35 题 · Qwen − DeepSeek · AUROC 百分点 · 两个数据集共用同一刻度', 16, MUTED)
    f.line(31, 88, 1009, 88)
    keys = [(reviser, REVISER, False, 32, '只换修订模型'),
            (source, SOURCE, True, 310, '换初稿和审阅来源')]
    for _, color, diamond, x, label in keys:
        f.line(x, 112, x+40, 112, color, 2)
        f.marker(x+20, 112, color, diamond)
        f.text(x+49, 118, label, 16, color, 700)
    for i in range(len(NAMES)):
        y = 195 + i * 48
        if i % 2 == 0:
            f.band(22, y-21, 996, 43)
        else:
            f.line(32, y+22, 1008, y+22)
    f.line(599, 141, 599, 463)
    f.text(32, 161, '检测器', 17, INK, 700)
    for i, name in enumerate(NAMES.values()):
        f.text(32, 201+i*48, name, 17, INK, 600)
    for d, x in zip(DOMAINS, (190, 612), strict=True):
        f.text(x, 161, d, 19, INK, 700)
        f.text(x+332, 161, '修订差', 16, REVISER, 700, 'end')
        f.text(x+391, 161, '来源差', 16, SOURCE, 700, 'end')

        def pos(v):
            return round(x+5+(v+5)*7.35, 2)

        for v in (-5, 0, 10, 20, 30):
            t = pos(v)
            f.line(t, 172, t, 460, AXIS if v == 0 else RULE, 1.5 if v == 0 else 1)
            f.text(t, 483, str(v).replace('-', '−'), 16, MUTED, 700 if v == 0 else 400, 'middle')
        for i, n in enumerate(NAMES):
            y = 195+i*48
            for (term, color, diamond, _, _), dy, column in zip(keys, (-8, 8), (332, 391), strict=True):
                k = d,n,term
                yy = y+dy
                middle = pos(vals[k])
                f.line(pos(0), yy, middle, yy, color, 2.5)
                f.marker(middle, yy, color, diamond)
                f.text(x+column, y+6, signed(vals[k]), 17, color, 700, 'end')
    f.text(29, 507, '点离零线越远，变化幅度越大；带符号的数值是 Qwen − DeepSeek 的 AUROC 差。', 16, MUTED)
    f.save('reviser.svg')


def style():
    terms = [s+'_formal_plain' for s in ('old', 'first', 'final')]
    vals = estimates('feedback_style/results/style.csv', terms, 'pp')
    f = Figure(446, '第二轮首次改写时，MAGE 的 AUROC 差值已由负转正',
               '正式稿减通俗稿的 AUROC 差值在两域都于纠偏前由负转正。紫色圆点为正式稿更高，青绿色菱形为通俗稿更高。')
    f.text(29, 71, '每域 5 题 · 正式稿 − 通俗稿（AUROC 百分点） · 检测器最多读取前 128 个 token', 16, MUTED)
    f.line(31, 88, 1009, 88)
    f.marker(39, 111, FORMAL)
    f.text(52, 117, '正式稿更高', 16, FORMAL, 700)
    f.marker(182, 111, PLAIN, True)
    f.text(195, 117, '通俗稿更高', 16, PLAIN, 700)
    f.text(1010, 117, '两域共用同一刻度；点为估计值', 16, MUTED, 400, 'end')

    def pos(v):
        return round(263 - 4.55*v, 2)

    f.line(550, 138, 550, 400)
    for d, start in zip(DOMAINS, (78, 571), strict=True):
        f.band(start-9, 138, 443, 265)
        f.text(start+210, 153, d, 19, INK, 700, 'middle')
        for v in (-20, -10, 0, 10, 20):
            f.line(start, pos(v), start+425, pos(v), AXIS if v == 0 else RULE, 1.5 if v == 0 else 1)
            if d == DOMAINS[0]:
                f.text(start-17, pos(v)+6, str(v).replace('-', '−'), 16, MUTED, 700 if v == 0 else 400, 'end')
        points = []
        for i, t in enumerate(terms):
            v = vals[d, 'mage', t]
            x, y = start+62+i*151, pos(v)
            color = PLAIN if v<0 else FORMAL
            if points:
                px, py, pv = points[-1]
                if pv*v < 0:
                    mid = round(px+(x-px)*pv/(pv-v), 2)
                    f.line(px, py, mid, pos(0), PLAIN if pv<0 else FORMAL, 3)
                    f.line(mid, pos(0), x, y, color, 3)
                else:
                    f.line(px, py, x, y, color, 3)
            points.append((x, y, v))
            f.text(x, 387, ('Style 1','Style 2 首次稿','Style 2 最终稿')[i],
                   17, INK, 600, 'middle')
        for x, y, v in points:
            color = PLAIN if v<0 else FORMAL
            f.marker(x, y, color, v<0)
            f.text(x, y-15, signed(v), 20, color, 700, 'middle')
    f.text(29, 431, '正值表示正式稿 AUROC 更高；这里比较两种写法，不是各自相对直接初稿 D 的变化。', 16, MUTED)
    f.save('style.svg')


def module_comparison_figure(columns, groups, formatter):
    f = Figure(517, '与直接写作相比，哪项改动的检测变化最大？',
               '每个数据集前五题。各列为 AUROC 变化幅度的中位数，三列共用同一刻度。')
    f.text(29, 71, 'AUROC 变化幅度的中位数（百分点） · 每域 5 题，6 个检测器', 16, MUTED)
    f.line(31, 88, 1009, 88)
    colors = (INDIGO, NEUTRAL, NEUTRAL, NEUTRAL, NEUTRAL, FORMAL, PLAIN)
    positions = (285, 529, 773)
    for x, (label, _) in zip(positions, groups, strict=True):
        f.text(x, 120, label, 18, INK, 700)
    for i, (label, color) in enumerate(zip(columns, colors, strict=True)):
        y = 158+i*51
        if i in (0, 6):
            f.band(22, y-24, 996, 47)
        else:
            f.line(32, y+23, 1008, y+23)
        f.text(34, y+3, ('Style · ' if i>=4 else '')+label, 18, color, 700 if i in (0, 6) else 600)
        for x, (_, values) in zip(positions, groups, strict=True):
            v = values[i]
            assert 0 <= v <= 20
            f.text(x, y-4, formatter(v), 21, color, 700)
            f.bar(x, y+7, 171, v/20, color)
    f.text(29, 503, '三列共用 0–20 个百分点的刻度；横条只表示变化大小，不区分 AUROC 升降。', 16, MUTED)
    return f.items + ['</svg>']


class Flow(Figure):
    palette = [('#F2F5FA', INK), ('#EFEEFF', INDIGO),
               ('#FFF2E7', '#9B4219'), ('#DBF5EF', '#006457'),
               ('#E8EFFF', '#294E9B'), ('#F2EBFF', '#62419A')]
    def box(self, x, y, w, title, detail, tone=0):
        bg, fg = self.palette[tone]
        self.items.append(f'<rect x="{x}" y="{y-38}" width="{w}" height="76" rx="10" fill="{bg}"/>')
        self.text(x+w/2, y-5, title, 20, fg, 700, 'middle')
        self.text(x+w/2, y+22, detail, 17, MUTED, 400, 'middle')

    def arrow(self, x, y, end, dest=None):
        dest = y if dest is None else dest
        self.items.append(f'<path d="M{x} {y} H{(x+end)//2} V{dest} H{end-10}" '
                          f'fill="none" stroke="{MUTED}" stroke-width="2"/>'
                          f'<path d="M{end-2} {dest} l-10 -6 v12 Z" fill="{MUTED}"/>')


class Diagram(Flow):
    show_title = False

    def headers(self, *columns):
        for x, label in columns:
            self.text(x, 40, label, 20, INK, 700, 'middle')

    def down(self, x, y, end):
        self.line(x, y, x, end-10, MUTED, 2)
        self.items.append(f'<path d="M{x} {end-2} l-6 -10 h12 Z" fill="{MUTED}"/>')


def overview():
    f = Diagram(256, '从 v3 的发现到 v32 的三项实验',
                '多模型协作包括交叉修订和空反馈对照。Style 比较三种写法，并控制篇幅和内容。两条路线共用六个检测器。')
    f.items.append('<rect x="16" y="70" width="172" height="116" rx="10" fill="#F2F5FA"/>')
    f.text(102, 102, 'v3 的发现', 20, INK, 700, 'middle')
    f.text(102, 134, '更换生成模型', 18, MUTED, 400, 'middle')
    f.text(102, 161, '明显影响检测结果', 18, MUTED, 400, 'middle')
    for y, tone, module, question, experiment, change, follow, control in [
        (69, 1, '多模型协作模块', '谁负责最后一次修订？', '交叉修订实验', '只换修订模型', '空反馈对照实验', '去掉审阅建议'),
        (187, 3, 'Style 模块', '采用什么样的写法？', '风格改写实验', '同一原文，三种写法', '篇幅与内容控制', '限定词数，核对内容')]:
        f.arrow(188, 128, 230, y)
        f.box(230, y, 202, module, question, tone)
        f.arrow(432, y, 464)
        f.box(464, y, 176, experiment, change, tone)
        f.arrow(640, y, 672)
        f.box(672, y, 176, follow, control, tone)
        f.arrow(848, y, 886, 128)
    f.box(886, 128, 138, '六个检测器', '统计分析')
    f.save('experiment-overview.svg')


def flows():
    overview()
    f = Diagram(480, '交叉修订', '同一道题、同一个种子。两个模型各写一份初稿并自行审阅，每份分别交给两个模型修订。')
    f.headers((127, '同一道题'), (393, '谁写初稿、提意见？'), (710, '谁修订？'), (946, '得到终稿'))
    f.box(24, 240, 206, '同一个问题', '固定随机种子')
    for y, author, tone in [(144, 'Qwen', 1), (336, 'DeepSeek', 2)]:
        f.arrow(230, 240, 276, y)
        f.box(276, y, 234, author, '初稿和对应的审阅意见', tone)
        for offset, editor, tag in [(-46, 'Qwen', 'Q'), (46, 'DeepSeek', 'DS')]:
            row = y+offset
            f.arrow(510, y, 594, row)
            f.box(594, row, 232, editor + ' 修订', '沿用左侧初稿和意见', tone)
            f.arrow(826, row, 870)
            f.text(944, row+6, ('Q' if tone == 1 else 'DS') + ' → ' + tag, 21, INK, 700, 'middle')
    f.line(24, 436, 1016, 436)
    f.text(520, 465, '箭头左边是初稿和审阅来源，右边是修订模型。Q 代表 Qwen，DS 代表 DeepSeek。', 18, MUTED, 400, 'middle')
    f.save('routes.svg')

    f = Diagram(506, '审阅建议从哪里来', 'v3 生成初稿和审阅记录，v32 从记录中取出有效意见，比较保留和清空意见后的终稿。')
    f.headers((520, 'v3 生成初稿和审阅记录'))
    f.box(24, 105, 272, '根据问题写初稿', '程序统计初稿词数')
    f.arrow(296, 105, 356)
    f.box(356, 105, 328, '写初稿的模型自行审阅', '引用初稿原句，提出修改建议')
    f.arrow(684, 105, 744)
    f.box(744, 105, 272, '程序筛选建议', '核对引文、条数和总词数')
    f.items.append(f'<path d="M880 143 V170 H520" stroke="{MUTED}" stroke-width="2" fill="none"/>')
    f.down(520, 170, 196)
    f.box(185, 234, 670, 'v32 取出同一份审阅记录，设置两种条件', '两组都保留问题、初稿、修订要求和程序生成的词数报告')
    f.line(260, 294, 780, 294, MUTED, 2)
    f.line(520, 272, 520, 294, MUTED, 2)
    for x, label, detail, tone in [(260, '交叉修订', '保留通过检查的内容建议', 1),
                                   (780, '空反馈对照', '清空内容建议', 2)]:
        f.down(x, 294, 319)
        f.box(x-209, 357, 418, label, detail, tone)
        f.down(x, 395, 428)
        f.text(x, 449, 'Qwen 修订稿和 DeepSeek 修订稿', 19, INK, 700, 'middle')
    f.text(520, 488, '分别检测终稿，固定修订模型比较有无建议时的 AUROC', 19, MUTED, 400, 'middle')
    f.save('review-flow.svg')

    f = Diagram(470, '以直接写作为共同基准', '固定同一批问题与种子，每次对照直接写作，分别改变生成模型、写作流程或追加改写。')
    f.headers((137, '共同基准'), (510, '每次改变一项'), (874, '与 D 比较'))
    f.box(24, 244, 226, 'D · 直接写作', '同一批问题和种子')
    for y,title,detail,output,what,tone in [
        (102, '更换生成模型', 'Qwen 和 DeepSeek 分别直接写', '两个模型的 D', '比较直接写作结果', 1),
        (244, '更换写作流程', 'R 检索、M 审阅修订、S 规划', 'R、M、S 各自对 D', '固定生成模型', 0),
        (386, '在 D 后加入 Style', 'Qwen 从每份初稿独立改写三次', '中性、正式、通俗', '分别与同一份原文比较', 3)]:
        f.arrow(250,244,338,y)
        f.box(338,y,344,title,detail,tone)
        f.arrow(682,y,734)
        f.box(734,y,280,output,what,tone)
    f.save('style-design.svg')

    path = ROOT / '../experiments/cross/rest35/results/metrics.json'
    cells = json.loads(path.read_text(encoding='utf8'))['detectors']['desklib']['domains']['ASQA']['cells']
    a, b, c, d = [100*cells[k]['auroc']['estimate'] for k in ('Q>Q','Q>DS','DS>Q','DS>DS')]
    f = Flow(359, '同一行换修订模型，同一列换初稿和审阅来源',
             'ASQA 后 35 题，Desklib。两行的差值平均衡量修订模型的影响，两列的差值平均衡量来源的影响。')
    f.text(1010, 40, 'ASQA 后 35 题   /   Desklib', 17, MUTED, 400, 'end')
    for tone, (x, label) in enumerate([(134, '初稿和审阅来源'), (395, 'Qwen 修订'),
                                       (628, 'DeepSeek 修订'), (888, '横向比较')]):
        f.text(x, 85, label, 18, f.palette[tone][1], 700, 'middle')
    for y, name, u, v in [(139, 'Qwen', a, b), (233, 'DeepSeek', c, d)]:
        f.box(28, y, 212, name, '同一份初稿和意见')
        f.arrow(240, y, 292)
        f.box(292, y, 206, f'{u:.2f}%', 'AUROC', 1)
        f.text(512, y+7, '−', 23, INDIGO, 700, 'middle')
        f.box(525, y, 206, f'{v:.2f}%', 'AUROC', 2)
        f.arrow(731, y, 764)
        f.box(764, y, 248, signed(u-v)+' 个百分点', '换修订模型', 3)
    f.text(134, 318, '纵向比较 · 换来源', 18, '#9B4219', 700, 'middle')
    for x, val in [(395, a-c), (628, b-d)]:
        f.text(x, 318, signed(val)+' 个百分点', 19, '#9B4219', 700, 'middle')
    f.save('cross-design.svg')

    f = Flow(262, '空反馈对照只需新生成 246 份终稿', '197 份原本无建议的初稿复用终稿，123 份清空建议后重新修订。')
    f.box(28, 155, 190, '320 份初稿', '原来有内容建议吗？')
    for y, i, n, action, label, result in [
        (105, 1, '有建议 · 123 份', '清空建议', '两个模型分别重写', '新生成 246 份'),
        (205, 0, '无建议 · 197 份', '输入完全相同', '沿用交叉修订结果', '复用 394 份')]:
        f.arrow(218, 155, 278, y)
        f.box(278, y, 204, n, action, i)
        f.arrow(482, y, 530)
        f.box(530, y, 222, result, label, i)
        f.arrow(752, y, 810, 155)
    f.box(810, 155, 202, '640 份终稿', '每个修订模型 320 份')
    f.save('feedback-flow.svg')

    f = Diagram(302, '同一份原文，三次独立改写', 'Qwen 从同一份 v3 答案分别生成中性稿、正式稿和通俗稿。')
    f.box(24, 151, 224, '一份 v3 原文', '初稿 D 或历史修订稿 M')
    f.arrow(248, 151, 314)
    f.box(314, 151, 224, 'Qwen 改写', '每次都从原文开始', 4)
    for y, title, detail, tone in [(57, '中性稿', '尽量保留原有语气，只做少量改述', 0),
                                   (151, '正式稿', '选用更精确的词，写成完整分句', 5),
                                   (245, '通俗稿', '使用常见词，必要时拆开长句', 3)]:
        f.arrow(538, 151, 650, y)
        f.box(650, y, 362, title, detail, tone)
    f.save('style-variants.svg')

    f = Diagram(706, '同一批原文，两套改写流程',
                'Style 1 直接保留改写稿。Style 2 从原文重新改写，首次稿单独留存和评分。程序检查后，未通过的稿件只纠偏一次，复查仍有标记也保留。')
    f.box(320, 54, 400, '同一批 v3 原文', '40 份直接初稿 D 和 40 份历史修订稿 M')
    f.line(520, 92, 520, 112, MUTED, 2)
    f.line(226, 112, 754, 112, MUTED, 2)
    for x in (226, 754):
        f.down(x, 112, 140)
        f.down(x, 216, 249)
    f.box(46, 178, 360, 'Style 1 · 基础提示词', '要求保留原意，词数浮动不超过 10%', 4)
    f.box(574, 178, 360, 'Style 2 · 改进提示词', '明确目标词数，限制中性稿的改动幅度', 5)
    f.box(46, 287, 360, '按三种风格改写', '每份原文分三次改写：中性、正式、通俗', 4)
    f.box(574, 287, 360, '首次改写', '240 份首次稿全部留存，单独评分', 5)
    for x in (226, 754):
        f.down(x, 325, 345)
    f.box(46, 383, 360, '直接保留', '每种写法只生成一次，不做纠偏', 4)
    f.down(226, 421, 610)
    f.box(574, 383, 360, '程序检查', '核对词数、编辑幅度、数字和限定词等', 5)
    f.line(754, 421, 754, 442, MUTED, 2)
    f.line(623, 442, 885, 442, MUTED, 2)
    for x, title, detail, tone in [(623, '151 份通过', '沿用首次稿', 5),
                                   (885, '89 份未通过', '按检查结果纠偏一次', 2)]:
        f.down(x, 442, 470)
        f.box(x-116, 508, 232, title, detail, tone)
        f.line(x, 546, x, 576, MUTED, 2)
    f.line(623, 576, 885, 576, MUTED, 2)
    f.down(754, 576, 610)
    f.box(46, 648, 360, '第一轮结果', '240 份改写稿', 4)
    f.box(574, 648, 360, '第二轮最终结果', '151 份首次稿 ＋ 89 份纠偏稿', 5)
    f.save('style-flow.svg')


def style_result_figures():
    from runpy import run_path
    from statistics import mean, median

    # Reuse the D-matched offline comparison rather than all D+M scoring rows.
    comparison = run_path(str(Path(__file__).with_name('style_comparison.py')))
    stages = ('Style 1', 'Style 2 首次稿', 'Style 2 最终稿')
    neutral, formal, plain = NEUTRAL, FORMAL, PLAIN
    variants = ('neutral', 'formal', 'plain')
    qualities = []
    magnitudes = []
    final_rows = None
    for stage, folder in comparison['STAGES'].items():
        outputs = comparison['load'](f'experiments/{folder}/results/scored.json')
        details = comparison['load'](f'experiments/{folder}/results/quality.json')['details']
        by_original = {}
        for row in outputs:
            key = tuple(row[k] for k in ('domain', 'model', 'task_id', 'seed', 'source'))
            by_original.setdefault(key, {})[row['variant']] = details[row['id']]
        assert len(outputs) == len(details) == 240 and len(by_original) == 80
        assert all(set(t) == set(variants) for t in by_original.values())
        groups = list(by_original.values())
        widths = sum(q['within_10pct'] for q in details.values()) / len(details)
        triple = sum(all(t[v]['within_10pct'] for v in variants) for t in groups)
        over = sum(t['plain']['word_ratio'] > 1.1 for t in groups)
        neutral_edits = mean(t['neutral']['word_edit_fraction'] for t in groups)
        sentence_gap = mean(t['formal']['target']['mean_sentence'] -
                            t['plain']['target']['mean_sentence'] for t in groups)
        qualities.append([
            (f'{triple}/80', triple / 80), (f'{neutral_edits:.1%}', neutral_edits),
            (f'{widths:.2%}', widths), (f'{over}/80', over / 80),
            (f'{sentence_gap:.2f} 词', sentence_gap / 10)])
        main = [r for r in comparison['compute'](stage) if r[2] is None]
        assert len(main) == 12
        if stage == 'final':
            final_rows = main
        magnitudes.append(comparison['summary'](main)[4:])

    def cell(f, x, y, w, label, frac, color):
        f.text(x, y-4, label, 23, color, 700)
        f.bar(x, y+7, w, frac, color)

    def table(f, rows, columns, positions, labels_at=34, line_width=1):
        f.line(31, 88, 1009, 88, RULE, line_width)
        for x, heading in zip(positions, columns, strict=True):
            f.text(x, 120, heading, 18, INK, 700)
        for i, (name, color, values, emphasize) in enumerate(rows):
            y = 161 + i * 59
            if emphasize:
                f.band(22, y-27, 996, 52)
            else:
                f.line(32, y+25, 1008, y+25)
            f.text(labels_at, y+4, name, 18, color if emphasize else INK, 700 if emphasize else 600)
            for x, (label, frac, cell_color) in zip(positions, values, strict=True):
                cell(f, x, y, 143 if len(positions) == 3 else 112, label, frac, cell_color)

    f = Figure(438, '第二轮中性稿改动更少，纠偏后篇幅更稳',
               '三稿词数均合规从 10/80 增至 45/80，再到 62/80；中性稿平均词编辑率从 37.1% 降至 3.0%，最终为 3.4%。')
    f.text(29, 71, '80 份原文（40 份 D ＋ 40 份 M） · 每份各写三稿 · 横条只在同一指标内比较', 16, MUTED)
    quality_rows = ['三稿词数均合规', '中性稿平均词编辑率', '单稿词数合规率',
                    '通俗稿超长', '正式稿与通俗稿平均句长差']
    colors = [plain, formal, neutral, neutral, neutral]
    rows = [(label, color, [(*series[i], color) for series in qualities], i < 2)
            for i, (label, color) in enumerate(zip(quality_rows, colors, strict=True))]
    table(f, rows, stages, (348, 568, 788))
    f.save('style-quality.svg')

    fmt = comparison['fmt']
    f = Figure(342, '首次改写时，中性稿与通俗稿的变化幅度排序已反转',
               '三阶段相对 D 的 AUROC 变化幅度：中性 12.25、1.90、1.60；正式 5.98、3.73、3.83；通俗 5.20、10.40、10.88 个百分点。')
    f.text(29, 71, '仅用 40 份直接初稿 D · 12 组 AUROC 变化幅度的中位数（百分点，升降都计入）', 16, MUTED)
    rows = [(name, color, [(fmt(s[i]), s[i]/15, color) for s in magnitudes], i != 1)
            for i, (name, color) in enumerate([('中性稿', neutral), ('正式稿', formal), ('通俗稿', plain)])]
    table(f, rows, stages, (348, 568, 788))
    f.text(29, 319, '横条同刻度（0–15 个百分点）；比较变化大小，不表示 AUROC 上升或下降。', 16, MUTED)
    f.save('style-detection.svg')

    f = Figure(342, '固定 Qwen 执笔，初稿不同，变化最大的一步也不同',
               'Qwen 初稿中通俗改写的变化最大；DeepSeek 初稿中，清空建议后修订的变化最大。')
    f.text(29, 71, '仅用 40 份 D · Style 使用第二轮最终稿 · 相对各自 D 的 AUROC 变化幅度（百分点）', 16, MUTED)
    assert final_rows is not None
    idx = (7, 8, 4, 5, 6)
    names = ('按原建议修订', '清空建议修订', '中性稿', '正式稿', '通俗稿')
    rows = []
    for label, j in [('Qwen 初稿',4), ('DeepSeek 初稿',5), ('两种来源等权',3)]:
        vals = [median(abs(r[j][i]) for r in final_rows) for i in idx]
        color = '#9B4219' if j == 5 else plain
        default = ('#9B4219', '#9B4219', neutral, formal, plain)
        values = [(fmt(v), v/15, default[k] if v == max(vals) else '#516681')
                  for k, v in enumerate(vals)]
        rows.append((label, color, values, j != 3))
    table(f, rows, names, (209, 371, 533, 695, 857))
    f.text(29, 319, '横条同刻度（0–15 个百分点）；每行最长的一条用颜色标出。', 16, MUTED)
    f.save('style-qwen.svg')


if __name__ == '__main__':
    flows()
    cross()
    style()
    style_result_figures()
