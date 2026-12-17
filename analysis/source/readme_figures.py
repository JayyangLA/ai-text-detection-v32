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
INDIGO, BLUE, GOLD, ORANGE, RED = '#403990', '#80A6E2', '#FBDD85', '#F46F43', '#CF433E'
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
    def __init__(self, h, title, desc):
        self.items = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="{h}" '
            f'viewBox="0 0 1040 {h}" role="img" aria-labelledby="title desc">',
            f'<title id="title">{title}</title><desc id="desc">{desc}</desc>',
            '<style>text{font-family:Arial,"Microsoft YaHei","PingFang SC",sans-serif;'
            'font-variant-numeric:tabular-nums;paint-order:stroke;stroke:white;stroke-width:3px;stroke-linejoin:round}</style>',
            f'<rect width="1040" height="{h}" fill="{BG}"/>',
        ]
        self.text(29, 41, title, 24, INK, 700)

    def text(self, x, y, value, size=17, color=INK, weight=400, anchor='start'):
        self.items.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
                          f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>')

    def line(self, x, y, x2, y2, color=RULE, width=1):
        self.items.append(f'<line x1="{x}" y1="{y}" x2="{x2}" y2="{y2}" '
                          f'stroke="{color}" stroke-width="{width}"/>')

    def point(self, x, y, main=True):
        if main:
            self.items.append(f'<circle cx="{x}" cy="{y}" r="7" fill="{INDIGO}" '
                              'stroke="white" stroke-width="1.5"/>')
        else:
            self.items.append(f'<path d="M{x} {y-7}l7 7 -7 7 -7 -7Z" '
                              f'fill="{GOLD}" stroke="{RED}" stroke-width="2"/>')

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
    terms = ['reviser_average', 'source_average']
    vals = estimates('cross_40/results/contrasts.csv', terms, 'value', 'rest')
    larger = sum(abs(vals[d, n, terms[0]]) > abs(vals[d, n, terms[1]])
                 for d in DOMAINS for n in NAMES)
    if larger != 11:
        raise ValueError('Review figure caption after updating estimates')
    figure = Figure(452, '12 组比较中，有 11 组在更换修订模型时差异更大',
                    '每域后 35 题。12 组中有 11 组的修订差绝对值大于来源差，例外是 ASQA 的 RADAR。')
    figure.point(37, 74)
    figure.text(53, 80, '换修订模型', 17, INDIGO, 700)
    figure.point(190, 74, False)
    figure.text(207, 80, '换初稿和审阅来源', 17, RED, 700)
    figure.text(1010, 80, '每域后 35 题   /   Qwen − DeepSeek   /   AUROC 百分点', 16, MUTED, 400, 'end')
    figure.line(28, 100, 1012, 100)
    for i, name in enumerate(NAMES.values()):
        figure.text(29, 164 + 43*i, name, 17, INK, 600)
    for j, d in enumerate(DOMAINS):
        left = 188 + j*426
        figure.text(left, 128, d, 19, INK, 700)
        figure.text(left+306, 128, '修订差', 16, INDIGO, 700, 'end')
        figure.text(left+380, 128, '来源差', 16, RED, 700, 'end')

        def pos(x):
            return round(left+32+6.4*x, 2)

        for v in (-5, 0, 10, 20, 30):
            figure.line(pos(v), 139, pos(v), 394, AXIS if v == 0 else RULE, 1.5 if v == 0 else 1)
            figure.text(pos(v), 424, str(v).replace('-', '−'), 16, MUTED, 400, 'middle')
        for i, n in enumerate(NAMES):
            r, s = (vals[d, n, t] for t in terms)
            y = 158 + i*43
            figure.line(pos(0), y-8, pos(r), y-8, BLUE, 4)
            figure.line(pos(0), y+8, pos(s), y+8, ORANGE, 3)
            figure.point(pos(s), y+8, False)
            figure.point(pos(r), y-8)
            figure.text(left+306, y+6, signed(r), 17, INDIGO, 700, 'end')
            figure.text(left+380, y+6, signed(s), 17, RED, 600, 'end')
    figure.save('reviser.svg')


def style():
    terms = [s+'_formal_plain' for s in ('old', 'first', 'final')]
    vals = estimates('feedback_style/results/style.csv', terms, 'pp')
    figure = Figure(426, '第二轮首次改写时，MAGE 的 AUROC 差值已由负转正',
                    '两域正式稿减通俗稿的 AUROC 差值都在纠偏前由负转正。')
    figure.text(29, 73, '正式稿 − 通俗稿   /   AUROC 百分点   /   每域 5 题，最多取前 128 个 token', 17, MUTED)
    figure.line(28, 89, 1012, 89)
    figure.text(29, 122, '差值（百分点）', 16, MUTED, 600)
    figure.text(29, 197, '正式稿更高', 16, INDIGO, 700)
    figure.text(29, 321, '通俗稿更高', 16, RED, 700)

    def pos(v):
        return round(253 - 4.9*v, 2)

    for j, d in enumerate(DOMAINS):
        start = 174 + j*438
        figure.text(start+194, 119, d, 19, INK, 700, 'middle')
        for v in (-20, -10, 0, 10, 20):
            figure.line(start, pos(v), start+386, pos(v), AXIS if v == 0 else RULE,
                        1.5 if v == 0 else 1)
            if j == 0:
                figure.text(start-14, pos(v)+6, str(v).replace('-', '−'), 16, MUTED, 400, 'end')
        points = []
        for i, t in enumerate(terms):
            v = vals[d, 'mage', t]
            x, y = start+56+i*137, pos(v)
            if points:
                px, py, pv = points[-1]
                if pv*v < 0:
                    mid = round(px+(x-px)*pv/(pv-v), 2)
                    figure.line(px, py, mid, pos(0), ORANGE if pv<0 else BLUE, 3.5)
                    figure.line(mid, pos(0), x, y, ORANGE if v<0 else BLUE, 3.5)
                else:
                    figure.line(px, py, x, y, ORANGE if v<0 else BLUE, 3.5)
            points.append((x, y, v))
            figure.text(x, 401, ['第一轮', '第二轮首次稿', '第二轮最终稿'][i], 17, INK, 600, 'middle')
        for x, y, v in points:
            figure.point(x, y, v>0)
            figure.text(x, y+29 if v<0 else y-15, signed(v), 20, INDIGO if v>0 else RED, 700, 'middle')
    figure.save('style.svg')


class Flow(Figure):
    def box(self, x, y, w, title, detail, tone=0):
        bg, fg = [('#F2F5FA', INK), ('#EFEEFF', INDIGO), ('#FFF2E7', '#9B4219')][tone]
        self.items.append(f'<rect x="{x}" y="{y-38}" width="{w}" height="76" rx="10" fill="{bg}"/>')
        self.text(x+w/2, y-5, title, 20, fg, 700, 'middle')
        self.text(x+w/2, y+22, detail, 17, MUTED, 400, 'middle')

    def arrow(self, x, y, end, dest=None):
        dest = y if dest is None else dest
        self.items.append(f'<path d="M{x} {y} H{(x+end)//2} V{dest} H{end-10}" '
                          f'fill="none" stroke="{MUTED}" stroke-width="2"/>'
                          f'<path d="M{end-2} {dest} l-10 -6 v12 Z" fill="{MUTED}"/>')


def flows():
    f = Flow(262, '两项实验分别从 v3 取材', '交叉修订用初稿和审阅记录。Style 直接改写 v3 的初稿和历史修订稿。')
    f.box(28, 155, 184, 'v3 答案与记录', 'ASQA 与 LFRQA')
    for y, i, label, sample, task, change, output, count in [
        (105, 1, '初稿 D 和审阅记录', '每个数据集 40 题', '交叉修订', '换修订模型', '比较两份终稿', '另做空反馈对照'),
        (205, 2, '初稿 D、历史修订稿 M', '每个数据集前 5 题', 'Style 改写', '固定 Qwen，换写法', '比较三种写法', '中性、正式、通俗')]:
        f.arrow(212, 155, 270, y)
        f.box(270, y, 246, label, sample)
        f.arrow(516, y, 562)
        f.box(562, y, 210, task, change, i)
        f.arrow(772, y, 818)
        f.box(818, y, 194, output, count, i)
    f.save('routes.svg')

    path = ROOT / '../experiments/cross/rest35/results/metrics.json'
    cells = json.loads(path.read_text(encoding='utf8'))['detectors']['desklib']['domains']['ASQA']['cells']
    a, b, c, d = [100*cells[k]['auroc']['estimate'] for k in ('Q>Q','Q>DS','DS>Q','DS>DS')]
    f = Flow(359, '同一行换修订模型，同一列换初稿和审阅来源',
             'ASQA 后 35 题，Desklib。两行的差值平均衡量修订模型的影响，两列的差值平均衡量来源的影响。')
    f.text(1010, 40, 'ASQA 后 35 题   /   Desklib', 17, MUTED, 400, 'end')
    for x, label in [(134, '初稿和审阅来源'), (395, 'Qwen 修订'), (628, 'DeepSeek 修订'), (888, '横向比较')]:
        f.text(x, 85, label, 18, INK, 700, 'middle')
    for y, name, u, v in [(139, 'Qwen', a, b), (233, 'DeepSeek', c, d)]:
        f.box(28, y, 212, name, '同一份初稿和意见')
        f.arrow(240, y, 292)
        f.box(292, y, 206, f'{u:.2f}%', 'AUROC', 1)
        f.text(512, y+7, '−', 23, INDIGO, 700, 'middle')
        f.box(525, y, 206, f'{v:.2f}%', 'AUROC', 1)
        f.arrow(731, y, 764)
        f.box(764, y, 248, signed(u-v)+' 个百分点', '换修订模型', 1)
    f.text(134, 318, '纵向比较 · 换来源', 18, '#9B4219', 700, 'middle')
    for x, val in [(395, a-c), (628, b-d)]:
        f.text(x, 318, signed(val)+' 个百分点', 19, '#9B4219', 700, 'middle')
    f.text(888, 318, '差值按未舍入数据计算', 16, MUTED, 400, 'middle')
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

    f = Flow(346, '两轮都从原文改写，第二轮多了一次检查和纠偏', '每轮由 Qwen 独立写三种版本。第二轮沿用 151 份首次稿，另外 89 份各改一次。')
    f.box(28, 178, 196, '80 个原文任务', '每份由 Qwen 写三稿')
    f.arrow(224, 178, 282, 103)
    f.arrow(224, 178, 282, 238)
    f.box(282, 103, 210, '第一轮 · 基础提示', '中性、正式、通俗')
    f.box(282, 238, 210, '第二轮 · 收紧规则', '检查 240 份首次稿', 2)
    f.arrow(492, 103, 820)
    f.box(820, 103, 192, '第一轮 240 份', '直接保留')
    for y, n, action in [(191, '151 份未触发', '沿用首次稿'), (285, '89 份触发检查', '再改一次')]:
        f.arrow(492, 238, 558, y)
        f.box(558, y, 196, n, action, 2)
        f.arrow(754, y, 820, 238)
    f.box(820, 238, 192, '第二轮 240 份', '全部保留', 2)
    f.save('style-flow.svg')


if __name__ == '__main__':
    flows()
    cross()
    style()
