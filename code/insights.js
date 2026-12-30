$('cut').value=model.cutoff*100;
$('cutButtons').innerHTML=[reference_cutoff,model.cutoff].map((n,i)=>`<button class="link" data-cut="${100*n}">${i?'现用':'原门槛'} ${100*n}%</button>`).join('');
$('highLabel').textContent=`高报价指整套月租达到 ${money(model.threshold)}。`;
$('holdoutText').textContent=`原留出集含 ${test.length} 条挂牌、${splits['测试'].groups} 个小区或地址组。已用于模型复核，后续需用同口径新月份数据再验证。`;
$('splitText').textContent=`主数据共 ${sample.n} 条，其中 ${sample.core} 条进入 ${sample.groups} 组。训练 ${splits['训练'].n} 条、验证 ${splits['验证'].n} 条、留出测试 ${test.length} 条。其余样本只供查询。`;
const slope=model.ols.coef[model.ols.fields.indexOf('面积每10㎡')],curveTerm=model.ols.coef[model.ols.fields.indexOf('面积二次项')];
$('modelExplanation').innerHTML=`<div><h3>整套挂牌价</h3><p>面积减去 ${model.area_center_m2} ㎡ 后除以 ${model.area_unit_m2} 得 A。面积项为 ${slope.toFixed(2)} A ${curveTerm.toFixed(2)} A²。曲线在 ${model.turning_area_m2.toFixed(1)} ㎡ 后回落，受价格上限和样本量影响，请勿外推。</p></div><div><h3>高报价提醒</h3><p>普通逻辑回归以 ${money(model.threshold)} 为高报价标准，概率达到 ${cutoffText} 时提醒。改变预算不会影响预测。实际报价等于预算时仍算可负担。</p></div>`;
$('rentComparison').innerHTML=table(['回归方案','MAE','RMSE','R²'],
 Object.entries(regression).map(([name,s])=>[name,s.mae.toFixed(2),s.rmse.toFixed(2),s.r2.toFixed(3)]));
$('candidates').innerHTML=table(['回归方案','平均 MAE（元）','平均 RMSE（元）','平均 R²','RMSE 低于扩展线性回归'],
 plans.map(s=>[s.model,Number(s.mae_mean).toFixed(2),Number(s.rmse_mean).toFixed(2),Number(s.r2_mean).toFixed(3),
 s.model==='扩展线性回归'?'基准':s.better_folds+' / '+s.n]));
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


// Match prepare.py: use every listing within its own layout, not the current search.
const areaBounds=[1,2].map(rooms=>{
 const group=rows.filter(r=>r.rooms===rooms), a=group.map(r=>r.area_m2).sort((x,y)=>x-y);
 const q1=quantile(a,.25),q3=quantile(a,.75),d=1.5*(q3-q1);
 const lower=q1-d,upper=q3+d;
 if(group.some(r=>r.area_flag!==(r.area_m2<lower||r.area_m2>upper)))throw Error('户型面积标记与原表不符');
 return {rooms,label:rooms===1?'一居':'两居',color:rooms===1?'#765740':'#af5010',
         low:+lower.toFixed(2),high:+upper.toFixed(2),count:group.filter(r=>r.area_flag).length};
});
const checks=[
 ['面积超出户型界限',areaBounds.map(b=>b.label+b.count+' 条').join('，'),r=>r.area_flag],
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
 <div class="tablewrap" tabindex="0" role="region" aria-label="清洗明细，可滚动查看"><table><thead><tr><th>原表行号</th><th>小区</th><th>核查标记</th><th>搜索板块</th><th>挂牌板块</th><th>面积</th>${type==='4'?'':'<th>户型</th><th>面积上界</th>'}<th>楼层段</th>${type==='4'?'<th>总楼层</th><th>户型</th><th>整套月租</th><th>留一对应原表行</th>':''}<th>分组</th></tr></thead><tbody>${visible.map(({r,flags})=>`<tr>${[r.source_row,r.community,flags.map(i=>checks[i][0]).join('、')||'无',r.search_area,r.market,r.area_m2+' ㎡',...(type==='4'?[]:[areaBounds[r.rooms-1].label,areaBounds[r.rooms-1].high+' ㎡']),r.floor_band,...(type==='4'?[r.floors_total??'未标',r.rooms===1?'一居':'两居',money(r.rent),r.first_row+(r.source_row===r.first_row?'（保留）':'')]:[]),r.group].map((v,i)=>'<td'+(i===2?' class="flagText"':'')+'>'+esc(v)+'</td>').join('')}</tr>`).join('')}</tbody></table></div>`;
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
 ${areaBounds.filter(b=>!n||n===b.rooms).map(b=>`<g class="areaFence" fill="${b.color}"><path d="M${x(b.high)} 23V285" stroke="${b.color}" stroke-width="2" stroke-dasharray="5 5"/><text x="${x(b.high)+(b.rooms===1?-4:4)}" text-anchor="${b.rooms===1?'end':'start'}" y="16">${b.label} ${b.high} ㎡</text></g>`).join('')}
 <text x="232" y="328" fill="#765740">● 一居</text><text x="324" y="328" fill="#b1531b">● 两居</text></svg>`;
 $('areaRule').textContent=areaBounds.filter(b=>!n||b.rooms===n).map(b=>b.label+' '+b.low+'–'+b.high+' ㎡，'+b.count+' 条超过上界').join('。')+'。核对原文后全部保留。';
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
$('overview').textContent=month+'浦东新区安居客整租样本，共 '+formatCount(rows.length)+' 条。采集时已限定户型和价格，挂牌价不等于成交价。';
function townChart(){
 const n=num('townRooms'),data=rows.filter(r=>!n||r.rooms===n);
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
 resetFilters();$('region').value=btn.dataset.area;kind=num('townRooms');
 $('within').checked=false;onlySaved=false;refresh();go('find');
};
townChart();
$('pdBudget').innerHTML=choices(budgets);$('pdBudget').value=2000;
function pudongBudget(){
 const b=num('pdBudget');
 $('pdCosts').innerHTML=table(['户型','挂牌数','整套月租中位数',...fees.map(f=>'附加费 '+f+' 元时可选')],
  [1,2].map(n=>{
   const rents=rows.filter(r=>r.rooms===n).map(r=>r.rent).sort((a,b)=>a-b);
   return [n+'室',rents.length,money(quantile(rents,.5)),...fees.map(f=>rents.filter(r=>r<=(b-f)*n).length+' 条')];
  }));
}
$('pdBudget').onchange=pudongBudget;pudongBudget();
function marketCharts(){
 const rooms=num('marketRooms'),pool=rows.filter(r=>r.rooms===rooms);
 const rents=pool.map(x=>x.rent).sort((a,b)=>a-b);
 $('monthsChart').innerHTML=table(['样本','所有户型',rooms+' 室条数','整套月租中位数','月租范围'],
  [[sourceTitle,formatCount(rows.length),pool.length,money(quantile(rents,.5)),money(rents[0])+' – '+money(rents.at(-1))]]);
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
