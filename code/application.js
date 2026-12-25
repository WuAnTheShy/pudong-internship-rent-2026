"use strict";

function evaluateApartment(bundle, row) {
  const area = Number(row.area_m2);
  const rooms = Number(row.rooms);
  const knownMarkets = Object.keys(bundle.coverage).map(k => k.split("|")[0]);
  if (!knownMarkets.includes(row.market) || ![1,2].includes(rooms) ||
      !["高层","中层","低层","未标"].includes(row.floor_band) ||
      !Number.isFinite(area) || area < bundle.area_range[0] || area > bundle.area_range[1]) {
    throw Error("请输入模型支持的面积、板块与户型。");
  }
  const x = {"截距":1,"面积每10㎡":(area-50)/10,"两室":rooms-1,"电梯标签":Number(row.elevator),
    "轨交标签":Number(row.metro),"含南朝向标签":Number(row.south)};
  x["两室×面积每10㎡"] = x["面积每10㎡"] * x["两室"];
  x["板块_"+row.market] = 1;
  x["楼层_"+row.floor_band] = 1;
  const dot = model => model.fields.reduce((v,k,i) => v+(x[k]||0)*model.coef[i],0);
  const prob = 1/(1+Math.exp(-dot(bundle.logit)));
  return {rent:dot(bundle.ols),prob,high:prob>=bundle.cutoff,support:bundle.coverage[row.market+"|"+rooms]};
}

function expenses(rent, fraction, months, personalFee, deposit) {
  const monthly = rent*fraction+personalFee;
  return {monthly,period:monthly*months,initial:monthly+rent*fraction*deposit};
}

function activate() {
  const data = JSON.parse(document.getElementById("payload").textContent);
  const get = id => document.getElementById(id);
  const fmt = n => Math.round(n).toLocaleString("zh-CN");
  const num = id => Number(get(id).value);
  const tag = id => get(id).checked ? 1 : 0;
  const pageSize = 12;
  const pagePicker = get("listPage");
  let matches = [];

  function showPage(page) {
    const start = (page - 1) * pageSize;
    const end = Math.min(start + pageSize, matches.length);
    pagePicker.value = String(page);
    get("prevPage").disabled = page <= 1;
    get("nextPage").disabled = end >= matches.length;
    get("filterResult").textContent = matches.length
      ? `共 ${matches.length} 条，按整套月租从低到高排列。每页最多 ${pageSize} 条，当前显示第 ${start + 1} 至 ${end} 条。`
      : "没有符合条件的挂牌。可调整板块、户型或月租上限。";
    const body = get("sampleBody");
    body.replaceChildren();
    for (const row of matches.slice(start, end)) {
      const tr = document.createElement("tr");
      for (const value of [row[4],row[0],row[1]+"室1厅",row[2],fmt(row[3])]) {
        const td = document.createElement("td"); td.textContent = value; tr.append(td);
      }
      body.append(tr);
    }
  }
  function filter() {
    const market = get("place").value;
    const rooms = num("layout");
    const cap = get("cap").value === "" ? Infinity : num("cap");
    matches = data.rows.filter(row =>
      (!market || row[0] === market) && (!rooms || row[1] === rooms) && row[3] <= cap);
    const pages = Math.ceil(matches.length / pageSize);
    get("listPages").hidden = pages === 0;
    get("pageCount").textContent = pages;
    pagePicker.replaceChildren();
    for (let page = 1; page <= pages; page++) {
      pagePicker.add(new Option(String(page), String(page)));
    }
    showPage(1);
  }
  get("prevPage").addEventListener("click", () => showPage(Number(pagePicker.value) - 1));
  get("nextPage").addEventListener("click", () => showPage(Number(pagePicker.value) + 1));
  pagePicker.addEventListener("change", () => showPage(Number(pagePicker.value)));
  get("listFilter").addEventListener("input",filter);
  filter();
  get("estimator").addEventListener("submit",event => {
    event.preventDefault();
    try {
      const result = evaluateApartment(data.model,{market:get("areaMarket").value,rooms:num("bedrooms"),area_m2:num("size"),
        floor_band:get("floor").value,elevator:tag("elevator"),south:tag("south"),metro:tag("metro")});
      const s = result.support;
      const outside = !s || num("size")<s.min || num("size")>s.max;
      get("estimate").textContent = "估计整套月租 "+fmt(result.rent)+" 元。普通逻辑回归估计达到 "+fmt(data.model.threshold)+
        " 元的预测概率 "+(result.prob*100).toFixed(1)+"%。按 "+fmt(data.model.cutoff*100)+
        "% 的提醒门槛，"+(result.high?"提示可能为高报价":"未触发高报价提醒")+
        "。参与拟合的同板块、同户型挂牌有 "+(s?s.n:0)+" 条。"+(outside?"这个面积超出了这组挂牌的面积范围，估价请慎用。":"");
      get("costRent").value = Math.round(result.rent);
      cost();
    } catch(error) { get("estimate").textContent=error.message; }
  });
  function cost() {
    if(!get("budgetForm").checkValidity()){get("expense").textContent="请检查金额、比例与月数。"; return;}
    const c = expenses(num("costRent"),num("fraction")/100,num("months"),num("extra"),num("deposit"));
    get("expense").textContent="个人每月支出 "+fmt(c.monthly)+" 元，期间支出 "+fmt(c.period)+" 元，首月连同可退押金需准备 "+fmt(c.initial)+" 元。";
  }
  get("budgetForm").addEventListener("input",cost); cost();
}
if (typeof document !== "undefined") activate();
if (typeof module !== "undefined") module.exports={evaluateApartment,expenses};

