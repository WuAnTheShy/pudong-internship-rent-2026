const $=id=>document.getElementById(id),num=id=>Number($(id).value);
const {model,boost,rows,folds,auc,cv_auc,decision,external,budgets,fees,paper_quote,splits,sample,reference_cutoff}=JSON.parse($('data').textContent);
const test=rows.filter(r=>r.split==='测试');
const money=x=>'¥'+x.toLocaleString('zh-CN',{maximumFractionDigits:2}),pct=x=>(100*x).toFixed(1)+'%',avg=a=>a.reduce((s,x)=>s+x,0)/a.length;
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const metric=(name,v,css='')=>`<div class="metric ${css}"><small>${name}</small><b>${v}</b></div>`;
const sources={main:rows,more:external.more,fang:external.fang,beike:external.beike};
const titles={main:'安居客 · 论文样本',more:'安居客 · 扩展',fang:'房天下',beike:'贝壳',pudong:'浦东全平台'};
const formatCount=n=>n.toLocaleString('zh-CN'),budgetPct=x=>(100*x).toFixed(2)+'%';
const similarRows=rows.filter(r=>r.similar);
const keptRows=rows.filter(r=>!r.similar||r.source_row===r.first_row);
const all=new Map();
for(const [source,items] of Object.entries(sources)){
 for(const item of items){
  item.source=source;
  item.halls??=1;
  all.set(item.id,item);
 }
}
const pudong=[...all.values()];
const pools={pudong,...sources};
const marketsOf=items=>[...new Set(items.map(r=>r.market))].sort((a,b)=>a.localeCompare(b,'zh'));
const choices=arr=>arr.map(m=>`<option>${esc(m)}</option>`).join('');
const monthFor=()=>external.month.replace(/-(\d+)/,(_,m)=>' 年 '+Number(m)+' 月');
const keyName='pudong-rent-202606';
const shareFields=['budget','reserve','splitMode','fraction','months','cycle','deposit','agency','moving','capital'];
const heart='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21C9.5 18.7 1.8 13 1.8 7.9A5.5 5.5 0 0 1 12 5.3a5.5 5.5 0 0 1 10.2 2.6C22.2 13 14.5 18.7 12 21Z"/></svg>';
let page=1, filtered=[], current, mode='actual',result,lastView='find',kind=0,keepOnly=false,onlySaved=false;
let saved=new Set(),recent=[],selected=new Set();
function storageError(){
 $('storageNote').hidden=false;
 $('storageNote').textContent='本地存储不可用，收藏和偏好仅保留到关闭页面。';
}
function restorePrefs(){
 try{
  const pref=JSON.parse(localStorage.getItem(keyName)||'{}');
  const ids=arr=>Array.isArray(arr)?arr.filter(id=>all.has(id)):[];
  saved=new Set(ids(pref.saved));recent=ids(pref.recent).slice(0,8);
  selected=new Set(ids(pref.selected).filter(id=>saved.has(id)).slice(0,4));
  for(const id of shareFields){
   const el=$(id),value=pref.values?.[id],original=el.value;
   if(typeof value==='string'){
    el.value=value;
    if(!el.checkValidity()||(!el.value&&id!=='capital'))el.value=original;
   }
  }
 }catch{storageError()}
}
function persist(){
 const values={};
 for(const id of shareFields)if($(id).checkValidity())values[id]=$(id).value;
 try{localStorage.setItem(keyName,JSON.stringify({saved:[...saved],recent,selected:[...selected],values}))}
 catch{storageError()}
}
function route(){
 const id=['find','estimate','compare','check','study'].includes(location.hash.slice(1))?location.hash.slice(1):'find';
 for(const el of document.querySelectorAll('main>section'))el.hidden=el.id!==id;
 for(const a of document.querySelectorAll('nav a')){
  a.classList.toggle('on',a.hash==='#'+id);
  if(a.classList.contains('on'))a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');
 }
 if(id!=='estimate')lastView=id;
 $('back').textContent=({check:'返回检验',compare:'返回收藏',study:'返回分析'})[lastView]||'返回选房';
 // 两个页面共用一份付款条件，保留各自的个人附加费。
 const comparing=id==='compare';
 if(comparing!==($('terms').parentNode===$('compareTerms'))){
  if(comparing){$('fee').dataset.detail=$('fee').value;$('fee').value=$('reserve').value}
  else $('fee').value=$('fee').dataset.detail;
  $(comparing?'compareTerms':'detailTerms').append($('terms'));
  $('shareLabel').hidden=comparing;
  $('share').disabled=comparing;
 }
 if(comparing)renderCompare();
 if(id==='estimate'&&current)cost();
 scrollTo(0,0);
}
function go(id){if(location.hash==='#'+id)route();else location.hash=id}
window.onhashchange=route;
function cap(){return $('budget').checkValidity()?num('budget'):null}
function fraction(r){return $('splitMode').value==='auto'?1/r.rooms:num('fraction')/100}
function validPlan(){
 return cap()!==null&&$('reserve').checkValidity()&&($('splitMode').value==='auto'||$('fraction').checkValidity());
}
function personalCost(r){
 return validPlan()?expenses(r.rent,fraction(r),1,num('reserve'),0).monthly:null;
}
function building(index){
 const blocks=[[[17,19,36,42],[53,10,19,51]],[[14,24,19,37],[33,12,26,49],[59,24,19,37]],[[24,12,24,49],[48,19,20,42]],[[15,30,35,31],[50,13,24,48]]][index%4];
 const tree=x=>`<path d="M${x} 61v-6m-2 3a5 5 0 0 1-3-9 5.4 5.4 0 0 1 10 0 5 5 0 0 1-3 9"/>`;
 let lines='<path d="M2 61h88"/>'+tree(8)+tree(84);
 for(const [x,y,w,h] of blocks){
  lines+=`<rect x="${x}" y="${y}" width="${w}" height="${h}"/><path d="M${x} ${y+3}h${w}"/>`;
  const columns=Math.floor(w/9);
  for(let j=1;j<=columns;j++)for(let i=y+8;i<51;i+=10)
   lines+=`<rect x="${x+j*w/(columns+1)-1.6}" y="${i}" width="3.2" height="4.8"/>`;
 }
 return `<svg class="house" viewBox="-9 -5 110 79" aria-hidden="true">${lines}</svg>`;
}
function switchSource(source){
 $('source').value=source;
 const pool=pools[source],locations=marketsOf(pool);
 $('region').innerHTML='<option value="">全部板块</option>'+choices(locations);
 $('snapshot').textContent=monthFor()+'　/　浦东 '+formatCount(pudong.length)+' 条挂牌';
 const hasMissing=pool.some(r=>r.verified_type===false);
 $('sourceNote').textContent=source==='main'?'论文样本，按整套月租报价。':hasMissing?'部分房天下记录缺少整租原文，请先核实计价单位。':'原记录标为整租，需核实可租状态。';
 $('keepMode').hidden=source!=='main';
 $('verifiedFilter').hidden=!hasMissing;$('verifiedOnly').checked=false;
 $('geoOnly').disabled=!pool.some(r=>r.lat);
 keepOnly=false;kind=0;$('query').value='';$('geoOnly').checked=false;
}
function refresh(){
 const source=$('source').value;
 const pool=keepOnly?keptRows:pools[source];
 const reg=$('region').value,custom=$('splitMode').value==='custom';
 $('fractionBox').hidden=!custom;
 for(const id of ['allMode','keepMode']){
  const on=(id==='keepMode')===keepOnly;
  $(id).classList.toggle('on',on);$(id).setAttribute('aria-pressed',String(on));
 }
 $('onlySaved').setAttribute('aria-pressed',String(onlySaved));
 $('onlySaved').innerHTML=heart+'只看收藏';
 $('scope').textContent=(keepOnly?'每个相似组合保留首条。':'')+titles[source]+' · 筛选前 '+formatCount(pool.length)+' 条挂牌。'+
 '每月支出含个人附加费。同一房源可能重复挂牌，当前在租状态未知。';
 const b=cap(),ok=validPlan(),fee=num('reserve');
 $('berror').textContent=b===null?'请输入 0 至 99,999 之间的整数。':!$('reserve').checkValidity()?'附加费须为非负金额，最多两位小数。':!ok?'承担比例须在 0.01% 至 100% 之间。':fee>b?'附加费已超过月预算。':'';
 $('rentLimit').textContent=ok?'扣费后每人每月可付房租 '+money(Math.max(0,b-fee))+'。':'';
 if(b!==null){
  $('slide').max=Math.max(source==='fang'?10000:4500,b);
  $('slide').value=b;
  $('slide').style.setProperty('--progress',pct(b/Number($('slide').max)));
 }
 document.querySelectorAll('[data-budget]').forEach(btn=>btn.classList.toggle('on',b===Number(btn.dataset.budget)));
 const q=$('query').value.trim().toLowerCase();
 const verified=$('verifiedOnly').checked;
 const basic=pool.filter(r=>(!verified||r.verified_type!==false)&&(!onlySaved||saved.has(r.id))&&(!$('geoOnly').checked||r.lat)&&r.community.toLowerCase().includes(q));
 const group=basic.filter(r=>!reg||r.market===reg);
 // 排序、预算判断和区域排行共用本轮计算结果。
 const amounts=new Map(basic.map(r=>[r,ok?expenses(r.rent,custom?num('fraction')/100:1/r.rooms,1,fee,0).monthly:null]));
 const within=r=>ok&&amounts.get(r)<=b;
 const available=group.filter(r=>!$('within').checked||within(r));
 $('ways').innerHTML=[0,1,2].map(n=>{
  const count=available.filter(r=>!n||r.rooms===n).length, active=kind===n;
  return `<button data-way="${n}" class="${n?'way ':''}${active?'active':''}" aria-pressed="${active}"><span>${(custom?['全部','一居','两居']:['全部','一居独住','两居均摊'])[n]}</span><b class="big">${ok||!$('within').checked?count:'—'}</b></button>`;
 }).join('');
 const sort=$('sort').value;
 const rank=r=>sort==='total'?r.rent:sort==='size'?-r.area_m2:sort==='near'&&ok?Math.abs(b-amounts.get(r)):amounts.get(r);
 filtered=available.filter(r=>!kind||r.rooms===kind).sort((a,b)=>rank(a)-rank(b)||a.source_row-b.source_row);
 $('count').textContent='共 '+formatCount(filtered.length)+' 条';
 const counts=new Map();
 for(const r of basic)if((!kind||r.rooms===kind)&&within(r))counts.set(r.market,1+(counts.get(r.market)||0));
 const ranking=[...counts].sort((a,b)=>b[1]-a[1]).slice(0,3);
 $('areas').innerHTML=ranking.length?'<h3>预算内挂牌较多的区域</h3>'+ranking.map(([m,n])=>`<button data-town="${esc(m)}">${esc(m)}<span>${n} 条</span></button>`).join(''):'';
 const pages=Math.ceil(filtered.length/12);
 $('page').innerHTML=Array.from({length:pages},(_,i)=>`<option value="${i+1}">${i+1} / ${pages} 页</option>`).join('');
 $('pager').hidden=!pages;show(1);
 if(current&&location.hash==='#estimate')cost();
}
function show(n){
 page=Math.max(1,Math.min(n,Math.ceil(filtered.length/12)));
 const start=(page-1)*12;
 $('items').innerHTML=filtered.slice(start,start+12).map((r,i)=>{
  const price=personalCost(r),liked=saved.has(r.id);
  const tags=[$('source').value==='pudong'?titles[r.source].split(' · ')[0]:'',r.verified_type===false?'待核实整租':'',r.elevator?'有电梯':'',r.south?'含南向':'',r.subway|| (r.metro?'轨交标签':''),r.flags?'需复核':''].filter(Boolean);
  return `<article class="listing">${building(i)}<div class="about">
   <strong>${esc(r.community)}</strong><div>${esc(r.market)} · ${r.rooms}室${r.halls}厅 · ${r.area_m2}㎡${r.floor_band==='未标'?'':' · '+r.floor_band}</div>
   <div class="badges">${tags.map(t=>'<span>'+esc(t)+'</span>').join('')}</div></div>
   <div class="price ${price===null||price<=cap()?'':'over'}"><b>${price===null?'—':money(price)}</b> /月<small>${r.verified_type===false?'报价':'整套'} ${money(r.rent)}</small></div>
   <button class="save" data-save="${esc(r.id)}" aria-label="${liked?'取消收藏':'收藏'}${esc(r.community)}" aria-pressed="${liked}">${heart}</button>
   <button class="view" data-open="${i+start}" aria-label="查看${esc(r.community)}">查看 <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m9 5 7 7-7 7"/></svg></button></article>`
 }).join('')||`<p class="empty">没有匹配的挂牌。${onlySaved?'请切换数据来源或取消只看收藏。':'请调整预算或清除筛选条件。'}</p>`;
 $('range').textContent=`第 ${start+1}–${Math.min(start+12,filtered.length)} 条 · 每页 12 条`;
 $('prev').disabled=page<=1;$('next').disabled=page*12>=filtered.length;$('page').value=page;
}
function toggleSaved(r){
 if(saved.has(r.id)){saved.delete(r.id);selected.delete(r.id)}
 else{saved.add(r.id);if(selected.size<4)selected.add(r.id)}
 persist();
 const n=page;refresh();show(n);
 if(location.hash==='#compare')renderCompare();
 if(current)updateSave();
}
function updateSave(){
 $('saveCurrent').hidden=!current.id||!originalFeatures();
 $('saveCurrent').textContent=saved.has(current.id)?'取消收藏':'收藏原挂牌';
}
function flip(n){show(n);document.querySelector('.results').scrollIntoView()}
function bindFinder(){
 restorePrefs();
 const names={...titles,main:'安居客主样本',more:'安居客扩展'};
 $('source').innerHTML=Object.entries(pools).map(([key,list])=>`<option value="${key}">${names[key]} ${formatCount(list.length)}</option>`).join('');
 switchSource('pudong');
 $('quick').innerHTML=budgets.map(b=>`<button data-budget="${b}">${b}</button>`).join('');
 for(const id of ['region','within','budget','reserve','sort','query','fraction','splitMode','geoOnly','verifiedOnly'])$(id).oninput=()=>{refresh();persist()};
 $('source').onchange=()=>{switchSource($('source').value);refresh()};
 $('moreFilters').onclick=()=>{
  const state=$('budgetOptions').classList.toggle('expanded');
  $('moreFilters').setAttribute('aria-expanded',String(state));
  $('moreFilters').textContent=state?'收起筛选':'展开筛选';
 };
 for(const id of ['allMode','keepMode'])$(id).onclick=()=>{keepOnly=id==='keepMode';refresh()};
 $('onlySaved').onclick=()=>{onlySaved=!onlySaved;refresh()};
 $('areas').onclick=e=>{const btn=e.target.closest('[data-town]');if(btn){$('region').value=btn.dataset.town;refresh()}};
 $('slide').oninput=()=>{$('budget').value=num('slide');refresh();persist()};
 $('quick').onclick=e=>{if(e.target.dataset.budget){$('budget').value=e.target.dataset.budget;refresh();persist()}};
 $('ways').onclick=e=>{const x=e.target.closest('[data-way]');if(x){kind=Number(x.dataset.way);refresh()}};
 $('reset').onclick=()=>{
  onlySaved=false;$('budget').value=2000;$('reserve').value=0;$('fraction').value=50;
  $('splitMode').value='auto';$('within').checked=true;$('sort').value='per';switchSource($('source').value);refresh();persist();
 };
 $('page').onchange=()=>flip(num('page'));$('prev').onclick=()=>flip(page-1);$('next').onclick=()=>flip(page+1);
 $('items').onclick=e=>{
  const b=e.target.closest('[data-open]'),star=e.target.closest('[data-save]');
  if(b)openRow(filtered[b.dataset.open]);
  if(star)toggleSaved(all.get(star.dataset.save));
 };
 $('market').innerHTML=choices(marketsOf(rows));
 $('saveCurrent').onclick=()=>toggleSaved(current);
}
