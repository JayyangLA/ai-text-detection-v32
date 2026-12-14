"""Build the offline walkthrough from the reported v32 comparisons."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from readme_figures import DOMAINS, NAMES, ROOT, OUT


def read(p):
    return json.loads((ROOT / p).read_text(encoding='utf8'))


def extract():
    cross = read('cross_40/results/summary.json')
    cells = read('../experiments/cross/rest35/results/metrics.json')['detectors']
    window = read('feedback_style/results/window.json')
    empty = read('feedback_style/results/empty.json')['domains']
    result = {}
    for d in DOMAINS:
        result[d] = {}
        for n, name in NAMES.items():
            def effect(group, k):
                return cross[group]['domains'][d][n]['effects'][k]['auroc']

            def feedback(k):
                return empty[d]['detectors'][n]['results'][k]['auroc']['estimate']

            row = cells[n]['domains'][d]['cells']
            values = [row[k]['auroc']['estimate'] for k in ('Q>Q','Q>DS','DS>Q','DS>DS')]
            a, b, c, e = values
            r = effect('rest', 'reviser_average')
            s = effect('rest', 'source_average')
            if abs((a-b+c-e)/2-r['estimate']) > 1e-10 or abs((a+b-c-e)/2-s['estimate']) > 1e-10:
                raise ValueError(f'Unexpected matrix: {d} {name}')
            if abs(effect('all', 'reviser_average')['estimate']-feedback('all_R_with')) > 1e-10:
                raise ValueError(f'Unmatched full sample: {d} {name}')
            result[d][name] = dict(values=values, ci=r['simultaneous95'],
                pilot=effect('pilot', 'reviser_average')['estimate'],
                keep=feedback('all_R_with'), cleared=feedback('all_R_empty'),
                active=feedback('active'), style=window[d][n])
    return result


if __name__ == '__main__':
    template = Path(__file__).with_suffix('.html').read_text(encoding='utf8')
    page = template.replace('__ESTIMATES__', json.dumps(extract(), separators=(',', ':')))
    target = OUT / 'WALKTHROUGH.html'
    if '--check' in sys.argv:
        if target.read_text(encoding='utf8') != page:
            raise SystemExit('Walkthrough is out of sync')
    else:
        target.write_text(page, encoding='utf8', newline='\n')
    print('Walkthrough OK')
