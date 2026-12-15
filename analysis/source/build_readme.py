"""Render the repository README locally. Requires markdown-it-py 4.2."""
import re
import sys
from pathlib import Path

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / 'analysis/deliverables/README.html'
CSS = """
summary{cursor:pointer;color:#135f5b;font-weight:650;padding:.65em 0}
details{border-top:1px solid #cedcd9}
details[open]{padding-bottom:1em}
*{box-sizing:border-box}
html{scroll-padding-top:68px}
body{margin:0;background:#f7f9f8;color:#233f48;font:17px/1.8 system-ui,'Microsoft YaHei',sans-serif;
font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
nav{position:sticky;top:0;background:#103541;z-index:2;color:white}
nav div,main,footer{max-width:1040px;margin:auto;padding:0 32px}
nav div{display:flex;gap:24px;align-items:center;min-height:54px;font-size:15px}
nav a{color:#d7f8ef;text-decoration:none}
nav a:first-child{font:bold 18px Arial;letter-spacing:1px;color:white;margin-right:auto}
nav a:hover{color:white;text-decoration:underline}
main{padding-top:38px;padding-bottom:40px}
a{color:#006b60;text-underline-offset:4px;text-decoration-thickness:1px}
a:hover{color:#a0451b}
strong{color:#133943;font-weight:680}
h1,h2,h3{color:#103541;line-height:1.45;text-wrap:balance;margin:0}
h1{font-size:clamp(28px,4vw,40px);letter-spacing:-.02em}
h1+p{font-size:clamp(18px,2vw,22px);margin:13px 0 6px}
h1+p strong{color:#006b60}
p{margin:13px 0}
h2{border-top:1px solid #b7ccc9;margin:44px 0 18px;padding-top:27px;font-size:clamp(23px,3vw,29px)}
h3{font-size:21px;margin-top:32px;color:#006b60}
li{margin:7px 0}ul,ol{padding-left:1.5em}li::marker{color:#006b60;font-weight:bold}
.scroll{overflow:auto;border:1px solid #d1e0de;border-radius:12px;margin:20px 0;background:white}
table{width:100%;border-collapse:collapse;font-size:16px;line-height:1.65;text-align:left}
th,td{padding:12px 16px;vertical-align:top}
th{background:#e2efeb;white-space:nowrap;color:#123e40}
td{border-top:1px solid #e2ebea}
td:first-child{font-weight:600;color:#174d4a;min-width:8em}
td[style]{white-space:nowrap}
tr:hover td{background:#eff7f5}
.duo{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin:24px 0 15px}
article{background:white;border:1px solid #d3e1de;border-top:4px solid #007567;
border-radius:13px;padding:18px 22px 21px;font-size:16px}
article+article{border-top-color:#ae562c}
article b{display:block;font-size:18px}
article a{font-size:22px}
article+article a,article+article strong{color:#95411b}
article small{display:block;color:#546e76;font-size:15px;margin:4px 0 10px}
article strong{color:#006b60}
.links{font-size:15px;line-height:2.15}
.figure{display:block;margin:24px 0;overflow:auto;border:1px solid #d1e0de;border-radius:14px}
img{display:block;width:100%;min-width:695px}
pre{background:#133641;color:white;border-radius:12px;padding:18px;overflow:auto;font:15px/1.7 Consolas,monospace}
footer{padding-bottom:40px;font-size:15px}
@media(max-width:760px){
  h1{font-size:clamp(21px,6.7vw,28px)}h1 span{display:none}h1 b{display:block}
  body{font-size:16px}nav div,main,footer{padding-left:17px;padding-right:17px}
  nav div{font-size:14px;gap:14px}nav a:first-child{font-size:16px}
  main{padding-top:22px}.duo{grid-template-columns:1fr;gap:12px}
  article{padding:13px 16px}article b{font-size:16px}article a{font-size:19px}
  table{min-width:550px;font-size:15px}th,td{padding:10px 12px}h2{margin-top:30px}h3{font-size:19px}
  .figure:before{content:'左右滑动查看全图';font-size:13px;color:#4f696c;display:block;padding:6px 12px}
}
@media print{nav,footer,.figure:before{display:none}body{background:white;font-size:11pt}
  main{padding:0}h1,h2,h3{break-after:avoid}.scroll,article,.figure,tr{break-inside:avoid}
  .scroll,.figure,pre{overflow:visible}img,table{min-width:0}table,article{font-size:10pt}
  pre{white-space:pre-wrap;color:black}th,td{padding:6px}a{text-decoration:none}}
"""


def build():
    raw = (ROOT / 'README.md').read_text(encoding='utf8')
    body = MarkdownIt('commonmark', {'html': False}).enable('table').render(raw)
    # Allow only the plain disclosure markup used by the README.
    body = re.sub(r'<p>&lt;details&gt;&lt;summary&gt;([^<]+)&lt;/summary&gt;</p>',
                  r'<details><summary>\1</summary>', body)
    body = body.replace('<p>&lt;/details&gt;</p>', '</details>')
    body = body.replace('v32 · 多模型协作与写作风格</h1>',
                        'v32<span> · </span><b>多模型协作与写作风格</b></h1>')
    body = body.replace('<a href="analysis/deliverables/README.html">浏览器阅读版</a>　·　', '')
    body = re.sub(r'(href|src)="(?!#|https?://)', r'\1="../../', body)
    table = re.search(r'<table>.*?</table>', body, re.S).group()
    rows = re.findall(r'<tr>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*</tr>', table)
    if len(rows) != 2 or body.count('<h2>') != 4:
        raise ValueError('Check README section and summary table layout')
    cards = ''.join(f'<article><b>{title}</b><small>{n}</small>{value}</article>'
                    for title, n, value in rows)
    body = body.replace(table, f'<div class="duo">{cards}</div>')
    headings = iter(['baseline', 'cross', 'style', 'methods'])
    body = re.sub('<h2>', lambda m: f'<h2 id="{next(headings)}">', body)
    body = body.replace('<table>', '<div class="scroll" tabindex="0"><table>').replace(
        '</table>', '</table></div>')
    body = body.replace('<p><a href=', '<p class="links"><a href=')
    body = re.sub(r'<p>(<img src="([^"]+)" [^>]*>)</p>', r'<a class="figure" href="\2">\1</a>', body)
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI 文本检测 v32 · 多模型协作与写作风格</title>
<style>{CSS}</style></head><body id="top">
<nav aria-label="目录"><div><a href="#top">v32</a><a href="#baseline">从 v3 出发</a>
<a href="#cross">多模型协作</a><a href="#style">Style</a><a href="#methods">复算</a></div></nav>
<main>{body}</main>
<footer><a href="#top">回到顶部 ↑</a>　·　<a href="../../README.md">Markdown 原文</a></footer>
</body></html>
"""


if __name__ == '__main__':
    result = build()
    if '--check' in sys.argv:
        if OUTPUT.read_text(encoding='utf8') != result:
            raise SystemExit('README.html out of sync')
    else:
        OUTPUT.write_text(result, encoding='utf8', newline='\n')
    print('README.html OK')
