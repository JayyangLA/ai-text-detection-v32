// Optional local Chrome smoke test. Run from v32 with Playwright installed.
const {chromium}=require('playwright');
const {pathToFileURL}=require('url');
const path=require('path'),check=require('node:assert/strict');
(async()=>{
const browser=await chromium.launch({executablePath:process.env.CHROME_PATH||undefined,headless:true,
 args:['--disable-background-networking','--disable-sync','--no-first-run']});
try{
 const p=await browser.newPage({viewport:{width:1280,height:960}});
 p.setDefaultTimeout(5000);
 const errors=[];
 p.on('pageerror',e=>{errors.push(e.message);console.error(e.message)});
 await p.route(/^https?:/,r=>r.abort());
 const home=path.resolve(__dirname,"../deliverables/INDEX.html");
 await p.goto(pathToFileURL(home).href+'#style');
 check.equal(await p.getAttribute('#style','aria-pressed'),'true');
 await p.goto(pathToFileURL(home).href+'#feedback');
 await p.waitForSelector('#feedback[aria-pressed="true"]');
 await p.goto(pathToFileURL(home).href);
 const snap=async id=>{if(process.env.V32_CAPTURE)await p.screenshot({path:path.resolve("local","feedback-"+id+".png")})};
 await snap("empty");
 for(const tab of ['feedback','style']){
   await p.click('#'+tab);
   const stats=await p.evaluate(()=>{
     let n=0,comparisons=0,matcher=0;
     for(const m of ["auroc","fnr"])for(const k in presets[route]){
        metric=m;$('effect').value=k;draw();
        const buttons=document.querySelectorAll('.line');
        if(buttons.length!==12||/NaN|undefined/.test($('analysis').textContent))throw Error("incomplete contrast");
        for(const b of buttons){
          b.click();if(!$('which').textContent.includes(N[b.dataset.n]))throw Error("wrong detail");
          comparisons++
        }
     }
     const expected=sty?8:6;
     for(const v of [...$('version').options].map(o=>o.value)){
       $('version').value=v;
       for(const o of $('filter').options){
         $('filter').value=o.value;choose();
         if(o.value==='notes'&&filtered.length!==expected)throw Error('bad notes');
         if(o.value==='notes')for(const c of filtered){
           $('case').value=c.uid;read();
           if(!$('note').textContent.includes(data.notes[route][c.uid]))throw Error('missing note');
           matcher++
         }
       }
       $('filter').value='all';choose();
       for(const c of cases){
         $('case').value=c.uid;
         for(const short of [true,false]){
           $('short').checked=short;
           det=names[n%6];$('det').value=det;read();
           const nodes=[...document.querySelectorAll('#reader article p')];
           const records=[c.original,...(sty?stages:['with','empty']).map(k=>c.versions[v][k])];
           const labels=[...document.querySelectorAll('#reader article h3')];
           if(nodes.length!==records.length)throw Error('wrong text count');
           for(let i=0;i<nodes.length;i++){
             const key=short?'view':'text';
             if(nodes[i].textContent!==records[i][key])throw Error('alignment changed original');
             const pred=records[i].scores[det]>cell(c.domain,det).threshold;
             if(labels[i].textContent.endsWith('检出')!==pred)throw Error('bad label');
           }
           n++;
         }
       }
     }
     return {comparisons,n,matcher}
   });
   console.log(tab,stats);
   check.equal(stats.n,tab==='feedback'?1280:480);
   await p.click('#'+tab);await p.evaluate(()=>scrollTo(0,0));
   await snap(tab);
   await p.selectOption('#filter','notes');
   await p.evaluate(()=>$('reader').scrollIntoView());
   await snap(tab+'-reader');
   await p.click('#next'); await p.click('#prev');
   await p.evaluate(()=>scrollTo(0,0));
   for(const width of [320,375,390,620,640,820,1081,1280,1536]){
     await p.setViewportSize({width,height:900});
     check.equal(await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0,'overflow '+width);
     if(width===390)await snap(tab+'-mobile');
   }
   await p.setViewportSize({width:1280,height:960});
 }
 check.equal(errors.length,0);
 console.log('PASS')
}finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
