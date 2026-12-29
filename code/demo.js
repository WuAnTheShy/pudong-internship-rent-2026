function rSource(r){return r.source&&r.source!=='main'?monthFor(r.source)+' · '+titles[r.source]+' · 仅供对照 '+r.id:''}
const paper={market:'川沙',rooms:2,area_m2:65,floor_band:'中层',elevator:1,metro:1,south:1,rent:paper_quote,community:'川沙两居室',split:'论文示例'};
// 与论文估价误差分析中的唐镇一居对应。只展示实际满足当前漏报条件的测试挂牌。
const cutoffText=pct(model.cutoff).replace('.0%','%');
const missed=test.filter(r=>r.rent>=model.threshold&&r.prob<model.cutoff);
const missedCase=missed.find(r=>r.source_row===1113)??missed.find(r=>
 r.area_m2>=model.area_range[0]&&r.area_m2<=model.area_range[1]&&model.coverage[r.market+'|'+r.rooms]);
let editingPrice=false;
function openRow(r,move=true){
 current=r;
 if(!r)return;
 if(r.id){recent=[r.id,...recent.filter(id=>id!==r.id)].slice(0,8);persist()}
 if(r===paper&&move){
  for(const [k,v] of Object.entries({months:3,cycle:1,deposit:1,moving:0,agency:0,capital:''}))$(k).value=v;
 }
 $('fee').value=r===paper?fees.at(-1):$('reserve').value;
 $('fee').dataset.detail=$('fee').value;
 $('facts').textContent=[r.detail,r.year?'建成年代 '+r.year:'',r.subway,r.flags?.join('、'),r.evidence].filter(Boolean).join(' · ');
 restoreRow();
 if(move)go('estimate');
}
function restoreRow(){
 editingPrice=false;
 const r=current;
 const outside=Boolean(r.source&&r.source!=='main');
 $('estimatorChoice').hidden=outside;
 $('estimator').value=r===paper?'paper':'boost';
 $('estimateKicker').textContent=r.source==='beike'?'原始挂牌 · 个人支出':outside?'原始挂牌 · 同平台回归 · 个人支出':'整套月租估价 · 高报价提醒 · 个人支出';
 $('market').innerHTML=choices(outside?[r.market]:marketsOf(rows));
 $('rooms').innerHTML=outside?`<option value="${r.rooms}">${r.rooms}室${r.halls}厅</option>`:'<option value="1">一室一厅</option><option value="2">两室一厅</option>';
 for(const field of $('features').elements)field.disabled=outside;
 $('featureNote').textContent=outside?'本条使用原记录。未标注的标签不能推断为没有相应设施。':'修改条件后按新房源估价，原报价不再沿用。';
 $('recommend').textContent=outside?'按此比例查看同区域同室数挂牌':'按此比例查看同板块同户型';
 for(const key of ['market','rooms','elevator','south','metro']){
   if($(key).type==='checkbox')$(key).checked=Boolean(r[key]);else $(key).value=r[key];
 }
 $('area').value=r.area_m2;$('floor').value=r.floor_band;$('quote').value=r.rent;
 $('share').value=r===paper||!validPlan()?100/r.rooms:+(fraction(r)*100).toFixed(2);
 mode='actual';estimate();
}
$('restore').onclick=()=>{
 const sameLayout=num('rooms')===current.rooms,share=$('share').value;
 restoreRow();
 if(sameLayout){$('share').value=share;cost()}
};
function originalFeatures(){
 return Object.entries(config()).every(([key,val])=>(current[key]??0)===val);
}
function describeQuote(valid){
 const same=originalFeatures(),original=same&&valid&&num('quote')===current.rent;
 const paperMode=current===paper,missMode=current===missedCase;
 const fixed=original&&(paperMode||missMode)&&!editingPrice;
 updateSave();
 $('facts').hidden=!same;
 const source=rSource(current)|| (paperMode?'论文第 7.1 节 · 三个月预算模拟':
   `原表第 ${current.source_row} 行 · ${current.split==='仅描述'?'仅供查询与预算':current.split+'集'}`);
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
     '本例假设月租 '+money(paper_quote)+'，系统已带入，无需填写。两人均摊各付 '+money(paper_quote/2)+'，个人预算可在“预算选房”调整。':
     '系统先根据房源条件预测，再对照原广告的报价判断是否漏报。';
 }
 $('quoteLabel').textContent=(current.verified_type===false?'广告报价，计价单位待核实':original&&!editingPrice&&!paperMode?'原广告整套挂牌价':'当前房源的整套报价')+'（元 / 月，可留空）';
 return original?(paperMode?'案例报价':'挂牌价'):'手填报价';
}
$('tryPrice').onclick=()=>{
 editingPrice=true;cost();
 $('quote').focus();$('quote').select();
};
$('case').onclick=()=>openRow(paper);
$('misscase').disabled=!missedCase;
$('misscase').onclick=()=>{if(missedCase)openRow(missedCase)};
const hitCase=test.find(r=>r.market==='张江'&&r.rooms===2&&r.prob>=model.cutoff&&r.rent>=model.threshold);
$('highcase').disabled=!hitCase;
$('highcase').onclick=()=>openRow(hitCase);
$('back').onclick=()=>go(lastView);
$('recommend').onclick=()=>{
 if(!$('terms').reportValidity())return;
 const whole=current.id&&$('source').value==='pudong';
 const verified=$('verifiedOnly').checked;
 switchSource(whole?'pudong':current.source||'main');
 $('verifiedOnly').checked=verified&&!$('verifiedFilter').hidden;
 $('reserve').value=$('fee').value;
 $('region').value=$('market').value;kind=num('rooms');
 $('splitMode').value='custom';$('fraction').value=$('share').value;
 $('within').checked=true;onlySaved=false;refresh();persist();go('find');
};
$('print').onclick=()=>window.print();
$('area').min=model.area_range[0];$('area').max=model.area_range[1];
function config(){
 const r={market:$('market').value,rooms:num('rooms'),area_m2:num('area'),floor_band:$('floor').value};
 for(const k of ['elevator','south','metro'])r[k]=Number($(k).checked);return r;
}
function curve(r,s,bundle){
 if(!s||s.max<=s.min)return '';
 const points=Array.from({length:81},(_,i)=>s.min+(s.max-s.min)*i/80);
 const rent=a=>evaluateApartment(bundle,{...r,area_m2:a}).rent;
 const vals=points.map(rent),lo=Math.floor((Math.min(...vals)-15)/100)*100,hi=Math.ceil((Math.max(...vals)+15)/100)*100;
 const X=a=>64+(a-s.min)/(s.max-s.min)*400,Y=y=>122-(y-lo)/(hi-lo)*102;
 const path=points.map((a,i)=>i&&bundle.boost?'H'+X(a).toFixed(2)+'V'+Y(vals[i]).toFixed(2):
  (i?'L':'M')+X(a).toFixed(2)+' '+Y(vals[i]).toFixed(2)).join('');
 const inside=r.area_m2>=s.min&&r.area_m2<=s.max;
 return `<svg class="curve" viewBox="0 0 500 152" role="img" aria-label="其余条件不变时，面积与整套月租估价的关系" fill="#706254" font-size="13">${[lo,(lo+hi)/2,hi].map(v=>`<path d="M64 ${Y(v)}h400" stroke="#eee7df"/><text x="55" y="${Y(v)+5}" text-anchor="end">${money(v)}</text>`).join('')}
 <path d="${path}L464 122H64Z" fill="#fbefd9"/><path d="${path}" stroke="#ad5806" fill="none" stroke-width="3"/>
 ${inside?`<line x1="${X(r.area_m2)}" x2="${X(r.area_m2)}" y1="${Y(result.rent)}" y2="122" stroke="#be6a26" stroke-dasharray="4 3"/><circle cx="${X(r.area_m2)}" cy="${Y(result.rent)}" r="6" fill="#8b4608" stroke="white" stroke-width="2"/>`:''}
 ${[s.min,(s.max+s.min)/2,s.max].map(a=>`<text x="${X(a)}" y="144" text-anchor="middle">${+a.toFixed(1)} ㎡</text>`).join('')}</svg>`;
}
$('estimator').onchange=estimate;
function estimate(){
 const r=config();result=null;
 const [lo,hi]=model.area_range;
 const externalOnly=current.source&&current.source!=='main';
 const known=Object.keys(model.coverage).some(k=>k.startsWith(r.market+'|'));
 if(!externalOnly&&(!$('features').checkValidity()||!known)){
  const reason=!known?'当前板块样本不足，仅支持按报价计算支出。':`实时估价仅支持 ${lo} 至 ${hi} ㎡。超出范围时仍可按挂牌价计算预算。`;
  $('output').innerHTML=`<h2>暂不估价</h2><p class="tip warn">${reason}</p>`;
 }else if(current.source==='beike'){
  $('output').innerHTML='<h2>仅按挂牌价核算</h2><p class="note">贝壳外部快照仅有 '+external.beike.length+' 条，按小区留出检验时，回归误差高于均价基线。这里仅提供报价和个人支出。</p>';
 }else if(externalOnly){
  const prediction=current.platform_pred;
  $('output').innerHTML=`<h2>同平台分组回归</h2><p class="note">外部快照按原挂牌价计算预算。下方仅回看模型对这一条的预测，不随手填报价改变。</p>
  <div class="grid2 kpis">${metric('原挂牌价',money(current.rent))}${metric('折外预测',money(prediction),'green')}</div>
  <p class="note">梯度提升模型，第 ${current.fold} 折。拟合时已排除本条及同组其他挂牌，绝对误差 ${money(Math.abs(prediction-current.rent))}。</p>`;

 }else{
  const enhanced=$('estimator').value==='boost';
  const bundle=enhanced?{...model,boost}:model;
  result=evaluateApartment(bundle,r);
  result.alternative=evaluateApartment(enhanced?model:{...model,boost},r).rent;
  const stats=decision.live.test[enhanced?2:0];
  const s=result.support,band=decision.interval,mid=evaluateApartment({...model,ols:band.ols},r).rent;
  const peak=!enhanced&&model.turning_area_m2;
  let caution=(!s||r.area_m2<s.min||r.area_m2>s.max)?'超出同板块同户型的样本面积范围。':'';
  if(peak&&r.area_m2>peak)caution+=`面积已超过曲线峰值 ${peak.toFixed(1)} ㎡。样本有价格上限，曲线回落不能解释为大户型更便宜。`;
  $('output').innerHTML=`<div class="grid2 kpis">${metric(enhanced?'增强月租估价':'论文月租估价',money(result.rent),'green')}${metric('达到 '+money(model.threshold)+' 的概率',pct(result.prob),result.high?'warn':'')}</div>
  <p class="note">同样条件下，${enhanced?'论文':'增强'}估价为 ${money(result.alternative)}。当前模型在 ${decision.live.count} 条留出挂牌上的 R² 为 ${stats.r2.toFixed(3)}，平均绝对误差 ${money(stats.mae)} / 月。</p>
  <div class="tip ${result.high?'warn':''}">${result.high?'触发高报价提醒，建议核实整套租金。':'未触发高报价提醒，仍需核实挂牌价。'}<br><small>预测概率达到 ${cutoffText} 时提醒。个人预算不影响预测。</small></div>
  <h3>论文回归的 ${pct(band.target)} 分组预测区间 <span>${money(Math.floor(mid-band.radius))} – ${money(Math.ceil(mid+band.radius))}</span></h3>
  <small>另用 ${band.fit} 条挂牌拟合区间中心，按 ${band.calibration_groups} 个验证组的最大误差校准。留出组整组覆盖 ${pct(band.observed)}，个别房源仍可能超出区间。</small>
  <h3>面积变化对估价的影响</h3>${curve(r,s,bundle)}<small>${esc(r.market)}同户型原开发集 ${s?s.n:0} 条。${enhanced?'树模型按面积分段估价，台阶只表示模型分段。':''}</small>
  ${caution?'<div class="tip warn">'+caution+'请优先依据实际报价。</div>':''}`;
 }
 $('peers').textContent=result?comparison(r):'';
 cost();
}
function comparison(r){
 const near=rows.filter(x=>x!==current&&x.market===r.market&&x.rooms===r.rooms&&Math.abs(x.area_m2-r.area_m2)<=5);
 const unique=[...new Map(near.map(x=>[x.first_row||x.source_row,x])).values()];
 if(!unique.length)return '排除原记录后，无同板块、同户型且面积相差不超过 5 ㎡ 的挂牌。';
 const prices=unique.map(x=>x.rent).sort((a,b)=>a-b);
 const median=(prices[Math.floor((prices.length-1)/2)]+prices[Math.floor(prices.length/2)])/2;
 return `同板块同户型、面积差不超过 5 ㎡，排除原记录后共 ${near.length} 条。相似留一后 ${prices.length} 条，来自 ${new Set(unique.map(x=>x.group)).size} 组。中位数 ${money(median)}，范围 ${money(prices[0])} – ${money(prices.at(-1))}。${prices.length<5?'样本较少，请另行核价。':''}`;
}
function cost(){
 const field=$('quote'),valid=field.value!==''&&field.checkValidity(),q=num('quote');
 const invalid=field.validity.badInput||(!valid&&field.value!=='');
 const label=describeQuote(valid);
 // 价格在界面和预算中均以分为单位，模型检验仍使用未舍入的预测。
 const predicted=result?cents(result.rent)/100:null;
 if(!valid)mode=result?'predicted':null;
 else if(!result||!mode)mode='actual';
 for(const [id,title,value] of [['actual',valid?'按'+label:'按挂牌价',valid?q:null],['predicted','按模型估价',predicted]]){
   const btn=$(id);
   btn.disabled=value===null;btn.classList.toggle('on',mode===id);btn.setAttribute('aria-pressed',String(mode===id));
   btn.innerHTML=title+'<span>'+(value===null?(id==='actual'?'未填写':'暂不可用'):money(value))+'</span>';
 }
 const priceDiff=valid&&result?predicted-q:null;
 const mismatch=valid&&result&&((q>=model.threshold)!==result.high);
 let gap=valid?label+(q>=model.threshold?'已达到高报价标准。':'低于 '+money(model.threshold)+'。'):'';
 if(priceDiff!==null)gap+=Math.abs(priceDiff)<.005?'与模型估价一致。':`模型估价比${label}${priceDiff>0?'高':'低'} ${money(Math.abs(priceDiff))}。`;
 if(label==='案例报价'){
   gap=`案例报价只用于算支出，不参与模型预测。这个模拟情景不计入测试集。`;
 }else if(label==='挂牌价'&&current===missedCase){
   gap=`模型漏报了这套房。报价达到 ${money(model.threshold)}，预测概率 ${pct(result.prob)} 却低于 ${cutoffText}。这是测试集 ${missed.length} 条漏报之一。`;
 }else if(mismatch){
   gap+=label==='手填报价'?'试算价格与模型提醒不一致，不影响测试统计。':
     result.high?'模型发出提醒，属于误报。':'模型未发出提醒，属于漏报。';
 }
 if(current.source&&current.source!=='main'&&valid){
  gap=current.verified_type===false?'未附整租原文。请确认报价是整套租金，再按个人比例测算。':'按挂牌价核算个人支出，具体租期与计价方式请另行确认。';
 }
 if(invalid)gap='请输入有效的正数挂牌价（1–999,999 元）。'+(result?'也可以清空后使用模型估价。':'');
 else if(!valid)gap=result?'未填写当前房源的报价，已切换为按模型估价测算。':'当前条件无法估价。请填写有效的整套挂牌价后计算预算。';
 $('gap').innerHTML=`<div class="tip ${invalid||current.verified_type===false||!valid||result&&label!=='案例报价'&&(mismatch||q>=model.threshold)?'warn':''}">${gap}</div>`;
 const rent=mode==='actual'?q:predicted;
 const basis=mode==='actual'?label:'模型估价';
 const note=label==='案例报价'?
    (mode==='actual'?'下方按论文设定的月租核算支出。':'当前按估价模拟，切回“按案例报价”可复现论文预算。'):
    mode==='actual'?'已知报价时优先用它做预算。':
    valid?'当前按模型估价模拟。已知报价时，建议切回左侧报价。':'当前按新条件估算整套月租，拿到报价后可在上方填入。';
 $('basis').textContent=invalid||rent===null?'暂无可用租金。':note;
 if(rent===null||!$('terms').checkValidity()||invalid){
   $('cost').innerHTML='<p class="tip warn">'+(invalid||rent===null?gap:'请检查租期和费用。个人承担比例须大于 0 且不超过 100%，租期为 1 至 120 个整月。')+'</p>';
   $('print').disabled=true;return;
 }
 $('print').disabled=false;
 const part=num('share')/100,b=cap(),c=costFor(rent,part);
 const diff=b===null?null:cents(c.monthly)-b*100;
 const other=mode==='predicted'&&diff!==null?costFor(cents(result.alternative)/100,part).monthly:null;
 const disagree=other!==null&&(other<=b)!==(diff<=0);
 let balance='';
 if(b!==null){
  const remaining=cents(b)-cents(num('fee'));
  if(remaining<0)balance='附加费已超过个人月预算 '+money(-remaining/100)+'，请先调整附加费或预算。';
  else balance=diff>0?'每月超出 '+money(diff/100)+'。按当前分摊比例，整套月租上限为 '+money(Math.floor(remaining/part)/100)+'。':
      diff===0?'含附加费后刚好用完预算。':'每月还剩 '+money(-diff/100)+'。';
 }
 if(priceDiff!==null&&Math.abs(priceDiff*part)>=.005){
  $('basis').innerHTML=`<strong>按模型估价，每人每月比按${label}${priceDiff>0?'多':'少'} ${money(Math.abs(priceDiff)*part)}。</strong> ${note}`;
 }
 const fixed=oneTime(),prepaid=Math.min(num('months'),num('cycle'));
 const upper=result?evaluateApartment({...model,ols:decision.interval.ols},config()).rent+decision.interval.radius:null;
 const risk=mode==='predicted'&&diff!==null&&diff<=0&&upper*part+num('fee')>b;
 $('cost').innerHTML=`<div class="metrics">${metric('个人每月支出',money(c.monthly),'green')}${metric(num('months')+' 个月净支出（不含押金）',money(c.period))}${metric('签约需备（含押金）',money(c.initial))}</div>
 <p>按${basis} ${money(rent)} × ${num('share')}% = 个人月租 ${money(c.personal)}，每月另付 ${money(num('fee'))}。</p>
 ${b===null?'<p class="warn">请检查个人月预算。</p>':`<p class="tip ${diff>0||risk||disagree?'warn':''}">个人月预算 ${money(b)}。${balance}${disagree?' 另一模型估计个人月支出为 '+money(other)+'，两种估价的预算判断不同，请先核实报价。':risk?' 按论文区间上限可能超支，建议先核价。':''}</p>`}
 <h3>签约当天</h3>${stacked([['预付 '+prepaid+' 个月租金',c.personal*prepaid],['可退押金',c.held],['首月附加费',num('fee')],['一次性费用',fixed]])}
 <p class="tip ${$('capital').value&&num('capital')<c.initial?'warn':''}">${cashHint(c)}</p>
 <p class="note">附加费按月付，一次性费用含中介和搬家，押金假设全额退还。请确认短租条件、付款周期、通勤时间及水电计价。</p>`;
}
function oneTime(){return (cents(num('agency'))+cents(num('moving')))/100}
function costFor(rent,part){return expenses(rent,part,num('months'),num('fee'),num('deposit'),num('cycle'),oneTime())}
function cashHint(c){
 if(!$('capital').value)return '填入启动资金后可查看签约资金缺口。';
 const left=cents(num('capital'))-cents(c.initial);
 return left>=0?'签约后剩余 '+money(left/100):'签约还差 '+money(-left/100);
}
function stacked(parts){
 const total=parts.reduce((sum,[,v])=>sum+v,0);
 return '<div class="stack">'+parts.map(([,v],i)=>`<i class="ink${i}" style="width:${total?100*v/total:0}%"></i>`).join('')+
 '</div><div class="key">'+parts.map(([k,v],i)=>`<span><i class="ink${i}"></i>${k} ${money(v)}</span>`).join('')+'</div>';
}
$('features').oninput=e=>{
 if(e.target.id==='rooms')$('share').value=$('splitMode').value==='custom'&&validPlan()?num('fraction'):100/num('rooms');
 // 原报价只对应原条件。变更房源时不得把旧价格当作新挂牌价。
 const same=originalFeatures();
 editingPrice=false;
 $('quote').value=same?current.rent:'';
 mode=same?'actual':'predicted';estimate();
};
$('quote').oninput=()=>{mode='actual';cost()};
$('terms').oninput=e=>{
 if(e.target.closest('#bill'))return;
 if(location.hash==='#compare'){
  if($('fee').checkValidity()){$('reserve').value=$('fee').value;refresh()}
  compareCosts();
 }else cost();
 if(current!==paper||location.hash==='#compare')persist();
};
for(const id of ['actual','predicted'])$(id).onclick=()=>{mode=id;cost()};

$('bill').innerHTML=['水电燃气','网络','通勤','其他'].map(name=>`<label>${name}（元）<input type="number" min="0" max="99999" step="0.01" placeholder="0"></label>`).join('');
$('applyBill').onclick=()=>{
 const inputs=[...$('bill').querySelectorAll('input')];
 if(!inputs.every(el=>el.reportValidity()))return;
 const total=inputs.reduce((n,el)=>n+cents(Number(el.value)),0)/100;
 if(total>99999){$('billHint').textContent='合计金额超出上限。';return}
 $('fee').value=total;$('fee').dispatchEvent(new Event('input',{bubbles:true}));
 $('billHint').textContent='已填入 '+money(total);
};

function renderCompare(){
 $('favCount').textContent=saved.size+' 条';
 $('savedRows').innerHTML=[...saved].map(id=>{
  const r=all.get(id);
  return `<div class="savedItem"><label><input type="checkbox" data-pick="${esc(id)}" ${selected.has(id)?'checked':''}> ${esc(r.community)} · ${r.area_m2}㎡<small>${titles[r.source]} · ${monthFor(r.source)} · ${r.verified_type===false?'待核实':'整套'} ${money(r.rent)}</small></label><button class="link" data-jump="${esc(id)}">查看</button><button class="link" data-remove="${esc(id)}">移除</button></div>`;
 }).join('')||'<p class="note">在房源清单点亮爱心，即可在这里对比不同方案。</p>';
 $('compareMessage').textContent=selected.size===4?'已选满四条，取消一条后可更换。':'';
 $('recent').innerHTML=recent.map(id=>`<button data-jump="${esc(id)}">${esc(all.get(id).community)} · ${money(all.get(id).rent)}</button>`).join('')||'<p class="note">还没有浏览记录。</p>';
 $('resetCompare').disabled=!selected.size;$('forget').disabled=!recent.length;
 compareCosts();
}
function compareCosts(){
 $('compareBox').hidden=!selected.size;
 if(!selected.size)return;
 if(!$('terms').checkValidity()||!validPlan()){
  $('comparison').textContent='请检查预算、个人承担比例、租期和费用。';return;
 }
 const list=[...selected].map(id=>all.get(id));
 const costs=list.map(r=>costFor(r.rent,fraction(r)));
 const amounts=costs.map(c=>c.monthly);
 const lines=[
  ['来源',r=>monthFor(r.source)+' · '+titles[r.source]],
  ['板块与户型',r=>r.market+' · '+r.rooms+'室'+r.halls+'厅 · '+r.area_m2+' ㎡'],
  ['整套月租',r=>money(r.rent)],['个人分摊',r=>pct(fraction(r))],
  ['个人月支出',(_,c)=>money(c.monthly)],
  ['每月余量',(_,c)=>money((cents(cap())-cents(c.monthly))/100)],
  ['可退押金',(_,c)=>money(c.held)],['签约需备',(_,c)=>money(c.initial)],
  ['租期净支出',(_,c)=>money(c.period)],
  ['预算判断',(_,c)=>c.monthly>cap()?'超出月预算':c.monthly===Math.min(...amounts)?'预算内 · 月支出最低':'预算内'],
  ['待核实',r=>r.flags?.join('、')||r.detail||'租期与实际报价']
 ];
 if($('capital').value)lines.push(['启动资金',(_,c)=>cashHint(c)]);
 $('comparison').innerHTML=`<p class="note">按预算选房页的分摊方式计算，个人月预算 ${money(cap())}。部分挂牌的整租方式仍需核实。</p><table><thead><tr><th>项目</th>${list.map(r=>`<th>${esc(r.community)}</th>`).join('')}</tr></thead><tbody>${lines.map(([title,fn])=>`<tr><th>${title}</th>${list.map((r,i)=>`<td>${esc(fn(r,costs[i]))}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
}
$('compare').onclick=e=>{
 const btn=e.target.closest('button');
 if(!btn)return;
 if(btn.dataset.jump)openRow(all.get(btn.dataset.jump));
 if(btn.dataset.remove)toggleSaved(all.get(btn.dataset.remove));
 if(btn.id==='forget'){recent=[];persist();renderCompare()}
 if(btn.id==='resetCompare'){selected.clear();persist();renderCompare()}
};
$('savedRows').onchange=e=>{
 const id=e.target.dataset.pick;
 if(e.target.checked&&selected.size>=4){e.target.checked=false;$('compareMessage').textContent='最多对比四套。请先取消一套。';return}
 if(e.target.checked)selected.add(id);else selected.delete(id);
 $('compareMessage').textContent='';$('resetCompare').disabled=!selected.size;persist();compareCosts();
};
bindFinder();
refresh();openRow(paper,false);route();
