"""Build the README figures from local estimates. Run with --check for a read-only audit."""

import csv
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
    figure = Figure(426, 'Style 2 首次改写后，MAGE 的 AUROC 差值由负转正',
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
            figure.text(x, 401, ['Style 1','Style 2 首次','Style 2 最终'][i], 17, INK, 600, 'middle')
        for x, y, v in points:
            figure.point(x, y, v>0)
            figure.text(x, y+29 if v<0 else y-15, signed(v), 20, INDIGO if v>0 else RED, 700, 'middle')
    figure.save('style.svg')


if __name__ == '__main__':
    cross()
    style()
