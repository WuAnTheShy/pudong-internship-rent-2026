const $=id=>document.getElementById(id),num=id=>Number($(id).value);
const {model,rows,folds,auc,cv_auc}=JSON.parse($('data').textContent);
const test=rows.filter(r=>r.split==='测试'),markets=[...new Set(rows.map(r=>r.market))].sort((a,b)=>a.localeCompare(b,'zh'));
const money=x=>'¥'+x.toLocaleString('zh-CN',{maximumFractionDigits:2}),pct=x=>(100*x).toFixed(1)+'%',avg=a=>a.reduce((s,x)=>s+x,0)/a.length;
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const metric=(name,v,css='')=>`<div class="metric ${css}"><small>${name}</small><b>${v}</b></div>`;
const selectOptions=markets.map(m=>`<option>${esc(m)}</option>`).join('');
$('region').innerHTML='<option value="">全部板块</option>'+selectOptions;$('market').innerHTML=selectOptions;
let page=1, filtered=[], current, mode='actual', result, lastView='find';
function route(){
 const id=['find','estimate','check','study'].includes(location.hash.slice(1))?location.hash.slice(1):'find';
 for(const el of document.querySelectorAll('main>section')) el.hidden=el.id!==id;
 for(const a of document.querySelectorAll('nav a')){
   a.classList.toggle('on',a.hash==='#'+id);
   if(a.classList.contains('on'))a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');
 }
 if(id!=='estimate')lastView=id;
 $('back').textContent=lastView==='check'?'返回检验':'返回选房';
 scrollTo(0,0);
}
function go(id){if(location.hash==='#'+id)route();else location.hash=id}
window.onhashchange=route;
function cap(){return $('budget').checkValidity()?num('budget'):null}
const per=r=>r.rent/r.rooms;
let rentLimit=null;
const eligible=row=>rentLimit!==null&&per(row)<=rentLimit;
function icon(n){
 return `<svg width="35" height="35" viewBox="0 0 36 36" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" fill="none"><path d="M3 16 18 4l15 12M7 13v18h22V13"/>${n===1?'<path d="M14 31V19h8v12"/>':'<path d="M18 13v18M10 20h5v5h-5zM21 20h5v5h-5z"/>'}</svg>`;
}
// Only the budget cards, area ranking and listing search use this switch.
const similarRows=rows.filter(r=>r.similar);
const keptRows=rows.filter(r=>!r.similar||r.source_row===r.first_row);
const formatCount=n=>n.toLocaleString('zh-CN'),budgetPct=x=>(100*x).toFixed(2)+'%';
let keepOnly=false;
for(const id of ['allMode','keepMode'])$(id).onclick=()=>{keepOnly=id==='keepMode';refresh()};
function refresh(){
 const pool=keepOnly?keptRows:rows;
 for(const id of ['allMode','keepMode']){
   const on=(id==='keepMode')===keepOnly;
   $(id).classList.toggle('on',on);$(id).setAttribute('aria-pressed',String(on));
 }
 $('scope').textContent=keepOnly?`每个相似组合按原表行号保留首条 · 筛选前 ${formatCount(pool.length)} 条`:
   `筛选前 ${formatCount(pool.length)} 条挂牌 · 同一套房可能多次挂牌`;
 const b=cap(),reg=$('region').value;
 rentLimit=b===null||!$('reserve').checkValidity()?null:b-num('reserve');
 const error=b===null?'个人月预算须为 0 至 4,500 元的整数。':
   rentLimit===null?'附加费须在 0 至 99,999 元之间。':
   rentLimit<0?'附加费已超过月预算，请调整金额。':'';
 $('berror').textContent=error||'扣除附加费后，每人每月可付房租 '+money(rentLimit)+'。';
 $('berror').classList.toggle('warn',Boolean(error));
 if(b!==null)$('slide').value=b;
 document.querySelectorAll('[data-budget]').forEach(btn=>btn.classList.toggle('on',b===Number(btn.dataset.budget)));
 const group=pool.filter(r=>!reg||r.market===reg);
 $('ways').innerHTML=[1,2].map(n=>{
 const all=group.filter(r=>r.rooms===n),k=all.filter(eligible).length,active=num('kind')===n&&$('within').checked;
 return `<button data-way="${n}" class="way ${active?'active':''}" aria-pressed="${active}"><span class="icon">${icon(n)}</span><div><strong>${n===1?'一居 · 独自租住':'两居 · 两人均摊'}</strong><small>${reg||'全部板块'} · 整套 ≤ ${rentLimit===null?'—':money(Math.max(0,rentLimit)*n)}</small></div><div class="end"><b class="big">${rentLimit===null?'—':k}</b> 条 <small>${all.length&&rentLimit!==null?'占 '+all.length+' 条的 '+budgetPct(k/all.length):'暂无可比数据'} ↘</small></div></button>`}).join('');
 const sort=$('sort').value,q=$('query').value.trim().toLowerCase();
 filtered=group.filter(r=>(!num('kind')||r.rooms===num('kind'))&&(!$('within').checked||eligible(r))&&r.community.toLowerCase().includes(q))
 .sort((a,b)=>(sort==='total'?a.rent-b.rent:sort==='size'?b.area_m2-a.area_m2:per(a)-per(b))||a.source_row-b.source_row);
 $('count').textContent='共 '+filtered.length.toLocaleString('zh-CN')+' 条';
 const tally=markets.map(m=>[m,pool.filter(r=>r.market===m&&eligible(r)&&(!num('kind')||r.rooms===num('kind'))).length]).filter(a=>a[1]).sort((a,b)=>b[1]-a[1]);
 $('areas').innerHTML=tally.length&&!q&&$('within').checked?'<small>预算内挂牌较多的板块</small>'+tally.slice(0,3).map(([m,n])=>'<button data-town="'+m+'" class="link">'+m+' · '+n+' 条</button>').join('')+(reg?'<button data-town="" class="link">全部板块</button>':''):'';
 const pages=Math.ceil(filtered.length/12);
 $('page').innerHTML=Array.from({length:pages},(_,i)=>`<option value="${i+1}">${i+1} / ${pages} 页</option>`).join('');
 $('pager').hidden=!pages;show(1);
 if(current)cost();
}
function show(n){
 page=Math.max(1,Math.min(n,Math.ceil(filtered.length/12)));
 const start=(page-1)*12;
 $('items').innerHTML=filtered.slice(start,start+12).map((r,i)=>`<tr><td>${esc(r.community)}<small>${r.market} · ${r.floor_band} <span class="mobile"> · ${r.rooms}室 · ${r.area_m2}㎡</span></small></td><td>${r.rooms===1?'一室一厅':'两室一厅'}</td><td>${r.area_m2} ㎡</td><td>${money(r.rent)}</td><td class="${eligible(r)?'green':'warn'}">${money(per(r))}</td><td><button data-open="${i+start}" class="link">${r.split==='仅描述'||r.area_m2<model.area_range[0]||r.area_m2>model.area_range[1]?'算支出':'估价'} →</button></td></tr>`).join('')||'<tr><td colspan="6" class="empty">没有匹配的挂牌。请提高预算、切换板块或清除搜索条件。</td></tr>';
 $('range').textContent=`第 ${start+1}–${Math.min(start+12,filtered.length)} 条 · 每页 12 条`;
 $('prev').disabled=page<=1;$('next').disabled=page*12>=filtered.length;$('page').value=page;
}
for(const id of ['region','kind','within','budget','reserve','sort','query'])$(id).oninput=refresh;
$('areas').onclick=e=>{if(e.target.hasAttribute('data-town')){$('region').value=e.target.dataset.town;refresh()}};
$('slide').oninput=()=>{$('budget').value=num('slide');refresh()};
$('quick').onclick=e=>{if(e.target.dataset.budget){$('budget').value=e.target.dataset.budget;refresh()}};
$('ways').onclick=e=>{const x=e.target.closest('[data-way]');if(x){$('kind').value=x.classList.contains('active')?'':x.dataset.way;$('within').checked=true;$('query').value='';refresh()}};
$('reset').onclick=()=>{keepOnly=false;$('budget').value=2000;$('reserve').value=0;for(const id of ['region','kind','query'])$(id).value='';$('within').checked=true;$('sort').value='per';refresh()};
function flip(n){show(n);document.querySelector('.results').scrollIntoView()}
$('page').onchange=()=>flip(num('page'));$('prev').onclick=()=>flip(page-1);$('next').onclick=()=>flip(page+1);
$('items').onclick=e=>{const b=e.target.closest('[data-open]');if(b)openRow(filtered[b.dataset.open])};
const paper={market:'川沙',rooms:2,area_m2:65,floor_band:'中层',elevator:1,metro:1,south:1,rent:4000,community:'川沙两居室',split:'论文示例'};
// 与论文估价误差分析中的唐镇一居对应。只展示实际满足当前漏报条件的测试挂牌。
const cutoffText=pct(model.cutoff).replace('.0%','%');
const missed=test.filter(r=>r.rent>=model.threshold&&r.prob<model.cutoff);
const missedCase=missed.find(r=>r.source_row===1113)??missed.find(r=>
 r.area_m2>=model.area_range[0]&&r.area_m2<=model.area_range[1]&&model.coverage[r.market+'|'+r.rooms]);
let editingPrice=false;
function openRow(r,move=true){
 current=r;
 $('months').value=3;$('fee').value=r===paper?200:$('reserve').value;$('deposit').value=1;
 restoreRow();
 if(move)go('estimate');
}
function restoreRow(){
 editingPrice=false;
 const r=current;
 for(const key of ['market','rooms','elevator','south','metro']){
   if($(key).type==='checkbox')$(key).checked=Boolean(r[key]);else $(key).value=r[key];
 }
 $('area').value=r.area_m2;$('floor').value=r.floor_band;$('quote').value=r.rent;
 $('share').value=100/r.rooms;mode='actual';estimate();
}
$('restore').onclick=()=>{
 const sameLayout=num('rooms')===current.rooms,share=$('share').value;
 restoreRow();
 if(sameLayout){$('share').value=share;cost()}
};
function originalFeatures(){
 return Object.entries(config()).every(([key,val])=>current[key]===val);
}
function describeQuote(valid){
 const same=originalFeatures(),original=same&&valid&&num('quote')===current.rent;
 const paperMode=current===paper,missMode=current===missedCase;
 const fixed=original&&(paperMode||missMode)&&!editingPrice;
 const source=paperMode?'论文第 7.1 节 · 三个月预算模拟':
   `原表第 ${current.source_row} 行 · ${current.split==='仅描述'?'仅供查询与预算':current.split+'集'}`;
 $('name').textContent=same?current.community:$('market').value+' · 自定义房源';
 $('origin').textContent=!same?`房源条件已修改，原报价 ${money(current.rent)} 不再沿用。`:
   `${current.market} · ${source}${fixed?'':(paperMode?' · 论文设定 ':' · 广告报价 ')+money(current.rent)}`;
 $('case').setAttribute('aria-pressed',String(paperMode&&original));
 $('misscase').setAttribute('aria-pressed',String(missMode&&original));
 $('restore').hidden=original&&!editingPrice;
 $('casePrice').hidden=!fixed;
 $('quoteEditor').hidden=fixed;
 if(fixed){
   $('priceSource').textContent=paperMode?'论文设定的整套月租':'原广告整套挂牌价';
   $('fixedPrice').textContent=money(current.rent)+' / 月';
   $('pricePurpose').textContent=paperMode?
     '本例假设月租 4,000 元，系统已带入，无需填写。两人均摊各付 2,000 元，个人预算可在“预算选房”调整。':
     '系统先根据房源条件预测，再对照原广告的报价判断是否漏报。';
 }
 $('quoteLabel').textContent=(original&&!editingPrice&&!paperMode?'原广告整套挂牌价':'当前房源的整套报价')+'（元 / 月，可留空）';
 return original?(paperMode?'案例报价':'挂牌价'):'手填报价';
}
$('tryPrice').onclick=()=>{
 editingPrice=true;cost();
 $('quote').focus();$('quote').select();
};
$('case').onclick=()=>openRow(paper);
$('misscase').disabled=!missedCase;
$('misscase').onclick=()=>{if(missedCase)openRow(missedCase)};
$('highcase').onclick=()=>openRow(test.find(r=>r.market==='张江'&&r.rooms===2&&r.prob>=model.cutoff&&r.rent>=model.threshold));
$('back').onclick=()=>go(lastView);
$('recommend').onclick=()=>{
 if(!$('fee').reportValidity())return;
 $('reserve').value=$('fee').value;
 $('region').value=$('market').value;$('kind').value='';$('query').value='';$('within').checked=true;refresh();go('find')};
$('print').onclick=()=>window.print();
$('area').min=model.area_range[0];$('area').max=model.area_range[1];
function config(){
 const r={market:$('market').value,rooms:num('rooms'),area_m2:num('area'),floor_band:$('floor').value};
 for(const k of ['elevator','south','metro'])r[k]=Number($(k).checked);return r;
}
function curve(r,s){
 if(!s||s.max<=s.min)return '';
 const points=Array.from({length:81},(_,i)=>s.min+(s.max-s.min)*i/80);
 const rent=a=>evaluateApartment(model,{...r,area_m2:a}).rent;
 const vals=points.map(rent),lo=Math.floor((Math.min(...vals)-15)/100)*100,hi=Math.ceil((Math.max(...vals)+15)/100)*100;
 const X=a=>64+(a-s.min)/(s.max-s.min)*400,Y=y=>122-(y-lo)/(hi-lo)*102;
 const path=points.map((a,i)=>(i?'L':'M')+X(a).toFixed(2)+' '+Y(vals[i]).toFixed(2)).join('');
 const inside=r.area_m2>=s.min&&r.area_m2<=s.max;
 return `<svg class="curve" viewBox="0 0 500 152" role="img" aria-label="其余条件不变时，面积与整套月租估价的关系" fill="#536c6b" font-size="13">${[lo,(lo+hi)/2,hi].map(v=>`<path d="M64 ${Y(v)}h400" stroke="#e1ebe8"/><text x="55" y="${Y(v)+5}" text-anchor="end">${money(v)}</text>`).join('')}
 <path d="${path}L464 122H64Z" fill="#e1f4ed"/><path d="${path}" stroke="#067f70" fill="none" stroke-width="3"/>
 ${inside?`<line x1="${X(r.area_m2)}" x2="${X(r.area_m2)}" y1="${Y(result.rent)}" y2="122" stroke="#be6a26" stroke-dasharray="4 3"/><circle cx="${X(r.area_m2)}" cy="${Y(result.rent)}" r="6" fill="#df772c" stroke="white" stroke-width="2"/>`:''}
 ${[s.min,(s.max+s.min)/2,s.max].map(a=>`<text x="${X(a)}" y="144" text-anchor="middle">${+a.toFixed(1)} ㎡</text>`).join('')}</svg>`;
}
function estimate(){
 const r=config();result=null;
 if(!$('features').checkValidity()||!Object.keys(model.coverage).some(k=>k.startsWith(r.market+'|'))){
 $('output').innerHTML='<h2>暂不估价</h2><p class="tip warn">'+(!$('features').checkValidity()?'实时估价仅支持开发集覆盖的 20 至 126.9 ㎡。超出范围时仍可按挂牌价计算预算。':'花木和王港样本过少，仅支持按挂牌价计算支出。')+'</p>';
 }else{
 result=evaluateApartment(model,r);const s=result.support;
 let caution=(!s||r.area_m2<s.min||r.area_m2>s.max)?'该面积超出同板块、同户型的拟合范围。':'';
 if(r.area_m2>model.turning_area_m2)caution+='面积已超过曲线峰值 75.6 ㎡。样本有价格上限，曲线回落不能解释为大户型更便宜。';
 $('output').innerHTML=`<div class="grid2 kpis">${metric('整套月租估价',money(result.rent),'green')}${metric('月租达到 4,000 元的概率',pct(result.prob),result.high?'warn':'')}</div>
 <div class="tip ${result.high?'warn':''}">${result.high?'触发高报价提醒，建议先核实整套租金。':'未触发高报价提醒，仍需核实挂牌价。'}<br><small>整套报价达到 4,000 元为高报价，预测概率达到 ${cutoffText} 时提醒。个人预算不影响预测。</small></div>
 <h3>面积变化对估价的影响</h3><small>含面积二次项的多元线性回归 · 保持其余条件不变</small>
 ${curve(r,s)}<small>${r.market}同户型拟合样本 ${s?s.n:0} 条。留出集平均绝对误差约 433 元。</small>
 ${caution?'<div class="tip warn">'+caution+'请优先依据实际报价。</div>':''}`;
 }
 $('peers').textContent=result?comparison(r):'';
 cost();
}
function comparison(r){
 // 同板块、同户型、面积相差不超过 5 ㎡，包括符合条件的原挂牌。
 const near=rows.filter(x=>x.market===r.market&&x.rooms===r.rooms&&Math.abs(x.area_m2-r.area_m2)<=5);
 if(!near.length)return '同板块、同户型、面积相差不超过 5 ㎡ 的挂牌为 0 条，请另行核价。';
 const prices=near.map(x=>x.rent),lo=Math.min(...prices),hi=Math.max(...prices);
 const range=lo===hi?money(lo):money(lo)+' 至 '+money(hi);
 return `${r.market}同户型、面积相差不超过 5 ㎡ 的挂牌共 ${near.length} 条，整套月租 ${range}。${near.includes(current)?'含原挂牌。':''}${result.rent>hi||result.rent<lo?'估价超出这组报价范围。模型按多个板块的数据拟合，个别房源可能偏差较大。':''}`;
}
function cost(){
 const field=$('quote'),valid=field.value!==''&&field.checkValidity(),q=num('quote');
 const invalid=field.validity.badInput||(!valid&&field.value!=='');
 const label=describeQuote(valid);
 // 价格在界面和预算中均以分为单位，模型检验仍使用未舍入的预测。
 const predicted=result?Math.round(result.rent*100)/100:null;
 if(!valid)mode=result?'predicted':null;
 else if(!result||!mode)mode='actual';
 for(const [id,title,value] of [['actual',valid?'按'+label:'按挂牌价',valid?q:null],['predicted','按模型估价',predicted]]){
   const btn=$(id);
   btn.disabled=value===null;btn.classList.toggle('on',mode===id);btn.setAttribute('aria-pressed',String(mode===id));
   btn.innerHTML=title+'<span>'+(value===null?(id==='actual'?'未填写':'暂不可用'):money(value))+'</span>';
 }
 const priceDiff=valid&&result?predicted-q:null;
 const mismatch=valid&&result&&((q>=model.threshold)!==result.high);
 let gap=valid?label+(q>=model.threshold?'已达到高报价标准。':'低于 4,000 元。'):'';
 if(priceDiff!==null)gap+=Math.abs(priceDiff)<.005?'与模型估价一致。':`模型估价比${label}${priceDiff>0?'高':'低'} ${money(Math.abs(priceDiff))}。`;
 if(label==='案例报价'){
   gap=`案例报价只用于算支出，不参与模型预测。这个模拟情景不计入测试集。`;
 }else if(label==='挂牌价'&&current===missedCase){
   gap=`模型漏报了这套房。报价达到 ${money(model.threshold)}，预测概率 ${pct(result.prob)} 却低于 ${cutoffText}。这是测试集 ${missed.length} 条漏报之一。`;
 }else if(mismatch){
   gap+=label==='手填报价'?'试算价格与模型提醒不一致，不影响测试统计。':
     result.high?'模型发出提醒，属于误报。':'模型未发出提醒，属于漏报。';
 }
 if(invalid)gap='请输入有效的正数挂牌价（1–999,999 元）。'+(result?'也可以清空后使用模型估价。':'');
 else if(!valid)gap=result?'未填写当前房源的报价，已切换为按模型估价测算。':'当前条件无法估价。请填写有效的整套挂牌价后计算预算。';
 $('gap').innerHTML=`<div class="tip ${invalid||!result||(label!=='案例报价'&&(mismatch||q>=model.threshold))?'warn':''}">${gap}</div>`;
 const rent=mode==='actual'?q:predicted;
 const basis=mode==='actual'?label:'模型估价';
 const note=label==='案例报价'?
    (mode==='actual'?'下方按论文设定的月租核算支出。':'当前按估价模拟，切回“按案例报价”可复现论文预算。'):
    mode==='actual'?'已知报价时优先用它做预算。模型只根据房源条件估算月租。':
    valid?'当前按模型估价模拟。已知报价时，建议切回左侧报价。':'当前按新条件估算整套月租，拿到报价后可在上方填入。';
 $('basis').textContent=invalid||rent===null?'暂无可用租金。':note;
 if(rent===null||!$('terms').checkValidity()||invalid){
   $('cost').innerHTML='<p class="tip warn">'+(invalid||rent===null?gap:'请检查租期和费用。个人承担比例须大于 0 且不超过 100%，租期为 1 至 120 个整月。')+'</p>';
   $('print').disabled=true;return;
 }
 $('print').disabled=false;
 const part=num('share')/100,personal=rent*part,b=cap();
 const c=expenses(rent,part,num('months'),num('fee'),num('deposit'));
 // 月预算已含附加费。筛选时扣一次，测算时直接比较个人总支出和原预算。
 const diff=b===null?null:Math.round(c.monthly*100)-b*100;
 let balance='';
 if(b!==null){
   const remaining=b-num('fee');
   if(remaining<0)balance='附加费已超过个人月预算 '+money(-remaining)+'，请先调整附加费或预算。';
   else if(diff>0)balance='每月超出 '+money(diff/100)+'。按当前分摊比例，整套月租上限为 '+money(Math.floor(remaining*100/part+1e-8)/100)+'。';
   else balance=diff===0?'含附加费后刚好用完预算。':'含附加费后每月还剩 '+money(-diff/100)+'。';
 }
 if(priceDiff!==null&&Math.abs(priceDiff*part)>=.005){
   $('basis').innerHTML=`<strong>按模型估价，每人每月比按${label}${priceDiff>0?'多':'少'} ${money(Math.abs(priceDiff)*part)}。</strong> ${note}`;
 }
 $('cost').innerHTML=`<div class="metrics">${metric('个人每月支出',money(c.monthly),'green')}${metric(num('months')+' 个月支出（不含押金）',money(c.period))}${metric('首月需备（含押金）',money(c.initial))}</div>
 <p>按${basis} ${money(rent)} × ${num('share')}% = 个人月租 ${money(personal)}，每月另付 ${money(num('fee'))}，可退押金 ${money(c.initial-c.monthly)}。</p>
 ${b===null?'':`<p class="tip ${diff>0?'warn':''}">个人月预算 ${money(b)}。${balance}</p>`}
 <p class="note">首月按支付一个月租金、当月附加费和押金计算。签约前请确认能否短租、实际通勤时间、中介费和水电计价。</p>`;
}
$('features').oninput=e=>{
 if(e.target.id==='rooms')$('share').value=100/num('rooms');
 // 原报价只对应原条件。变更房源时不得把旧价格当作新挂牌价。
 const same=originalFeatures();
 editingPrice=false;
 $('quote').value=same?current.rent:'';
 mode=same?'actual':'predicted';estimate();
};
$('quote').oninput=()=>{mode='actual';cost()};
$('terms').oninput=cost;
for(const id of ['actual','predicted'])$(id).onclick=()=>{mode=id;cost()};
function inspectModels(){
 const mae=k=>avg(test.map(r=>Math.abs(r[k]-r.rent))),a=mae('pred_linear'),b=mae('pred');
 $('errors').innerHTML=[['原扩展线性回归',a],['加入面积二次项',b]].map(([label,v],i)=>`<div class="row between"><span>${label}</span><b>${v.toFixed(2)} 元</b></div><div class="bar ${i?'':'old'}"><i style="width:${100*v/a}%"></i></div>`).join('')+`<p class="tip">平均绝对误差减少 ${(a-b).toFixed(2)} 元，误差下降 ${pct(1-b/a)}。</p>`;
 const good=folds.filter(f=>f[3]<f[2]).length;
 let tiles='<span></span>'+[1,2,3,4,5].map(i=>'<small>第'+i+'折</small>').join('');
 folds.forEach(([seed,f,old,v],i)=>{
 if(f===1)tiles+='<small>第'+(Math.floor(i/5)+1)+'轮</small>';
 tiles+=`<button data-fold="${i}" class="${v>old?'warn':''}">${v>old?'+':''}${(v-old).toFixed(2)}</button>`;
 });
 $('folds').innerHTML=`<p class="note">每轮重新分组，轮流用四份训练、一份验证。25 次配对比较中，加入面积二次项后有 ${good} 次均方根误差下降。点击数值查看详情。</p><div class="tiles">${tiles}</div><div class="note" id="detail"></div>`;
 function fold(i){const [,f,old,v]=folds[i];document.querySelectorAll('[data-fold]').forEach((x,j)=>x.classList.toggle('active',j===i));
 $('detail').textContent=`第 ${Math.floor(i/5)+1} 轮第 ${f} 折，RMSE 从 ${old.toFixed(2)} 元变为 ${v.toFixed(2)} 元。表内为新模型减原模型，负值表示改善。${i===7?'差值按未舍入结果计算。':''}`}
 $('folds').onclick=e=>{if(e.target.dataset.fold)fold(+e.target.dataset.fold)};fold(7);
 $('limit').textContent=`本页使用原留出测试集复核，包含曹路 1 条 18 ㎡ 挂牌的离线预测。该面积超出开发集范围，估价页仅按其挂牌价计算预算。开发集五轮交叉验证的平均 AUC 为 ${cv_auc.toFixed(3)}，低于留出集的 ${auc.toFixed(3)}。各轮重复使用同一批数据，比较并不独立。不同小区的识别效果有波动，仍需用新月份的数据检验。`;
}
let buckets,chosen=1,pos=0;
const labels=['正确提醒','误报','漏报','正确排除'];
function inspectThreshold(){
 const cut=num('cut')/100;$('cutval').textContent=num('cut')+'%';
 buckets=[[],[],[],[]];
 for(const r of test)buckets[(r.prob>=cut?0:2)+(r.rent>=model.threshold?0:1)].push(r);
 const [tp,fp,fn,tn]=buckets.map(a=>a.length);
 $('matrix').innerHTML=`<div class="metrics">${metric('精确率',tp+fp?pct(tp/(tp+fp)):'—')}${metric('召回率',pct(tp/(tp+fn)))}${metric('AUC',auc.toFixed(4))}</div><div class="matrix">${buckets.map((a,i)=>`<button data-cell="${i}" class="${i===1||i===2?'warm':''}" ${a.length?'':'disabled'}>${labels[i]}<b>${a.length}</b></button>`).join('')}</div>
 <div class="tip">${tp+fp} 条提醒中，${tp} 条实际为高报价，${fp} 条是误报。实际高报价共 ${tp+fn} 条，漏掉 ${fn} 条。</div><p class="note">点击上方格子查看房源。提高门槛通常减少误报、增加漏报。AUC 衡量概率排序能力，不随提醒门槛改变。</p>`;
 if(!buckets[chosen].length)chosen=buckets.findIndex(a=>a.length);pos=0;example();
}
function example(){
 const r=buckets[chosen][pos];
 $('exampleTitle').textContent=labels[chosen]+'样本 · '+r.community;
 $('other').disabled=buckets[chosen].length<2;
 document.querySelectorAll('[data-cell]').forEach((x,i)=>x.classList.toggle('active',i===chosen));
 $('example').innerHTML=`<p>${r.market} · ${r.rooms} 室 1 厅 · ${r.area_m2} ㎡　｜　挂牌 ${money(r.rent)}，估价 ${money(r.pred)}，高报价概率 ${pct(r.prob)}。</p>
 <p class="note">模拟门槛 ${num('cut')}%，${chosen<2?'触发':'未触发'}提醒。实际挂牌价${r.rent>=model.threshold?'达到':'未达到'} 4,000 元。估价页仍使用 35% 门槛。</p>`;
}
$('matrix').onclick=e=>{const b=e.target.closest('[data-cell]');if(b){chosen=Number(b.dataset.cell);pos=0;example();$('exampleTitle').scrollIntoView({block:'nearest'})}};
$('other').onclick=()=>{pos=(pos+1)%buckets[chosen].length;example()};
$('inspect').onclick=()=>openRow(buckets[chosen][pos]);
$('cut').oninput=inspectThreshold;
document.querySelectorAll('[data-cut]').forEach(b=>b.onclick=()=>{$('cut').value=b.dataset.cut;inspectThreshold()});
refresh();openRow(paper,false);inspectModels();inspectThreshold();route();


const checks=[
 ['面积超出 86 ㎡','核实后保留并标记',r=>r.area_flag],
 ['未说明楼层','单列为“未标”',r=>r.floor_band==='未标'],
 ['板块不一致','以实际挂牌板块为准',r=>r.market!==r.search_area],
 ['小区名带宣传前缀','清理后统一分组',r=>r.corrected_name],
 ['同组相似挂牌','主分析保留，另做留一对照',r=>r.similar]
];
$('clean').innerHTML=checks.map(([a,b,fn])=>`<div class="auditrow"><span>${a}</span><b>${rows.filter(fn).length} 条</b><small>${b}</small></div>`).join('');
const reviewed=rows.map(r=>({r,flags:checks.flatMap(([name,,test],i)=>test(r)?[i]:[])}))
 .sort((a,b)=>a.r.source_row-b.r.source_row);
const combinations=new Set(similarRows.map(r=>r.first_row)).size;
$('similarRule').textContent=`同一小区或地址组内，户型、面积、月租、楼层段和总楼层记录均相同的挂牌共 ${similarRows.length} 条，分属 ${combinations} 个组合。缺少室号，无法确认是否为同一套房。主分析保留 ${formatCount(rows.length)} 条挂牌。对照时每个组合只计原表行号最小的那条，共少计 ${rows.length-keptRows.length} 条，剩余 ${formatCount(keptRows.length)} 条。`;
function compareBudget(){
 const budget=num('compareBudget'), lines=[], changes=[];
 for(const fee of [0,200])for(const rooms of [1,2]){
   const stats=[rows,keptRows].map(pool=>{
     const items=pool.filter(r=>r.rooms===rooms),n=items.filter(r=>per(r)+fee<=budget).length;
     return {rate:n/items.length,cell:`${n} / ${items.length}（${budgetPct(n/items.length)}）`};
   });
   const diff=100*(stats[1].rate-stats[0].rate);
   changes.push(Math.abs(diff));
   lines.push(`<tr><td>${rooms===1?'一居独住':'两居均摊'}</td><td>${fee} 元</td><td>${stats[0].cell}</td><td>${stats[1].cell}</td><td>${diff>0?'+':''}${diff.toFixed(2)} 个百分点</td></tr>`);
 }
 $('compareRows').innerHTML=lines.join('');
 $('compareSummary').textContent=`每人月预算 ${formatCount(budget)} 元时，以上四种情形的占比变化最大为 ${Math.max(...changes).toFixed(2)} 个百分点。`;
}
$('compareBudget').onchange=compareBudget;compareBudget();
$('showSimilar').onclick=()=>{
 $('flag').value='4';$('auditSize').value='all';audit();
 $('auditPanel').scrollIntoView({block:'start'});$('flag').focus({preventScroll:true});
};
function audit(){
 const type=$('flag').value,size=$('auditSize').value;
 const list=reviewed.filter(({flags})=>type==='all'||(type==='marked'?flags.length>0:flags.includes(Number(type))));
 const visible=size==='all'?list:list.slice(0,Number(size));
 const count=n=>n.toLocaleString('zh-CN');
 $('audit').innerHTML=`<p class="note" role="status">共 ${count(list.length)} 条，已显示 ${count(visible.length)} 条。按原表行号排序，同一条挂牌的多个标记合并显示。</p>
 <div class="tablewrap" tabindex="0" role="region" aria-label="清洗明细，可滚动查看"><table><thead><tr><th>原表行号</th><th>小区</th><th>核查标记</th><th>搜索板块</th><th>挂牌板块</th><th>面积</th><th>楼层段</th>${type==='4'?'<th>总楼层</th><th>户型</th><th>整套月租</th><th>留一对应原表行</th>':''}<th>分组</th></tr></thead><tbody>${visible.map(({r,flags})=>`<tr>${[r.source_row,r.community,flags.map(i=>checks[i][0]).join('、')||'无',r.search_area,r.market,r.area_m2+' ㎡',r.floor_band,...(type==='4'?[r.floors_total??'未标',r.rooms===1?'一居':'两居',money(r.rent),r.first_row+(r.source_row===r.first_row?'（保留）':'')]:[]),r.group].map((v,i)=>'<td'+(i===2?' class="flagText"':'')+'>'+esc(v)+'</td>').join('')}</tr>`).join('')}</tbody></table></div>`;
}
$('flag').onchange=$('auditSize').onchange=audit;audit();
function scatter(n){
 const sample=rows.filter(r=>!n||r.rooms===n), x=a=>65+(a-10)*4.5,y=v=>285-(v-1500)*.085;
 const meanX=avg(sample.map(r=>r.area_m2)),meanY=avg(sample.map(r=>r.rent));
 const sum=fn=>sample.reduce((s,r)=>s+fn(r.area_m2-meanX,r.rent-meanY),0);
 const corr=sum((a,b)=>a*b)/Math.sqrt(sum(a=>a*a)*sum((a,b)=>b*b));
 const prices=sample.map(r=>r.rent).sort((a,b)=>a-b);
 const med=(prices[Math.floor((prices.length-1)/2)]+prices[Math.floor(prices.length/2)])/2;
 document.querySelectorAll('[data-type]').forEach(b=>b.classList.toggle('on',+b.dataset.type===n));
 $('scatter').innerHTML=`<div class="metrics">${metric('挂牌条数',sample.length)}${metric('月租中位数',money(med))}${metric('相关系数 r',corr.toFixed(3))}</div>
 <svg viewBox="0 0 640 332" style="width:100%" role="img" aria-label="面积与挂牌月租散点图" font-size="15" fill="#46605c">
 ${[1500,2000,2500,3000,3500,4000,4500].map(v=>`<path d="M65 ${y(v)}H610" stroke="#d9e5e2"/><text x="54" y="${y(v)+5}" text-anchor="end">${v}</text>`).join('')}
 ${[20,40,60,80,100,120].map(v=>`<text x="${x(v)}" y="308" text-anchor="middle">${v}</text>`).join('')}
 <text x="12" y="13">元/月</text><text x="585" y="308">㎡</text>
 ${sample.map(r=>`<circle cx="${x(r.area_m2)}" cy="${y(r.rent)}" r="3.4" opacity=".48" fill="${r.rooms===1?'#00746b':'#ce641d'}"><title>${esc(r.community)}　${r.area_m2}㎡　${r.rent}元</title></circle>`).join('')}
 <path d="M${x(86)} 23V285" stroke="#805c42" stroke-width="2" stroke-dasharray="5 5"/><text x="${x(86)+6}" y="19">86 ㎡</text>
 <text x="232" y="328" fill="#00746b">● 一居</text><text x="324" y="328" fill="#b1531b">● 两居</text></svg>`;
 $('readout').textContent=['一居和两居合在一起看，面积与租金正相关。切换户型后，可以看到二者的差别。','一居面积越大，挂牌月租总体越高，但相同面积下报价仍有明显差异。','两居的线性相关很弱。68 条两居的月租恰好为 4,500 元，样本价格上限可能压缩了租金差异。'][n];
}
document.querySelectorAll('[data-type]').forEach(b=>b.onclick=()=>scatter(+b.dataset.type));scatter(0);
