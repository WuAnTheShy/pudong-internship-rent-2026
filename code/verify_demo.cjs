// Optional browser checks. Set PUDONG_BROWSER to a local Edge/Chromium executable.
const { chromium }=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.PUDONG_BROWSER||undefined,headless:true});
 try{
 const p=await browser.newPage({viewport:{width:1440,height:930}});
 const failed=[], network=[];
 p.on('pageerror',e=>failed.push(e.message));
 await p.route(/^https?:/,r=>{network.push(r.request().url());return r.abort()});
 p.setDefaultTimeout(5000);
 const get=s=>p.locator(s),text=s=>get(s).innerText(),click=s=>get(s).click();
 const nav=async id=>{await click('nav a[href="#'+id+'"]');await get('#'+id).waitFor()};
 const snap=async file=>{if(process.env.DEMO_PREVIEW)await p.screenshot({path:path.join(process.env.DEMO_PREVIEW,file+'.png')})};
 await p.goto(pathToFileURL(path.resolve(__dirname,'../系统演示.html')).href);
 assert.deepEqual(await get('.way .big').allTextContents(),['3','205']);
 assert.match(await text('#count'),/208/);
 await snap('home');
 const res=await p.evaluate(()=>{
 const records=JSON.parse(document.getElementById('data').textContent);
 const test=records.rows.filter(r=>r.split==='测试');
 let maxRent=0,maxProb=0;
 for(const r of test){
  // Reproduce the held-out experiment even for its 18 m² row. The live estimator must reject it.
  const [lo,hi]=records.model.area_range;
  if(r.area_m2<lo||r.area_m2>hi){
    let rejected=false;
    try{evaluateApartment(records.model,r)}catch{rejected=true}
    if(!rejected)throw Error('未拦截超范围的输入');
  }
  const value=evaluateApartment({...records.model,area_range:[Math.min(lo,r.area_m2),Math.max(hi,r.area_m2)]},r);
  maxRent=Math.max(maxRent,Math.abs(r.pred-value.rent));
  maxProb=Math.max(maxProb,Math.abs(r.prob-value.prob));
 }
 return {n:test.length,maxRent,maxProb};
 });
 console.log(res);
 assert.equal(res.n,266);assert(res.maxRent<1e-5&&res.maxProb<1e-7);
 // Reproduce the four paper scenarios, including listings exactly on the limit.
 for(const [budget,one,two] of [[1800,2,72],[2000,3,205],[2200,3,266],[2500,92,336]]){
   await get('#budget').fill(String(budget));
   assert.deepEqual(await get('.way .big').allTextContents(),[String(one),String(two)]);
 }
 await click('[data-budget="2000"]');
 await get('#reserve').fill('2001');
 assert.match(await text('#berror'),/附加费已超过月预算/);
 assert.deepEqual(await get('.way .big').allTextContents(),['0','0']);
 await get('#reserve').fill('-1');
 assert.deepEqual(await get('.way .big').allTextContents(),['—','—']);
 await get('#reserve').fill('200');
 assert.deepEqual(await get('.way .big').allTextContents(),['2','72']);
 assert.match(await text('#count'),/74 条/);
 await click('[data-way="2"]');
 assert.match(await text('#count'),/72 条/);
 await get('#items button').first().click();
 assert.equal(await get('#fee').inputValue(),'200');
 await get('#quote').fill('3600');
 assert.match(await text('#cost'),/刚好用完预算/);
 await get('#fee').fill('250');
 assert.match(await text('#cost'),/每月超出 .*50.*3,500/);
 await click('#recommend');
 assert.equal(await get('#reserve').inputValue(),'250');
 await click('#reset');
 assert.equal(await get('#reserve').inputValue(),'0');
 await click('[data-way="1"]');assert.equal(await get('#items tr').count(),3);
 await click('[data-way="2"]');assert.match(await text('#count'),/205/);
 await click('#reset');await get('#within').uncheck();
 assert.equal(await get('#page option').count(),106);
 const n=await p.evaluate(()=>{
 const picker=document.getElementById('page'), ids=[];
 for(let i=1;i<=106;i++){
 picker.value=String(i);picker.dispatchEvent(new Event('change'));
 const buttons=document.querySelectorAll('#items button');
 if(buttons.length!==(i===106?2:12))throw Error('分页条数有误');
 buttons.forEach(b=>ids.push(b.dataset.open));
 }
 return new Set(ids).size;
 });
 assert.equal(n,1262);
 await get('#region').selectOption('花木');assert.equal(await get('#items tr').count(),2);
 await click('#items button:first-child >> nth=0');
 assert.match(await text('#output'),/暂不估价/);assert(await get('#predicted').isDisabled());
 await get('#quote').fill('');
 assert.match(await text('#cost'),/请填写有效的整套挂牌价/);
 assert(await get('#print').isDisabled());
 await get('#quote').fill('3500');
 assert.match(await text('#cost'),/按挂牌价/);
 assert(await get('#print').isEnabled());
 await nav('find');await click('#reset');await get('#budget').fill('0');assert.match(await text('#items'),/没有匹配/);
 await click('[data-budget="2000"]');await get('#query').fill('川虹新苑');
 await get('#items button').first().click();
 assert.match(await text('#name'),/川虹新苑/);assert.equal(await get('#quote').inputValue(),'2780');
 await click('#case');
 assert.match(await text('#output'),/3,693/);assert.match(await text('#output'),/25\.4%/);
 assert.match(await text('#gap'),/漏报/);
 assert.match(await text('#cost'),/2,200[\s\S]*6,600[\s\S]*4,200/);
 await snap('costs');
 await click('#predicted');assert.match(await text('#cost'),/按模型估价/);
 await get('#quote').fill('3800');assert.match(await text('#cost'),/按挂牌价/);
 await get('#area').fill('80');assert.match(await text('#output'),/75\.6/);
 await get('#area').fill('999');assert.match(await text('#output'),/暂不估价/);
 await get('#quote').fill('');
 assert(await get('#print').isDisabled());
 await get('#area').fill('65');
 assert.match(await text('#cost'),/按模型估价/);
 assert(await get('#print').isEnabled());
 await get('#quote').fill('-1');
 assert.match(await text('#gap'),/正数挂牌价/);
 assert(await get('#print').isDisabled());
 await get('#quote').fill('4000');
 assert(await get('#print').isEnabled());
 await get('#share').fill('0');assert(await get('#print').isDisabled());
 await click('#highcase');assert.match(await text('#output'),/触发高报价提醒/);
 await nav('check');
 assert.equal(await get('[data-fold]').count(),25);assert.equal(await get('[data-fold].warn').count(),1);
 assert.match(await text('#detail'),/第 2 轮第 3 折/);await click('[data-fold="0"]');assert.match(await text('#detail'),/529\.30/);
 assert.deepEqual(await get('.matrix b').allTextContents(),['78','32','28','128']);
 await click('[data-cut="15"]');assert.deepEqual(await get('.matrix b').allTextContents(),['104','118','2','42']);
 await click('[data-cut="35"]');await click('[data-cell="2"]');await click('#other');
 await click('#inspect');assert.match(await text('#gap'),/漏报/);
 await click('#back');await get('#check').waitFor();
 await nav('study');
 assert.deepEqual(await get('.auditrow b').allTextContents(),['38 条','138 条','21 条','150 条','231 条']);
 for(const [i,c] of ['0.382','0.331','0.036'].entries()){
   await click('[data-type="'+i+'"]'); assert((await text('#scatter')).includes(c))
 }
 for(const width of [375,768,1280]){
 await p.setViewportSize({width,height:820});
 for(const name of ['find','estimate','check','study']){
 await nav(name);
 if(width===375)await snap('small-'+name);
 const sw=await p.evaluate(()=>document.documentElement.scrollWidth);
 assert(sw<=width,'页面水平溢出 '+name+' '+width+' '+sw);
 }
 }
 assert.deepEqual(network,[]);assert.deepEqual(failed,[]);
 console.log('PASS: offline, prediction parity, paging, budgets, warnings, thresholds, examples, responsive layout.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
