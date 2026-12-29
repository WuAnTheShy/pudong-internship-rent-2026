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
 const url=pathToFileURL(path.resolve(__dirname,'../系统演示.html')).href;
 p.on('console',m=>{if(['warning','error'].includes(m.type()))failed.push(m.text())});
 await p.goto(url);
 assert.equal(p.url(),url);
 assert.match(await p.title(),/浦东租房/);
 assert.match(await text('body'),/房源清单/);
 assert.equal(await get('#source').inputValue(),'pudong');
 assert.deepEqual(await get('.way .big').allTextContents(),['83','522']);
 assert.match(await text('#count'),/605/);
 assert.match(await text('#snapshot'),/浦东 2,669/);
 await get('#verifiedOnly').check();
 assert.deepEqual(await get('.way .big').allTextContents(),['6','490']);
 await get('#source').selectOption('main');
 assert.deepEqual(await get('.way .big').allTextContents(),['3','205']);
 assert.match(await text('#count'),/208/);
 await snap('home');
 const initialEstimate=await get('#estimate').textContent();
 await click('#keepMode');
 assert.match(await text('#scope'),/1,129/);
 assert.equal(await get('#keepMode').getAttribute('aria-pressed'),'true');
 assert.deepEqual(await get('.way .big').allTextContents(),['3','184']);
 for(const [budget,fee,one,two] of [[1800,0,2,65],[1800,200,0,19],[2000,0,3,184],[2000,200,2,65],[2200,0,3,240],[2200,200,3,184],[2500,0,88,300],[2500,200,6,300]]){
   await get('#budget').fill(String(budget));await get('#reserve').fill(String(fee));
   assert.deepEqual(await get('.way .big').allTextContents(),[String(one),String(two)]);
   assert.equal(await text('#count'),'共 '+(one+two)+' 条');
 }
 await get('#within').uncheck();
 assert.match(await text('#count'),/1,129/);assert.equal(await get('#page option').count(),95);
 await get('#page').selectOption('95');assert.equal(await get('#items .listing').count(),1);
 await click('#allMode');assert.match(await text('#count'),/1,262/);
 await click('#keepMode');await click('#reset');
 assert.equal(await get('#allMode').getAttribute('aria-pressed'),'true');
 assert.equal(await get('#estimate').textContent(),initialEstimate);
 assert.deepEqual(await get('.way .big').allTextContents(),['3','205']);
 const res=await p.evaluate(()=>{
 const records=JSON.parse(document.getElementById('data').textContent);
 const test=records.rows.filter(r=>r.split==='测试');
 let maxRent=0,maxProb=0,maxBoost=0;
 for(const r of test){
  // Reproduce the held-out experiment even for its 18 m² row. The live estimator must reject it.
  const [lo,hi]=records.model.area_range;
  if(r.area_m2<lo||r.area_m2>hi){
    let rejected=false;
    try{evaluateApartment(records.model,r)}catch{rejected=true}
    if(!rejected)throw Error('未拦截超范围的输入');
  }
  const value=evaluateApartment({...records.model,area_range:[Math.min(lo,r.area_m2),Math.max(hi,r.area_m2)]},r);
  const upgraded=evaluateApartment({...records.model,boost:records.boost,area_range:[Math.min(lo,r.area_m2),Math.max(hi,r.area_m2)]},r);
  maxBoost=Math.max(maxBoost,Math.abs(upgraded.rent-r.boost_pred));
  if(upgraded.prob!==value.prob)throw Error('切换模型后高报价概率发生变化');
  maxRent=Math.max(maxRent,Math.abs(r.pred-value.rent));
  maxProb=Math.max(maxProb,Math.abs(r.prob-value.prob));
 }
 return {n:test.length,maxRent,maxProb,maxBoost};
 });
 console.log(res);
 assert.equal(res.n,266);assert(res.maxRent<1e-5&&res.maxProb<1e-7&&res.maxBoost<1e-5);
 // Reproduce the four paper scenarios, including listings exactly on the limit.
 for(const [budget,one,two] of [[1800,2,72],[2000,3,205],[2200,3,266],[2500,92,336]]){
   await get('#budget').fill(String(budget));
   assert.deepEqual(await get('.way .big').allTextContents(),[String(one),String(two)]);
 }
 await click('[data-budget="2000"]');
 for(const [budget,one,two] of [[1800,0,21],[2000,2,72],[2200,3,205],[2500,6,336]]){
   await get('#budget').fill(String(budget));await get('#reserve').fill('200');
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
 await get('#items [data-open]').first().click();
 assert.equal(await get('#fee').inputValue(),'200');
 await get('#quote').fill('3600');
 assert.match(await text('#cost'),/刚好用完预算/);
 await get('#area').fill('65');
 assert.equal(await get('#fee').inputValue(),'200');
 assert.equal(await get('#quote').inputValue(),'');
 assert.match(await text('#cost'),/按模型估价/);
 await get('#quote').fill('3600');
 assert.match(await text('#cost'),/刚好用完预算/);
 await get('#fee').fill('2001');
 assert.match(await text('#cost'),/附加费已超过个人月预算/);
 await get('#fee').fill('250');
 assert.match(await text('#cost'),/每月超出 .*50.*3,500/);
 await click('#recommend');
 assert.equal(await get('#reserve').inputValue(),'250');
 assert.match(await text('#rentLimit'),/1,750/);
 assert.notEqual(await get('#region').inputValue(),'');
 await click('#reset');
 assert.equal(await get('#reserve').inputValue(),'0');
 await click('[data-way="1"]');assert.equal(await get('#items .listing').count(),3);
 await click('[data-way="2"]');assert.match(await text('#count'),/205/);
 await click('#reset');await get('#within').uncheck();
 assert.equal(await get('#page option').count(),106);
 const n=await p.evaluate(()=>{
 const picker=document.getElementById('page'), ids=[];
 for(let i=1;i<=106;i++){
 picker.value=String(i);picker.dispatchEvent(new Event('change'));
 const buttons=document.querySelectorAll('#items [data-open]');
 if(buttons.length!==(i===106?2:12))throw Error('分页条数有误');
 buttons.forEach(b=>ids.push(b.dataset.open));
 }
 return new Set(ids).size;
 });
 assert.equal(n,1262);
 await get('#region').selectOption('花木');assert.equal(await get('#items .listing').count(),2);
 await click('#items [data-open] >> nth=0');
 assert.match(await text('#output'),/暂不估价/);assert(await get('#predicted').isDisabled());
 await get('#quote').fill('');
 assert.match(await text('#cost'),/请填写有效的整套挂牌价/);
 assert(await get('#print').isDisabled());
 await get('#quote').fill('3500');
 assert.match(await text('#cost'),/按手填报价.*3,500/);
 assert(await get('#print').isEnabled());
 await nav('find');await click('#reset');await get('#budget').fill('0');assert.match(await text('#items'),/没有匹配/);
 await click('[data-budget="2000"]');await get('#query').fill('川虹新苑');
 await get('#items [data-open]').first().click();
 assert.match(await text('#name'),/川虹新苑/);assert.equal(await get('#quote').inputValue(),'2780');
 assert.equal(await get('#fee').inputValue(),'0');
 await click('#case');
 assert.equal(await get('#fee').inputValue(),'200');
 assert.match(await text('#output'),/3,693/);assert.match(await text('#output'),/25\.4%/);
 assert.equal(await get('#quote').inputValue(),'4000');
 assert(await get('#quote').isHidden());
 assert.match(await text('#casePrice'),/论文设定.*\n?[\s\S]*4,000[\s\S]*无需填写/);
 assert.match(await text('#gap'),/不计入测试集/);
 assert.match(await text('#actual'),/按案例报价/);
 assert.match(await text('#cost'),/2,200[\s\S]*6,600[\s\S]*4,200/);
 await snap('costs');
 // 同一套房的估价和分类结果不随个人预算变化。
 const paperPrediction=await text('#output');
 for(const b of [1800,2200,2500,2000]){
   await nav('find');await click('[data-budget="'+b+'"]');await click('#case');
   assert.equal(await text('#output'),paperPrediction);
   assert((await text('#cost')).includes('个人月预算 ¥'+b.toLocaleString('en-US')));
   assert.match(await text('#cost'),/2,200[\s\S]*6,600[\s\S]*4,200/);
 }
 await click('#predicted');assert.match(await text('#cost'),/按模型估价/);
 await get('#fee').fill('100');
 assert.match(await text('#cost'),/预算判断不同/);
 await get('#estimator').selectOption('boost');
 assert.match(await text('#cost'),/每月超出.*预算判断不同/);
 assert.equal(await get('#quote').inputValue(),'4000');
 await get('#estimator').selectOption('paper');await get('#fee').fill('200');
 await click('#tryPrice');await get('#quote').fill('3800');assert.match(await text('#cost'),/按手填报价/);
 assert.match(await text('#output'),/3,693/);assert.match(await text('#output'),/25\.4%/);
 assert.doesNotMatch(await text('#gap'),/属于漏报/);
 await get('#area').fill('80');assert.match(await text('#output'),/75\.6/);
 assert.equal(await get('#quote').inputValue(),'');
 assert(await get('#actual').isDisabled());assert.match(await text('#cost'),/按模型估价/);
 assert.doesNotMatch(await text('#gap'),/误报|漏报/);
 await get('#area').fill('999');assert.match(await text('#output'),/暂不估价/);
 await get('#quote').fill('');
 assert(await get('#print').isDisabled());
 await get('#area').fill('70');
 assert.match(await text('#cost'),/按模型估价/);
 assert(await get('#print').isEnabled());
 await get('#quote').fill('-1');
 assert.match(await text('#gap'),/正数挂牌价/);
 assert(await get('#print').isDisabled());
 await get('#quote').fill('4000');
 assert(await get('#print').isEnabled());
 await get('#area').fill('999');
 assert(await get('#print').isDisabled());await get('#quote').fill('5000');assert.match(await text('#cost'),/2,700/);
 await click('#restore');assert.equal(await get('#quote').inputValue(),'4000');
 await nav('find');await click('#reset');await get('#budget').fill('2900');await get('#reserve').fill('200');await get('#query').fill('川沙路3931号');
 await get('#items [data-open]').first().click();
 assert.equal(await get('#estimator').inputValue(),'boost');
 assert.match(await text('#output'),/增强月租估价/);
 await get('#estimator').selectOption('paper');
 assert.equal(await get('#quote').inputValue(),'1800');
 assert.match(await text('#origin'),/118/);assert.match(await text('#output'),/2,948\.84/);
 assert.match(await text('#gap'),/高 ¥1,148\.84/);assert.match(await text('#peers'),/排除原记录后共 3 条.*1,750.*2,300/);
 assert.match(await text('#cost'),/2,000[\s\S]*6,000[\s\S]*3,800/);
 assert.match(await text('#cost'),/每月还剩 ¥900/);
 await click('#predicted');assert.match(await text('#cost'),/3,148\.84[\s\S]*9,446\.52[\s\S]*6,097\.68/);
 assert.match(await text('#cost'),/每月超出 ¥248\.84/);
 assert.match(await text('#basis'),/多 ¥1,148\.84/);
 if(process.env.DEMO_PREVIEW)await get('#estimate').screenshot({path:path.join(process.env.DEMO_PREVIEW,'quote.png')});
 await get('#share').fill('50');assert.match(await text('#basis'),/多 ¥574\.42/);
 await click('#actual');await get('#months').fill('6');await get('#fee').fill('300');
 assert.equal(await get('#quote').inputValue(),'1800');
 await get('#area').fill('35');
 assert.equal(await get('#quote').inputValue(),'');assert.match(await text('#cost'),/按模型估价/);
 await get('#area').fill('30');assert.equal(await get('#quote').inputValue(),'1800');
 await get('#quote').fill('');assert(await get('#actual').isDisabled());
 await get('#quote').fill('2000');assert.match(await text('#cost'),/按手填报价/);
 await get('#elevator').uncheck();assert.equal(await get('#quote').inputValue(),'');
 await get('#market').selectOption('花木');assert(await get('#print').isDisabled());
 await click('#restore');assert.equal(await get('#quote').inputValue(),'1800');
 assert.equal(await get('#months').inputValue(),'6');assert.equal(await get('#fee').inputValue(),'300');
 await get('#rooms').selectOption('2');assert.equal(await get('#share').inputValue(),'50');
 assert.equal(await get('#quote').inputValue(),'');
 await get('#share').fill('0');assert(await get('#print').isDisabled());
 await click('#misscase');
 assert.equal(await text('#misscase'),'真实漏报案例');
 assert.match(await text('#name'),/恒生万鹂广场/);
 assert.match(await text('#origin'),/唐镇.*1113.*测试集/);
 assert.match(await text('#output'),/3,283\.19/);
 await get('#estimator').selectOption('paper');
 assert.match(await text('#output'),/3,134\.84[\s\S]*27\.4%[\s\S]*未触发/);
 assert.equal(await get('#quote').inputValue(),'4500');assert(await get('#quote').isHidden());
 assert.match(await text('#casePrice'),/原广告[\s\S]*4,500/);
 assert.match(await text('#gap'),/漏报.*4,000.*27\.4%.*35%.*28 条漏报/);
 assert.match(await text('#cost'),/按挂牌价 ¥4,500/);
 await snap('missed');
 await click('#tryPrice');await get('#quote').fill('3000');
 assert.doesNotMatch(await text('#gap'),/漏报/);assert.match(await text('#cost'),/按手填报价/);
 await click('#restore');assert(await get('#quote').isHidden());assert.match(await text('#gap'),/28 条漏报/);
 await get('#area').fill('42');
 assert.equal(await get('#quote').inputValue(),'');assert(await get('#quote').isVisible());
 assert.doesNotMatch(await text('#gap'),/漏报/);assert.match(await text('#cost'),/按模型估价/);
 await click('#case');assert.match(await text('#name'),/川沙两居室/);
 assert.equal(await get('#share').inputValue(),'50');assert(await get('#quote').isHidden());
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
 assert.match(await text('#compareRows'),/205 \/ 336（61\.01%）/);
 assert.match(await text('#compareRows'),/184 \/ 300（61\.33%）/);
 assert.match(await text('#compareRows'),/65 \/ 300（21\.67%）/);
 assert.match(await text('#similarRule'),/98 个组合/);
 await get('#compareBudget').selectOption('2200');assert.match(await text('#compareSummary'),/0\.83 个百分点/);
 await get('#compareBudget').selectOption('2000');
 if(process.env.DEMO_PREVIEW)await get('#similarity').screenshot({path:path.join(process.env.DEMO_PREVIEW,'comparison.png')});
 await click('#showSimilar');
 assert.equal(await get('#audit tbody tr').count(),231);
 assert.equal(await get('#audit tbody tr').filter({hasText:'（保留）'}).count(),98);
 await get('#flag').selectOption('0');await get('#auditSize').selectOption('5');
 assert.deepEqual(await get('.auditrow b').allTextContents(),['38 条','138 条','21 条','150 条','231 条']);
 assert.equal(await get('#audit tbody tr').count(),5);
 await get('#auditSize').selectOption('all');
 for(const [k,count] of Object.entries({0:38,1:138,2:21,3:150,4:231,marked:506,all:1262})){
   await get('#flag').selectOption(k);
   const ids=await get('#audit tbody td:first-child').allTextContents();
   assert.equal(ids.length,count);assert.equal(new Set(ids).size,count);
   assert(ids.every((v,i)=>!i||+v>+ids[i-1]));
 }
 if(process.env.DEMO_PREVIEW)await get('#audit').screenshot({path:path.join(process.env.DEMO_PREVIEW,'audit.png')});
 await get('#auditSize').selectOption('25');assert.equal(await get('#audit tbody tr').count(),25);
 await get('#auditSize').selectOption('5');assert.equal(await get('#audit tbody tr').count(),5);
 for(const [i,c] of ['0.382','0.331','0.036'].entries()){
   await click('[data-type="'+i+'"]'); assert((await text('#scatter')).includes(c))
 }
 // 跨页面预算、首期现金、数据快照、收藏和历史记录。
 await nav('find');await click('#reset');
 await get('#region').selectOption('川沙');await click('[data-way="2"]');
 await get('#budget').fill('2200');await get('#reserve').fill('200');
 assert.match(await text('#count'),/共 43 条/);
 await get('[data-open]').first().click();await get('#share').fill('60');await click('#recommend');
 assert.equal(await get('#fraction').inputValue(),'60');
 assert.equal(await get('#region').inputValue(),'川沙');assert.match(await text('#count'),/共 8 条/);
 await get('[data-open]').first().click();assert.equal(await get('#share').inputValue(),'60');
 await click('#case');await get('#cycle').selectOption('3');await get('#agency').fill('500');
 await get('#capital').fill('8000');
 assert.match(await text('#cost'),/2,200[\s\S]*7,100[\s\S]*8,700/);
 assert.match(await text('#cost'),/还差 ¥700/);
 await get('#months').fill('2');assert.match(await text('#cost'),/4,900[\s\S]*6,700/);
 await click('#breakdown summary');await get('#bill input').first().fill('123.45');
 await click('#applyBill');assert.equal(await get('#fee').inputValue(),'123.45');
 await click('#case');await nav('find');await click('#reset');
 for(let i=0;i<5;i++)await get('[data-save]').nth(i).click();
 await click('#onlySaved');assert.match(await text('#count'),/共 5 条/);
 await p.reload();await nav('compare');assert.equal(await get('[data-pick]:checked').count(),4);
 await get('[data-pick]').last().click();assert.match(await text('#compareMessage'),/最多对比/);
 assert.equal(await get('[data-pick]:checked').count(),4);
 assert.match(await text('#comparison'),/川虹新苑/);
 await get('#cycle').selectOption('3');assert.match(await text('#comparison'),/5,560/);
 await snap('compare');
 await click('#forget');assert.match(await text('#recent'),/没有浏览/);
 await get('[data-remove]').first().click();assert.match(await text('#favCount'),/4 条/);
 await click('#resetCompare');assert(await get('#compareBox').isHidden());
 await nav('find');await get('#within').uncheck();
 for(const [source,count] of [['more','377'],['beike','42'],['fang','988']]){
  await get('#source').selectOption(source);assert.equal(await text('#count'),'共 '+count+' 条');
  await get('[data-open]').first().click();assert.match(await text('#output'),/外部快照/);
  assert.equal(await get('#quote').isVisible(),true);assert(await get('#predicted').isDisabled());
  assert(await get('#estimator').isHidden());
  assert.match(await text('#output'),source==='beike'?/仅按挂牌价核算/:/梯度提升模型/);
  assert(await get('#print').isEnabled());await click('#back');
 }
 await get('#verifiedOnly').check();assert.equal(await text('#count'),'共 340 条');
 await get('#verifiedOnly').uncheck();
 await get('#geoOnly').check();assert.equal(await text('#count'),'共 187 条');
 await get('#source').selectOption('pudong');assert.equal(await text('#count'),'共 2,669 条');
 await get('#verifiedOnly').check();assert.equal(await text('#count'),'共 2,021 条');
 await get('#verifiedOnly').uncheck();
 await nav('study');await get('#marketRooms').selectOption('1');
 await p.setViewportSize({width:320,height:854});
 assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),320);
 await p.setViewportSize({width:1440,height:930});
 assert.match(await text('#monthsChart'),/926/);await get('#mapSource').selectOption('fang');
 assert.equal(await get('#mapPick option').count(),187);
 await get('#lon').fill('121.56');await get('#lat').fill('31.19');assert.match(await text('#distance'),/km/);
 await click('#mapView');assert.match(await text('#origin'),/房天下/);
 await nav('check');assert.match(await text('#candidates'),/0\.7121/);
 assert.match(await text('#boostCheck'),/0\.411[\s\S]*0\.463[\s\S]*0\.467/);
 await click('#boostCheck summary');assert.match(await text('#boostCheck'),/周浦/);
 assert.equal(await get('#boostCheck tbody tr').count(),14);
 await click('#boostCheck summary');
 assert.equal(await get('#decisionErrors tbody tr').count(),16);
 assert.match(await text('#platformCheck'),/1,600|1600/);
 assert.match(await text('#platformCheck'),/0\.512[\s\S]*0\.645/);
 assert.match(await text('#capCheck'),/663\.4/);
 await nav('study');assert.match(await text('#overview'),/2,669/);
 assert.match(await text('#pdCosts'),/522/);
 assert(await get('#towns [data-area]').count()>0);
 await get('#towns [data-area="川沙"]').click();assert.equal(await get('#region').inputValue(),'川沙');
 assert.equal(await get('#source').inputValue(),'pudong');
 await nav('find');await click('#reset');
 for(const width of [320,375,768,1024,1280,1536]){
 await p.setViewportSize({width,height:820});
 for(const name of ['find','estimate','compare','check','study']){
 await nav(name);
 if(name==='check')assert(await get('#rentComparison').evaluate(el=>el.scrollWidth<=el.clientWidth+1),'模型主表溢出 '+width);
 if(name==='estimate'){
   await click('#misscase');assert.match(await text('#gap'),/28 条漏报/);
   if(width===375)await snap('small-missed');
   await click('#case');assert(await get('#casePrice').isVisible());
 }
 if(width===375)await snap('small-'+name);
 const sw=await p.evaluate(()=>document.documentElement.scrollWidth);
 assert(sw<=width,'页面水平溢出 '+name+' '+width+' '+sw);
 }
 }
 assert.deepEqual(network,[]);assert.deepEqual(failed,[]);
 console.log('PASS: offline, predictions, paging, 16 budget scenarios under both counting rules, paper and held-out cases, quote reset, audit rows, thresholds, printing and responsive layout.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
