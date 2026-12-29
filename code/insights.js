$('cut').value=model.cutoff*100;
$('cutButtons').innerHTML=[reference_cutoff,model.cutoff].map((n,i)=>`<button class="link" data-cut="${100*n}">${i?'现用':'原门槛'} ${100*n}%</button>`).join('');
$('highLabel').textContent=`高报价指整套月租达到 ${money(model.threshold)}。`;
$('holdoutText').textContent=`原留出集含 ${test.length} 条挂牌、${splits['测试'].groups} 个小区或地址组。已用于模型复核，后续需用同口径新月份数据再验证。`;
$('splitText').textContent=`主数据共 ${sample.n} 条，其中 ${sample.core} 条进入 ${sample.groups} 组。训练 ${splits['训练'].n} 条、验证 ${splits['验证'].n} 条、留出测试 ${test.length} 条。其余样本只供查询。`;
const slope=model.ols.coef[model.ols.fields.indexOf('面积每10㎡')],curveTerm=model.ols.coef[model.ols.fields.indexOf('面积二次项')];
$('modelExplanation').innerHTML=`<div><h3>整套挂牌价</h3><p>面积减去 ${model.area_center_m2} ㎡ 后除以 ${model.area_unit_m2} 得 A。面积项为 ${slope.toFixed(2)} A ${curveTerm.toFixed(2)} A²。曲线在 ${model.turning_area_m2.toFixed(1)} ㎡ 后回落，受价格上限和样本量影响，请勿外推。</p></div><div><h3>高报价提醒</h3><p>普通逻辑回归以 ${money(model.threshold)} 为高报价标准，概率达到 ${cutoffText} 时提醒。改变预算不会影响预测。实际报价等于预算时仍算可负担。</p></div>`;
function inspectModels(){
 const mae=k=>avg(test.map(r=>Math.abs(r[k]-r.rent))),a=mae('pred_linear'),b=mae('pred');
 $('errors').innerHTML=[['原扩展线性回归',a],['加入面积二次项',b]].map(([label,v],i)=>`<div class="row between"><span>${label}</span><b>${v.toFixed(2)} 元</b></div><div class="bar ${i?'':'old'}"><i style="width:${100*v/a}%"></i></div>`).join('')+`<p class="tip">平均绝对误差减少 ${(a-b).toFixed(2)} 元，误差下降 ${pct(1-b/a)}。</p>`;
 const good=folds.filter(f=>f[3]<f[2]).length;
 let tiles='<span></span>'+[1,2,3,4,5].map(i=>'<small>第'+i+'折</small>').join('');
 folds.forEach(([seed,f,old,v],i)=>{
 if(f===1)tiles+='<small>第'+(Math.floor(i/5)+1)+'轮</small>';
 tiles+=`<button data-fold="${i}" class="${v>old?'warn':''}">${v>old?'+':''}${(v-old).toFixed(2)}</button>`;
 });
 $('folds').innerHTML=`<p class="note">每轮重新分组，轮流用四份训练、一份验证。${folds.length} 次配对比较中，加入面积二次项后有 ${good} 次均方根误差下降。点击数值查看详情。</p><div class="tiles">${tiles}</div><div class="note" id="detail"></div>`;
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
 <p class="note">模拟门槛 ${num('cut')}%，${chosen<2?'触发':'未触发'}提醒。实际挂牌价${r.rent>=model.threshold?'达到':'未达到'} ${money(model.threshold)}。估价页仍使用 ${cutoffText} 门槛。</p>`;
}
$('matrix').onclick=e=>{const b=e.target.closest('[data-cell]');if(b){chosen=Number(b.dataset.cell);pos=0;example();$('exampleTitle').scrollIntoView({block:'nearest'})}};
$('other').onclick=()=>{pos=(pos+1)%buckets[chosen].length;example()};
$('inspect').onclick=()=>openRow(buckets[chosen][pos]);
$('cut').oninput=inspectThreshold;
document.querySelectorAll('[data-cut]').forEach(b=>b.onclick=()=>{$('cut').value=b.dataset.cut;inspectThreshold()});
inspectModels();inspectThreshold();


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
 for(const fee of fees)for(const rooms of [1,2]){
   const stats=[rows,keptRows].map(pool=>{
     const items=pool.filter(r=>r.rooms===rooms),n=items.filter(r=>r.rent/rooms+fee<=budget).length;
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
 <svg viewBox="0 0 640 332" style="width:100%" role="img" aria-label="面积与挂牌月租散点图" font-size="15" fill="#624d3a">
 ${[1500,2000,2500,3000,3500,4000,4500].map(v=>`<path d="M65 ${y(v)}H610" stroke="#e9dfd6"/><text x="54" y="${y(v)+5}" text-anchor="end">${v}</text>`).join('')}
 ${[20,40,60,80,100,120].map(v=>`<text x="${x(v)}" y="308" text-anchor="middle">${v}</text>`).join('')}
 <text x="12" y="13">元/月</text><text x="585" y="308">㎡</text>
 ${sample.map(r=>`<circle cx="${x(r.area_m2)}" cy="${y(r.rent)}" r="3.4" opacity=".48" fill="${r.rooms===1?'#765740':'#cb6b1a'}"><title>${esc(r.community)}　${r.area_m2}㎡　${r.rent}元</title></circle>`).join('')}
 <path d="M${x(86)} 23V285" stroke="#805c42" stroke-width="2" stroke-dasharray="5 5"/><text x="${x(86)+6}" y="19">86 ㎡</text>
 <text x="232" y="328" fill="#765740">● 一居</text><text x="324" y="328" fill="#b1531b">● 两居</text></svg>`;
 $('readout').textContent=['一居和两居合在一起看，面积与租金正相关。切换户型后，可以看到二者的差别。','一居面积越大，挂牌月租总体越高，但相同面积下报价仍有明显差异。','两居的线性相关很弱。样本价格上限可能压缩了租金差异。'][n];
}
document.querySelectorAll('[data-type]').forEach(b=>b.onclick=()=>scatter(+b.dataset.type));scatter(0);

function table(head,body){
 return '<table><thead><tr>'+head.map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+
 body.map(line=>'<tr>'+line.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
}
function quantile(values,q){
 const k=(values.length-1)*q,i=Math.floor(k);
 return values[i]+(values[Math.ceil(k)]-values[i])*(k-i);
}
function plot(label,content,w=520,h=240){
 return `<svg class="chart" role="img" aria-label="${esc(label)}" viewBox="0 0 ${w} ${h}">${content}</svg>`;
}
const line=(x,y,x2,y2,color='#e8e1d8')=>`<path stroke="${color}" d="M${x} ${y}L${x2} ${y2}"/>`;
const labelAt=(x,y,t,anchor='middle')=>`<text x="${x}" y="${y}" text-anchor="${anchor}">${esc(t)}</text>`;
$('overview').textContent=`${monthFor()}浦东新区共 ${formatCount(pudong.length)} 条挂牌。各平台覆盖的板块和价格范围不同，报价不代表成交价。`;
function townChart(){
 const n=num('townRooms'),data=pudong.filter(r=>!n||r.rooms===n);
 const groups=marketsOf(data).map(area=>{
  const rents=data.filter(r=>r.market===area).map(r=>r.rent).sort((a,b)=>a-b);
  return {area,n:rents.length,value:quantile(rents,.5)};
 }).filter(g=>g.n>=10).sort((a,b)=>b.value-a.value);
 $('towns').innerHTML=groups.map(g=>`<button class="town" data-area="${esc(g.area)}"><span>${esc(g.area)}</span>
 <span class="track"><i style="width:${pct(g.value/groups[0].value)}"></i></span><strong>${money(g.value)}</strong><small>${g.n} 条</small></button>`).join('');
}
$('townRooms').onchange=townChart;
$('towns').onclick=e=>{
 const btn=e.target.closest('[data-area]');if(!btn)return;
 switchSource('pudong');$('region').value=btn.dataset.area;kind=num('townRooms');
 $('within').checked=false;onlySaved=false;refresh();go('find');
};
townChart();
$('pdBudget').innerHTML=choices(budgets);$('pdBudget').value=2000;
function pudongBudget(){
 const data=decision.pudong_budget.filter(r=>r.budget===num('pdBudget'));
 $('pdCosts').innerHTML=table(['统计口径','户型','挂牌数','整套月租中位数',...fees.map(f=>'附加费 '+f+' 元时可选')],
  data.filter(r=>r.fee===0).map(r=>[r.scope,r.rooms+'室',r.n,money(r.median),
  ...fees.map(f=>data.find(x=>x.scope===r.scope&&x.rooms===r.rooms&&x.fee===f).affordable+' 条')]));
}
$('pdBudget').onchange=pudongBudget;pudongBudget();
function marketCharts(){
 const rooms=num('marketRooms'),pool=rows.filter(r=>r.rooms===rooms);
 const snap=Object.entries(sources).map(([key,data])=>{
  const r=data.filter(x=>x.rooms===rooms).map(x=>x.rent).sort((a,b)=>a-b);
  return [titles[key],'6 月快照',formatCount(data.length),r.length,money(quantile(r,.5)),money(r[0])+' – '+money(r.at(-1))];
 });
 $('monthsChart').innerHTML=table(['来源','采集时间','所有户型',rooms+' 室条数','所选月租中位数','所选月租范围'],snap)+
 '<p class="note">全部来自浦东。安居客、房天下、贝壳按上游声明确定采集月份，未提供逐条日期。房天下有 '+sources.fang.filter(r=>!r.verified_type).length+' 条未附整租原文。</p>';
 const rate=(arr,b,f)=>arr.filter(r=>r.rent/rooms+f<=b).length/arr.length;
 const X=b=>53+425*(b-budgets[0])/(budgets.at(-1)-budgets[0]),Y=q=>200-q*172;
 let graph=[0,.25,.5,.75,1].map(q=>line(53,Y(q),478,Y(q))+labelAt(45,Y(q)+5,q*100+'%','end')).join('');
 const colors=['#5e5144','#b45800'];
 for(const [i,f] of fees.entries()){
  const coords=budgets.map(b=>[X(b),Y(rate(pool,b,f))]);
  graph+=`<polyline points="${coords.join(' ')}" stroke="${colors[i]}" stroke-width="3" fill="none"/>`;
  for(const b of budgets)graph+=`<circle cx="${X(b)}" cy="${Y(rate(pool,b,f))}" r="5" fill="${colors[i]}"><title>${b} 元 · 附加费 ${f} 元 · ${budgetPct(rate(pool,b,f))}</title></circle>`;
 }
 $('affordChart').innerHTML=plot('四档预算覆盖率',graph+budgets.map(b=>labelAt(X(b),225,b)).join(''))+
 '<div class="key">'+fees.map((f,i)=>`<span><i style="background:${colors[i]}"></i>附加费 ${f} 元</span>`).join('')+'</div>'+
 '<p class="note">横轴为个人预算（元）。折线连接四档测算结果，实际占比随挂牌价阶梯变化。</p>';
 const grouped=marketsOf(pool).map(m=>({m,arr:pool.filter(x=>x.market===m)})).sort((a,b)=>b.arr.length-a.arr.length);
 $('heat').innerHTML='<table><thead><tr><th>板块</th>'+budgets.map(b=>'<th>'+b+'</th>').join('')+'</tr></thead><tbody>'+
 grouped.map(({m,arr})=>'<tr><td>'+esc(m)+' · '+arr.length+'</td>'+budgets.map(b=>{
  const q=rate(arr,b,fees.at(-1));
  return `<td style="background:rgba(221,136,37,${.03+.4*q})">${pct(q)}</td>`;
 }).join('')+'</tr>').join('')+'</tbody></table><p class="note">各板块所选户型的预算内比例，每人每月附加费 '+fees.at(-1)+' 元。名称后为挂牌数，少量样本请谨慎解读。</p>';
 const min=Math.min(...pool.map(r=>r.rent)),max=Math.max(...pool.map(r=>r.rent)),position=v=>100+(v-min)/(max-min)*540;
 let marks='';
 for(const [i,{m,arr}] of grouped.entries()){
  const rents=arr.map(r=>r.rent).sort((a,b)=>a-b);
  const [a,b,c,d,e]=[0,.25,.5,.75,1].map(q=>position(quantile(rents,q))),y=26+i*31;
  marks+=labelAt(5,y+5,m+' · '+arr.length,'start')+line(a,y,e,y,'#745846')+line(a,y-6,a,y+6,'#745846')+line(e,y-6,e,y+6,'#745846')+
   `<rect x="${b}" y="${y-8}" width="${d-b}" height="16" fill="#f3d4ac" stroke="#bb7829"/>`+line(c,y-9,c,y+9,'#5a3607')+labelAt(719,y+5,money(quantile(rents,.5)),'end');
 }
 $('boxes').innerHTML='<div class="tablewrap">'+plot('各板块最低价、四分位数、中位数和最高价',marks,735,grouped.length*31+23)+'</div><p class="note">线段表示最低至最高挂牌价，色块覆盖中间一半挂牌，竖线和右侧数字为中位数。</p>';
}
$('marketRooms').onchange=marketCharts;marketCharts();

function locate(){
 const r=all.get($('mapPick').value);
 if(!r)return;
 $('mapInfo').textContent=r.market+' · '+r.precision+'定位 · '+money(r.rent)+(r.subway?' · '+r.subway:'');
 document.querySelectorAll('#map circle').forEach(el=>el.classList.toggle('chosen',el.dataset.place===r.id));
 const dot=[...document.querySelectorAll('#map circle')].find(el=>el.dataset.place===r.id);
 if(dot)dot.parentNode.append(dot);
 const rad=Math.PI/180,lat=num('lat')*rad,here=r.lat*rad;
 const v=Math.sin((lat-here)/2)**2+Math.cos(lat)*Math.cos(here)*Math.sin((num('lon')-r.lon)*rad/2)**2;
 $('distance').textContent=$('lat').value&&$('lon').value&&$('lat').checkValidity()&&$('lon').checkValidity()?
  '距目的地直线约 '+(12742*Math.asin(Math.sqrt(v))).toFixed(2)+' km，非实际路线。':'请填写上海范围内的目的地经纬度。仅在本机计算，不推测通勤时间。';
}
function mapPlot(){
 const places=sources[$('mapSource').value].filter(r=>r.lat);
 const xs=places.map(r=>r.lon),ys=places.map(r=>r.lat),left=Math.min(...xs),right=Math.max(...xs),top=Math.max(...ys),bottom=Math.min(...ys);
 const ratio=Math.cos((top+bottom)*Math.PI/360),scale=Math.min(418/((right-left)*ratio),243/(top-bottom));
 const x=v=>260+(v-(left+right)/2)*ratio*scale,y=v=>150+((top+bottom)/2-v)*scale;
 let marks='';
 for(let i=0;i<=4;i++){
  const lat=bottom+(top-bottom)*i/4,lon=left+(right-left)*i/4;
  marks+=line(48,y(lat),485,y(lat))+line(x(lon),26,x(lon),277)+labelAt(44,y(lat)+4,lat.toFixed(2),'end')+labelAt(x(lon),300,lon.toFixed(2));
 }
 $('map').innerHTML=plot('浦东挂牌坐标分布，北向上',marks+places.map(r=>`<circle data-place="${esc(r.id)}" cx="${x(r.lon)}" cy="${y(r.lat)}" r="5"><title>${esc(r.community)} · ${money(r.rent)}</title></circle>`).join(''),520,314);
 $('mapPick').innerHTML=places.map(r=>`<option value="${esc(r.id)}">${esc(r.community)} · ${r.area_m2}㎡ · ${money(r.rent)}</option>`).join('');
 $('mapNote').textContent=`${places.length} 条带位置的挂牌。北向上，横轴经度、纵轴纬度，GCJ-02。道路和小区坐标仅供参考，重叠点可从列表选择。`;
 locate();
}
$('map').onclick=e=>{if(e.target.dataset.place){$('mapPick').value=e.target.dataset.place;locate()}};
$('mapSource').onchange=mapPlot;$('mapPick').onchange=locate;
$('lon').oninput=$('lat').oninput=locate;$('mapView').onclick=()=>openRow(all.get($('mapPick').value));
mapPlot();
const conflicts=rows.filter(r=>r.flags);
$('quality').innerHTML=`<h2>需要人工核查的标题 · ${conflicts.length} 条</h2><p class="note">按关键词筛查，包含可能的误判。保留原挂牌和标签，未见标签不能推断设施缺失。</p>
<details><summary>查看行号、提示与标题</summary><div class="tablewrap">${table(['原表行','复核提示','标题'],conflicts.map(r=>[r.source_row,r.flags.join('、'),r.evidence]))}</div></details>`;
function research(){
 const d=decision;
 const [paperFit,sameFit,newFit]=d.live.test;
 $('boostCheck').innerHTML=`<h2>增强估价的误差降了多少？</h2>
 <p class="note">用相同的 ${d.live.groups} 个留出小区或地址组、${d.live.count} 条安居客挂牌复核。R² 越高越好，MAE 和 RMSE 越低越好，误差单位为元 / 月。</p>
 <div class="tablewrap" id="rentComparison">${table(['月租模型','R²','MAE','RMSE','训练数'],d.live.test.map(x=>[x.model,x.r2.toFixed(3),x.mae.toFixed(2),x.rmse.toFixed(2),formatCount(x.n)]))}</div>
 <p class="tip">平均绝对误差减少 ${money(paperFit.mae-newFit.mae)}。其中改用梯度提升后减少 ${money(paperFit.mae-sameFit.mae)}，再加入 ${newFit.n-sameFit.n} 条补录后减少 ${money(sameFit.mae-newFit.mae)}。</p>
 <p class="note">按小区做五轮五折验证，增强估价在 ${d.live.wins} / 25 折的 RMSE 更低。补录前后的平均 R² 分别为 ${d.live.cv.map(x=>x.r2.toFixed(3)).join(' 和 ')}。固定留出预测，按组重抽样一万次，R² 增幅的 95% 区间为 ${d.live.ci.r2.map(v=>v.toFixed(3)).join(' 至 ')}。区间包含零，仍需新月份验证。</p>
 <details><summary>分户型和板块核查误差</summary>
 <p class="note">P95 是绝对误差的第 95 百分位。一居的平均误差降低，但 P95 上升。部分板块样本较少。</p>
 <div class="tablewrap">${table(['分组','条数','论文 MAE','增强 MAE','论文 P95','增强 P95'],d.live.slices.map(x=>[x.dimension==='rooms'?x.level+' 室':x.level,x.n,x.original_mae.toFixed(1),x.boost_mae.toFixed(1),x.original_p95.toFixed(1),x.boost_p95.toFixed(1)]))}</div></details>`;
 $('candidates').innerHTML=`<h2>同一批小区上的候选模型</h2><p class="note">分类按每轮合并的折外预测取均值，提醒门槛固定为 ${cutoffText}。面积二次项在 ${d.folds} 折中有 ${d.wins_auc} 折 AUC 提高、${d.wins_brier} 折概率误差下降。候选模型仅作对照。</p>
 <div class="tablewrap">${table(['分类方案','AUC ↑','Brier ↓','精确率','召回率','平均误报','平均漏报'],d.comparison.map(x=>[x.model,x.auc.toFixed(4),x.brier.toFixed(4),pct(x.precision),pct(x.recall),x.fp.toFixed(1),x.fn.toFixed(1)]))}</div>
 <details><summary>早期六种回归对照 · 逐折等权平均</summary>${table(['模型','MAE ↓','RMSE ↓','R² ↑'],d.regressors.map(x=>[x.model,x.mae.toFixed(2),x.rmse.toFixed(2),x.r2.toFixed(3)]))}</details>`;
 $('decisionErrors').innerHTML=`<h2>只有估价时，会错过多少房源？</h2>
 <p class="note">按户型平摊，隐藏留出集的实际报价。误选表示实际超支，错过表示实际可负担。首页筛选始终按挂牌价。</p>
 <div class="tablewrap">${table(['个人预算','附加费','户型','实际可负担','论文误选','增强误选','论文错过','增强错过'],d.live.costs.map(r=>[r.budget,r.fee,r.rooms+'室',r.affordable,r.original_over,r.boost_over,r.original_missed,r.boost_missed]))}</div>`;
 $('platformCheck').innerHTML=`<h2>补录挂牌以后，原来的房源估得更准吗？</h2>
 <p class="note">保留原五折的验证名单，每次只在训练端增加其他小区的同平台房源。表中为原有挂牌的 R²。安居客和房天下改用梯度提升，贝壳仅复核岭回归。</p>
 <div class="tablewrap">${table(['平台','原挂牌数','原岭回归','新方案 · 原数据','新方案 · 含补录'],d.paired.map(x=>[x.platform,formatCount(x.n),x.ridge_r2.toFixed(3),x.same_r2.toFixed(3),x.pred_r2.toFixed(3)]))}</div>
 <h3>全部 ${formatCount(pudong.length)} 条挂牌重新分组</h3>
 <p class="note">各平台独立按小区或地址分五折。安居客和房天下在面积、户型和板块以外，还使用楼层、轨交和标题中的房屋特征。每条只在所属组留出时评估一次。不同价档的 R² 不宜直接比较。</p>
 <div class="tablewrap">${table(['平台','范围','挂牌数','组数','均价 MAE','模型 MAE','RMSE','原岭回归 R²','模型 R²'],d.platforms.map(x=>[x.platform,x.scope,formatCount(x.n),x.groups,x.baseline_mae.toFixed(1),x.mae.toFixed(1),x.rmse.toFixed(1),x.ridge_r2.toFixed(3),x.r2.toFixed(3)]))}</div>
 <p class="note">同价档按实际报价筛选一室一厅、两室一厅且月租 1,750 至 4,500 元的折外记录。贝壳回归的 R² 低于零，估价页仅按实际报价测算。</p>`;
 $('capCheck').innerHTML=`<h2>靠近报价上限时，模型容易低估吗？</h2><p class="note">按实际挂牌价事后分组，偏差为论文估价减挂牌价。负数表示总体低估，开发集各条均重复预测五次。</p><div class="tablewrap">${table(['论文样本','整套挂牌价','挂牌数','平均绝对误差','平均偏差'],d.price_cap.map(x=>[x.dataset,x.band,x.n,x.mae.toFixed(1),x.bias.toFixed(1)]))}</div>`;
 for(const [id,prob] of [['residuals',false],['reliability',true]]){
  const lo=prob?0:Math.floor(Math.min(...test.flatMap(r=>[r.boost_pred,r.rent]))/500)*500;
  const hi=prob?1:Math.ceil(Math.max(...test.flatMap(r=>[r.boost_pred,r.rent]))/500)*500;
  const X=n=>55+(n-lo)*430/(hi-lo),Y=n=>228-(n-lo)*200/(hi-lo);
  let body=line(X(lo),Y(lo),X(hi),Y(hi),'#846b59');
  for(let i=0;i<=4;i++){
   const v=lo+(hi-lo)*i/4,t=prob?pct(v):v;
   body+=labelAt(X(v),252,t)+labelAt(48,Y(v)+4,t,'end')+line(X(lo),Y(v),X(hi),Y(v));
  }
  const sets=prob?d.comparison.map(row=>d.calibration.filter(r=>r.model===row.model)): [test.map(r=>({predicted:r.boost_pred,observed:r.rent}))];
  for(const [i,points] of sets.entries()){
   const color=i?'#216861':'#be6618';
   if(prob)body+=`<polyline fill="none" stroke="${color}" stroke-width="2" points="${points.map(r=>[X(r.predicted),Y(r.observed)]).join(' ')}"/>`;
   for(const point of points)body+=`<circle cx="${X(point.predicted)}" cy="${Y(point.observed)}" r="${prob?4:3}" fill="${color}" opacity="${prob?1:.48}"><title>${prob?pct(point.predicted)+' / '+pct(point.observed):money(point.predicted)+' / '+money(point.observed)}</title></circle>`;
  }
  $(id).innerHTML=plot(id,body,520,265)+'<p class="note">'+(prob?'横轴为预测概率，纵轴为实际比例。琥珀色为现用分类，墨绿为面积二次项。按 10 个百分点分箱，五轮重复使用同一批数据。':'横轴为增强估价，纵轴为挂牌价（元）。对角线上方的点表示模型低估。')+'</p>';
 }
}
research();
