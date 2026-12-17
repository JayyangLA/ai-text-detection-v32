"""Matched D-baseline comparisons on the Style pilot. Offline, no generation."""
import csv
import json
import sys
from pathlib import Path
from runpy import run_path
from statistics import median, mean

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'analysis/deliverables'
COLS = ['生成模型', 'R 检索', 'M 审阅修订', 'S 规划', '中性', '正式', '通俗']
VAR = ['neutral', 'formal', 'plain']


def load(path):
    return json.loads((ROOT / path).read_text(encoding='utf8'))


def lines(name):
    return [json.loads(x) for x in (ROOT / f'reference/{name}.jsonl').read_text(encoding='utf8').splitlines()]


STAGES = {'old': 'style/n05', 'first': 'style_v2/n05/first', 'final': 'style_v2/n05/final'}


def compute(stage='final'):
    base, people = lines('answers'), lines('humans')
    styles = load(f'experiments/{STAGES[stage]}/results/scored.json')
    assert len(styles) == 240
    with (ROOT / 'analysis/feedback_style/results/style.csv').open(encoding='utf-8-sig') as f:
        checks = {(r['domain'], r['detector'], r['effect']): float(r['pp'])
                  for r in csv.DictReader(f) if r['metric'] == 'auroc'}
    rows = []
    for domain in ['ASQA', 'LFRQA']:
        tasks = [r for r in styles if r['domain'] == domain]
        ids = sorted({r['task_id'] for r in tasks})
        models = sorted({r['model'] for r in tasks}, reverse=True)
        assert len(ids) == 5 and [m.split('-')[0][:1] for m in models] == ['q', 'd']
        def key(r):
            return r['model'], r['task_id'], r['seed']
        originals = {(*key(r), r['condition']): r for r in base
                     if r['domain'] == domain and r['task_id'] in ids}
        rewrites = {(*key(r), r['source'], r['variant']): r for r in tasks}
        assert len(originals) == 80 and len(rewrites) == 120
        for k, r in rewrites.items():
            assert r['source_sha256'] == originals[k[:-1]]['text_sha256']
        assert all(r['target_model'] == models[0] for r in tasks)
        revisions = []
        for path in ('cross/n05', 'empty/n40'):
            records = [r for r in load(f'experiments/{path}/results/scored.json')
                       if r['domain'] == domain and r['task_id'] in ids and r['variant'] == 'Q']
            by_key = {key(r): r for r in records}
            assert len(records) == len(by_key) == 20
            for k,r in by_key.items():
                assert r['source'] == 'D' and r['target_model'] == models[0]
                assert r['source_sha256'] == originals[*k,'D']['text_sha256']
            revisions.append(by_key)
        for det in load('reference/detectors.json')['detectors']:
            n, sign = det['id'], det['sign']
            humans = [r for r in people if r['domain'] == domain and r['split'] == 'test']
            assert len(humans) == 100
            def auc(r, h):
                delta = sign * (r['scores'][n] - h['scores'][n])
                return 1 if delta > 0 else 0.5 if delta == 0 else 0
            for v in VAR:
                score = 100*mean(auc(r,h) for r in tasks if r['variant'] == v for h in humans)
                assert abs(score-checks[domain,n,stage+'_'+v]) < 1e-8
            for omit in ([None, *ids] if stage == 'final' else [None]):
                hs = [h for h in humans if omit is None or h['task_id'] != omit]
                by_model = []
                for m in models:
                    keys = [(m,q,s) for q in ids if q != omit for s in (1729,2718)]
                    def rate(batch):
                        return 100*mean(auc(r,h) for r in batch for h in hs)
                    d = rate([originals[*k,'D'] for k in keys])
                    diffs = [rate([originals[*k,c] for k in keys])-d for c in 'RMS']
                    diffs += [rate([rewrites[*k,'D',v] for k in keys])-d for v in VAR]
                    diffs += [rate([rev[k] for k in keys])-d for rev in revisions]
                    by_model.append([d,*diffs])
                q, ds = by_model
                sizes = [abs(q[0]-ds[0])] + [(abs(a)+abs(b))/2 for a,b in zip(q[1:],ds[1:])]
                rows.append((domain,det['display_name'],omit,sizes,q,ds))
    return rows


def fmt(x):
    from decimal import Decimal, ROUND_HALF_UP
    return str(Decimal(str(round(x, 9))).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)).replace('-', '−')


def summary(rows):
    return [median(r[3][i] for r in rows) for i in range(len(COLS))]


def publish(rows):
    main = [r for r in rows if r[2] is None]
    assert len(main) == 12
    groups = [('全部 12 组', main)] + [(d, [r for r in main if r[0] == d]) for d in ('ASQA', 'LFRQA')]
    values = [(title, summary(group)) for title, group in groups]
    for title, vals in values:
        print(title, *map(fmt, vals))
    renderer = run_path(str(Path(__file__).with_name('readme_figures.py')))
    svg = renderer['module_comparison_figure'](COLS, values, fmt)
    md = ['# 同题比较 · 生成模型、R、M、S 和三种 Style 改写', '',
          '[返回 README](../../README.md) · [离线计算脚本](../source/style_comparison.py)', '',
          '每个数据集取 Style 的 5 题，两个种子，每个来源模型每种条件 10 份答案。每个检测器使用本域同一批 100 份人类测试答案，检测输入最多 128 个 GPT-2 token。仅使用第二轮 D 改写，三种写法各 40 份，共 120 份。', '',
          '## 每组的变化幅度（AUROC 百分点）', '',
          '生成模型列取两种 D 的 AUROC 差的绝对值。其余各列先对每个来源模型计算相对自身 D 的差值，再将两个绝对值等权平均。各列使用未舍入结果取中位数。', '']
    def table(header, data):
        md.extend(['| '+' | '.join(header)+' |','| --- |'+' ---: |'*(len(header)-1)])
        for title,values in data:
            md.append('| '+title+' | '+' | '.join(map(fmt,values))+' |')
        md.append('')
    table(['数据集与检测器',*COLS],[(d+' · '+n,v[:7]) for d,n,_,v,*_ in main]+[(t+' 中位数',summary(g)) for t,g in groups])
    md.extend(['## 按初稿来源查看方向','',
               'D 列是直接写作的 AUROC（%）。其余列为该条件减 D（百分点），正值表示更容易区分。Style 统一由 Qwen 执笔，DeepSeek 原文的改写还涉及执笔模型变化。',''])
    for j,name in [(4,'Qwen'),(5,'DeepSeek')]:
        md.extend(['### '+name+' 初稿',''])
        table(['数据集与检测器','D',*COLS[1:]],[(r[0]+' · '+r[1],r[j][:7]) for r in main])
    md.extend(['## 从第一轮到第二轮，检测结果怎么变？', '',
               '这里只取 D 初稿。每个阶段分别与最初的 D 比，数字为 12 组变化幅度的中位数。第二轮重新读取 D，只有触发检查的首次稿才会进入纠偏。', ''])
    stages = [('第一轮',compute('old')), ('第二轮首次稿',compute('first')), ('第二轮最终稿', main)]
    assert all([r[:2] for r in group] == [r[:2] for r in main] for _,group in stages)
    table(['改写阶段',*COLS[4:]], [(label,summary(group)[4:]) for label,group in stages])
    md.extend(['## 只看用于模块比较的 40 份 D 初稿', '',
               '按原文词数上下浮动 10%，三稿都在范围内才算该组合规。下表不含 M 原文。','',
               '| 阶段 | 三稿均合规 | 通俗稿超长 |','| --- | ---: | ---: |'])
    for key, (stage, _) in zip(STAGES, stages):
        outputs = load(f'experiments/{STAGES[key]}/results/scored.json')
        source = {r['text_sha256']: len(r['text'].split()) for r in lines('answers')}
        groups_d = {}
        for row in outputs:
            if row['source'] != 'D':
                continue
            task = tuple(row[k] for k in ('domain', 'model','task_id','seed'))
            n = source[row['source_sha256']]
            groups_d.setdefault(task,{})[row['variant']] = (len(row['text'].split())-n)*10/n
        assert len(groups_d)==40 and all(set(g)==set(VAR) for g in groups_d.values())
        ok = sum(all(abs(v)<=1 for v in g.values()) for g in groups_d.values())
        over = sum(g['plain']>1 for g in groups_d.values())
        md.append(f'| {stage} | {ok}/40 | {over}/40 |')
    md.extend(['','## 固定最后一步由 Qwen 执笔', '',
               '同一份 D 分别交给 Qwen 按原审阅结果修订、清空建议后修订或三种风格改写。下表仍以 D 为基准，按 12 组取中位数。常规修订沿用实际建议，有些原文本来就没有建议。', '',
               'M 是 v3 由初稿模型自行修订的历史答案。Qwen 修订列取自 v32 前 5 题交叉实验，两者使用的终稿不同。仅看 Qwen 原文时，写作与改写模型始终相同。', ''])
    cols = [1,2,3,7,8,4,5,6]
    labels = [*COLS[1:4], 'Qwen 修订', 'Qwen 空反馈修订', *COLS[4:]]
    table(['初稿来源', *labels], [(label,[median(abs(r[idx][i]) for r in main) for i in cols])
        for label,idx in [('Qwen',4),('DeepSeek',5),('两来源等权',3)]])
    md.extend(['## 同一组内，Style 的变化幅度有多少次更大？', '',
               '逐组比较两个来源的平均绝对变化，严格大于才计入，分母均为 12。两种方法的中位数之差与逐组比较回答不同问题。', ''])
    md.extend(['| 改写 | ' + ' | '.join(labels[:5]) + ' |', '| --- |' + ' ---: |'*5])
    for j,name in enumerate(COLS[4:],4):
        wins = [sum(round(r[3][j]-r[3][i],8)>0 for r in main) for i in cols[:5]]
        md.append('| '+name+' | '+' | '.join(f'{v}/12' for v in wins)+' |')
    md.extend(['## 每次去掉一道题','',
               '按题号排序编号。每次从对应数据集中移除该题的所有生成版本及匹配的人答（如有），另一数据集保持完整。重算 12 组中位数。此处检验对个别题目的敏感性，不提供显著性检验。',''])
    tests=[]
    for d,_ in groups[1:]:
        for index,omit in enumerate(sorted({r[2] for r in rows if r[0]==d and r[2]}),1):
            sample=[r for r in rows if r[2]==(omit if r[0]==d else None)]
            assert len(sample)==12
            tests.append((f'{d} · {index}',summary(sample)))
    table(['去掉的题',*COLS],tests)
    print('Plain > model', sum(v[-1]>v[0] for _,v in tests), 'of',len(tests))
    for filename,body in [('style-comparison.svg',svg),('STYLE_COMPARISON_ZH.md',md)]:
        path=OUT/filename
        content='\n'.join(body).rstrip()+'\n'
        if '--check' in sys.argv:
            if path.read_text(encoding='utf8') != content:
                raise ValueError(filename)
        else:
            path.write_text(content,encoding='utf8',newline='\n')


if __name__ == '__main__':
    publish(compute())
