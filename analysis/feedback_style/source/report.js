"use strict";
const $=id=>document.getElementById(id),data=JSON.parse($('data').textContent);
const N=data.names,names=Object.keys(N),ds=['ASQA','LFRQA'],stages=['old','first','final'];
const label={Q:'Qwen',DS:'DeepSeek',neutral:'中性',formal:'正式',plain:'通俗',old:'Style 1',first:'Style 2 首次',final:'Style 2 最终',with:'保留建议',empty:'清空建议'};
const reason={above_maximum:'过长',below_minimum:'过短',format:'格式',numbers:'数字',quantities:'数量或单位',scope:'条件或否定',modality:'语气',literals:'代码或链接',unchanged_wording:'用词未变',neutral_edit_budget:'编辑超限',neutral_sentences:'句数变化',incomplete:'截断'};
const presets={empty:{active:'有建议 · 保留减清空',active_Q:'有建议 · Qwen 修订时保留减清空',active_DS:'有建议 · DeepSeek 修订时保留减清空',active_interaction:'有建议 · Q 与 DS 的反馈差之差',source_Q:'Q 原稿有建议 · 保留减清空',source_DS:'DS 原稿有建议 · 保留减清空',all:'全部 · 保留减清空',all_R_with:'全部 · 原审阅下 Q 减 DS',all_R_empty:'全部 · 清空后 Q 减 DS',all_interaction:'全部 · 两种修订差之差'},style:{}};
for(const [k,str] of Object.entries({formal_plain:'正式减通俗',neutral_original:'中性减原文',formal_neutral:'正式减中性',plain_neutral:'通俗减中性'}))
for(const [s,t] of Object.entries({final:'最终稿',first:'首次',old:'原版','final-old':'最终减原版','first-old':'首次减原版','final-first':'最终减首次'}))presets.style[s+'_'+k]=str+' · '+t;
let route,dom='ASQA',det='desklib',metric='auroc',sty=false,report,cases,filtered;
const txt=(id,s)=>$(id).textContent=s,html=(id,s)=>$(id).innerHTML=s;
const press=(id,b)=>$(id).setAttribute('aria-pressed',String(b));
const set=(id,m)=>$(id).replaceChildren(...Object.entries(m).map(([k,v])=>new Option(v,k)));
const fmt=x=>Math.abs(x)<1e-10?'0':(x<0?'−':'+')+(Math.round((Math.abs(x)*100+1e-9)*100)/100).toFixed(2);
const ci=q=>'['+q.map(fmt).join(', ')+']',point=x=>fmt(x.estimate)+' '+ci(x.ci95),pct=x=>(x*100).toFixed(1)+'%';
const table=(header,rows)=>'<table><thead><tr>'+header.map(v=>'<th>'+v+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
const cell=(d,n)=>(sty?report.domains[d]:report.domains[d].detectors)[n];
const eff=(d,n,k=$('effect').value,m=metric)=>cell(d,n).results[k][m];
const all=f=>ds.flatMap(d=>names.map(n=>f(d,n)));
function start(r){
 route=r;sty=r==='style';report=data[r];cases=report.cases;metric='auroc';det='desklib';dom='ASQA';
 press('feedback',!sty);press('style',sty);
 txt('title',sty?'能否改变语体，又保留原文的篇幅？':'删去审阅意见，检测结果会怎样变？');
 txt('sub',sty?'从相同的 80 个原文任务出发，比较 Style 1、Style 2 首次改写和纠偏后的最终稿。每域 5 题，重复版本共用同一道题。':'固定原题、初稿、词数报告与修订模型。只有通过校验的内容建议被移除。两域各 40 道题，合计 58 道题有过建议。');
 const q=report.quality,u=report.usage;
 const cards=sty?[['Style 1 三稿均合规',q.old.triples+' / 80'],['Style 2 首次均合规',q.first.triples+' / 80'],['Style 2 最终均合规',q.final.triples+' / 80'],['触发一次纠偏',u.n-240+' / 240']]:
 [['原始初稿',320],['有建议的初稿',123],['新生成终稿',u.n],['直接复用终稿',394]];
 html('cards',cards.map(([k,v])=>'<div class="box"><small>'+k+'</small><strong>'+v+'</strong></div>').join(''));
 if(sty){
 const rows=stages.flatMap(s=>['neutral','formal','plain'].map(v=>{let x=q[s][v];return [label[s]+' · '+label[v],x.words_ok+' / 80',x.above,x.excess,x.failed,pct(x.edit),x.words.toFixed(1),x.mean_sentence.toFixed(1),x.mean_word.toFixed(2),x.truncated]}));
 const flags=Object.entries(q.transitions).flatMap(([v,t])=>Object.entries(t).map(([k,x])=>[label[v],reason[k]||k,x.cleared+x.kept,x.cleared,x.kept,x.introduced]));
 html('intro','<h3>同一份原文的三种语体，能否都控制在 ±10% 内？</h3><p>最终相对旧版，三稿同时满足篇幅要求的比例变化为 '+point(q.intervals["final-old"])+' 个百分点。纠偏后仍触发任一规则的有 '+['neutral','formal','plain'].reduce((n,v)=>n+q.final[v].failed,0)+' 份，全部保留。</p><div class="scroll">'+table(['阶段与分支','篇幅合规','过长','超出总词数','触发规则','词编辑率','平均词数','句长','词长','超 128 tokens'],rows)+'</div><div class="sub">超出总词数为各稿高于上限的词数之和。三阶段都用新版规则检查。自动标记提供核读线索。</div><details><summary>纠偏解决了哪些问题，又引入了哪些问题？</summary><div class="scroll">'+table(['分支','规则','首次触发','解除','持续','新增'],flags)+'</div></details>');
 }else{
 const rows=Object.entries(q).map(([k,v])=>[k,v.n,v.with_words.toFixed(1),v.empty_words.toFixed(1),pct(v.edit),v.equal,v.flags.numbers||0]);
 html('intro','<h3>有内容建议的 123 份初稿</h3><p>ASQA 有 54 份，来自 24 题。LFRQA 有 69 份，来自 34 题。每份由两个模型分别修订。其余 197 份原本没有建议，清空前后的请求和稿件完全一致。</p><div class="scroll">'+table(['数据集 / 修订模型','配对数','保留时词数','清空后词数','两稿编辑率','逐字相同','数字变化'],rows)+'</div><p class="sub">Q 为 Qwen，DS 为 DeepSeek。比较同一修订模型的两份终稿，按初稿等权。数字变化仅代表字面差异。</p>');
 }
 $('window').hidden=!sty;
 if(sty)html('prefix',table(['域','检测器','旧版 128','旧版 64','最终 128','最终 64','变化之差 [95%]'],all((d,n)=>{const w=data.window[d][n];return [d,N[n],...['old128','old64','final128','final64'].map(k=>fmt(w[k].estimate)),point(w.difference)]})));
 set('effect',presets[r]);set('version',sty?{neutral:'中性',formal:'正式',plain:'通俗'}:{Q:'Qwen 修订',DS:'DeepSeek 修订'});
 set('filter',sty?{all:'全部改写',notes:'固定样例',fix:'触发纠偏',fail:'最终仍有标记',pass:'纠偏后全部通过'}:{active:'有内容建议',notes:'固定样例',all:'全部初稿',reuse:'原本无建议',flip:'检出判定改变'});
 $('short').checked=false;$('mark').checked=true;$('det').value=det;draw();choose();
}
function draw(){
 press('auc',metric==='auroc');press('fn',metric==='fnr');
 const terms=all((d,n)=>eff(d,n)),a=terms.filter(v=>v.ci95[0]>1e-10).length,b=terms.filter(v=>v.ci95[1]<-1e-10).length;
 const bound=Math.max(5,Math.ceil(Math.max(...terms.flatMap(v=>v.ci95.map(Math.abs)))*20)*5);
 const pos=x=>50+5000*x/bound;
 let lead='12 组里，'+a+' 个逐项区间高于零，'+b+' 个低于零，'+(12-a-b)+' 个含零。';
 if(terms[0].simultaneous95)lead+='同时考虑 12 组后，'+terms.filter(v=>v.simultaneous95[0]*v.simultaneous95[1]>0).length+' 个区间不含零。';
 txt('headline',lead);txt('guide',metric==='auroc'?'正值表示左侧版本的机器文本更常排在人答前。':'正值表示左侧版本的漏检率更高。沿用分域冻结阈值，每域有 100 份测试人答。');
 html('forest',ds.map(d=>'<div><h3>'+d+'</h3><div class="axis"><span>检测器</span><div><span>−'+bound+'</span><span>0</span><span>+'+bound+'</span></div><span>差值与区间</span></div>'+names.map(n=>{
 let z=eff(d,n),[l,h]=z.ci95,c=l>1e-10?'var(--teal)':h< -1e-10?'var(--clay)':'#657b90';
 return '<button class="line" data-d="'+d+'" data-n="'+n+'" aria-current="'+(dom===d&&det===n)+'"><b>'+N[n]+'</b><span class="bar" style="--c:'+c+'"><i style="left:'+pos(l)+'%;width:'+(pos(h)-pos(l))+'%"></i><em style="left:'+pos(z.estimate)+'%"></em></span><span>'+fmt(z.estimate)+'<small>'+ci(z.ci95)+'</small></span></button>'
 }).join('')+'</div>').join(''));
 document.querySelectorAll('.line').forEach(e=>e.onclick=()=>{dom=e.dataset.d;det=e.dataset.n;$('det').value=det;document.querySelectorAll('.line').forEach(b=>b.setAttribute('aria-current',String(e===b)));detail();choose(true);if(innerWidth<=1080)$('which').scrollIntoView()});
 html('more',table(['检测器',...ds.map(d=>d+' · '+metric.toUpperCase())],names.map(n=>[N[n],...ds.map(d=>point(eff(d,n)))])));
 detail();
}
function detail(){
 const x=cell(dom,det),z=eff(dom,det),measure=metric.toUpperCase();
 const info=sty?['原版','首次','最终','最终减原版','最终减首次']:['有建议 · 保留减清空','全部 · 保留减清空','保留时 Q 减 DS','清空后 Q 减 DS'];
 const keys=sty?['old','first','final','final-old','final-first'].map(s=>s+'_formal_plain'):['active','all','all_R_with','all_R_empty'];
 const title=sty?'正式减通俗':'反馈与修订差';
 const tbl=table([title,'ΔAUROC [95%]','ΔFNR [95%]'],keys.map((k,i)=>[info[i],...['auroc','fnr'].map(m=>point(eff(dom,det,k,m)))]));
 const counts=table([sty?'正式 / 通俗':'保留 / 清空','对数','左漏检','右漏检','只漏左','只漏右'],Object.entries(x.misses).map(([k,v])=>[label[k],v.n,v.left,v.right,v.only_left,v.only_right]));
 html('which','<h3>'+dom+' · '+N[det]+'　'+measure+' '+point(z)+'</h3>'+(z.simultaneous95?'<p>同时 95% 区间 '+ci(z.simultaneous95)+'</p>':'')+'<div class="grid"><div class="scroll">'+tbl+'</div><div class="scroll">'+counts+'</div></div><p class="sub">冻结阈值 '+x.threshold.toPrecision(8)+'，人答误报率 '+x.fpr+'%。'+(sty?'每个阶段的漏检数比较正式稿与通俗稿。':'漏检数只统计有内容建议的初稿。Q 减 DS 的修订差使用全样本。')+' <a href="#reader">核对文字与判定 ↓</a></p>')
}
function choose(jump=false){
 const v=$('version').value,f=$('filter').value,prev=$('case').value;
 filtered=cases.filter(c=>{
 const b=c.versions[v];
 if(f==='notes')return !!data.notes[route][c.uid];
 if(sty)return f==='all'||(f==='fix'&&b.first.reasons.length)||(f==='fail'&&b.final.reasons.length)||(f==='pass'&&b.first.reasons.length&&!b.final.reasons.length);
 if(f==='flip'){const cut=cell(c.domain,det).threshold;return (b.with.scores[det]>cut)!==(b.empty.scores[det]>cut)}
 return f==='all'||(f==='active'?c.issues.length:!c.issues.length);
 });
 set('case',Object.fromEntries(filtered.map((c,i)=>[c.uid,(i+1)+'/'+filtered.length+' · '+c.uid+' · '+c.question.slice(0,48)])));
 const old=filtered.find(c=>c.uid===prev);
 if(jump||!old)$('case').value=(filtered.find(c=>c.domain===dom)||filtered[0])?.uid||'';
 else $('case').value=old.uid;
 read()
}
function markWords(p,source,text){
 const a=source.split(/\s+/).filter(Boolean),b=text.split(/\s+/).filter(Boolean);
 const grid=Array.from({length:a.length+1},()=>new Uint16Array(b.length+1));
 for(let i=a.length-1;i>=0;i--)for(let j=b.length-1;j>=0;j--)grid[i][j]=a[i]===b[j]?1+grid[i+1][j+1]:Math.max(grid[i+1][j],grid[i][j+1]);
 const keep=new Set();
 for(let i=0,j=0;i<a.length&&j<b.length;){if(a[i]===b[j]){keep.add(j);i++;j++}else if(grid[i+1][j]>=grid[i][j+1])i++;else j++}
 let i=0;
 for(const word of text.split(/(\s+)/)){if(!word||/^\s+$/.test(word)||keep.has(i++))p.append(word);else{const m=document.createElement('mark');m.textContent=word;p.append(m)}}
}
function read(){
 const c=filtered.find(x=>x.uid===$('case').value),v=$('version').value;
 for(const k of ['question','where','issues','original','texts','note'])txt(k,'');
 $('prev').disabled=$('next').disabled=!c;$('mark').disabled=$('short').checked;
 if(!c){txt('question','当前筛选没有符合条件的稿件。');return}
 const d=c.domain,x=cell(d,det),block=c.versions[v];
 txt('question',c.question);txt('where',c.uid+'　'+N[det]+' · 阈值 '+x.threshold.toPrecision(8)+' · '+label[v]+(sty?'改写':'修订'));
 if(sty){const b=block.first.limits;txt('issues','目标 '+b.target_words+' 词，范围 '+b.min_words+'–'+b.max_words+' 词。'+(v==='neutral'?'最多 '+b.neutral_edit_budget+' 次词级编辑。':'')+(block.first.reasons.length?'首次触发纠偏，下方保留两稿。':'首次通过，最终稿沿用首次输出。'))}
 else txt('issues',c.issues.length?c.issues.map(x=>'「'+x.quote+'」 → '+x.suggestion).join('\n'):'没有内容建议。两种条件共用同一份终稿。');
 const make=(z,title,container,src=false)=>{
 const el=document.createElement('article'),h=document.createElement('h3'),t=document.createElement('small'),p=document.createElement('p');
 h.textContent=title+' · '+(z.scores[det]>x.threshold?'检出':'漏检');
 t.textContent='有向分数 '+z.scores[det].toPrecision(7)+' · '+z.words+' 词'+(z.view!==z.text?' · 已截取':'')+(z.finish!=='stop'?' · 输出触顶':'')+(z.edits===undefined?'':' · 编辑 '+z.edits+' 次');
 el.append(h,t,p);
 if(src||!$('mark').checked||$('short').checked)p.textContent=$('short').checked?z.view:z.text;
 else markWords(p,c.original.text,z.text);
 for(const tag of z.reasons||[]){const span=document.createElement('span');span.className='tag';span.textContent=reason[tag]||tag;el.append(span)}
 if(z.changes&&Object.keys(z.changes).length){const det=document.createElement('details'),s=document.createElement('summary');s.textContent='查看字面变化';det.append(s);for(const [k,obj] of Object.entries(z.changes)){const w=document.createElement('div');w.style.overflowWrap='anywhere';w.textContent=(reason[k]||k)+'　'+(obj.expected.join(', ')||'∅')+' → '+(obj.observed.join(', ')||'∅');det.append(w)}el.append(det)}
 $(container).append(el)
 };
 make(c.original,'原文','original',true);
 $('texts').classList.toggle('triple',sty);
 for(const k of (sty?stages:['with','empty']))make(block[k],label[k],'texts');
 txt('note',data.notes[route][c.uid]?'核读记录　'+data.notes[route][c.uid]:'')
}
set('det',N);
$('feedback').onclick=()=>start('empty');$('style').onclick=()=>start('style');
$('auc').onclick=()=>{metric='auroc';draw()};$('fn').onclick=()=>{metric='fnr';draw()};
$('effect').onchange=draw;
$('case').onchange=()=>{read();if($('case').value){dom=$('case').value.split('/')[0];draw()}};
$('det').onchange=()=>{det=$('det').value;draw();choose()};
for(const k of ['filter','version'])$(k).onchange=()=>choose();
for(const k of ['mark','short'])$(k).onchange=read;
for(const [key,step] of [['prev',-1],['next',1]])$(key).onclick=()=>{const s=$('case');s.selectedIndex=(s.selectedIndex+step+filtered.length)%filtered.length;s.onchange()};
function openRoute(){start(location.hash==='#style'||location.search.includes('style')?'style':'empty')}
window.addEventListener('hashchange',()=>{if(['#style','#feedback'].includes(location.hash))openRoute()});
openRoute();
