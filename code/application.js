"use strict";

function toFiniteNumber(value, message) {
  if (typeof value === "boolean") {
    throw new Error(message);
  }
  const num = Number(value);
  if (!Number.isFinite(num)) {
    throw new Error(message);
  }
  return num;
}

function toBinaryFlag(value) {
  const num = toFiniteNumber(value, "标签值须为 0 或 1。");
  if (num !== 0 && num !== 1) {
    throw new Error("标签值须为 0 或 1。");
  }
  return num;
}

function evaluateApartment(bundle, row) {
  if (!bundle || typeof bundle !== "object" || !row || typeof row !== "object") {
    throw new Error("请输入模型支持的面积、板块与户型。");
  }
  const area = toFiniteNumber(row.area_m2, "请输入模型支持的面积、板块与户型。");
  const rooms = toFiniteNumber(row.rooms, "请输入模型支持的面积、板块与户型。");
  const knownMarkets = Object.keys(bundle.coverage || {}).map(k => k.split("|")[0]);
  if (
    !knownMarkets.includes(row.market) ||
    ![1, 2].includes(rooms) ||
    !["高层", "中层", "低层", "未标"].includes(row.floor_band) ||
    !Array.isArray(bundle.area_range) ||
    area < bundle.area_range[0] ||
    area > bundle.area_range[1]
  ) {
    throw new Error("请输入模型支持的面积、板块与户型。");
  }
  const areaCenter = Number.isFinite(bundle.area_center_m2) ? bundle.area_center_m2 : 50;
  const areaUnit = Number.isFinite(bundle.area_unit_m2) && bundle.area_unit_m2 > 0 ? bundle.area_unit_m2 : 10;
  const x = {
    "截距": 1,
    "面积每10㎡": (area - areaCenter) / areaUnit,
    "两室": rooms - 1,
    "电梯标签": toBinaryFlag(row.elevator),
    "轨交标签": toBinaryFlag(row.metro),
    "含南朝向标签": toBinaryFlag(row.south),
  };
  x["面积二次项"] = x["面积每10㎡"] ** 2;
  x["两室×面积每10㎡"] = x["面积每10㎡"] * x["两室"];
  x["板块_" + row.market] = 1;
  x["楼层_" + row.floor_band] = 1;
  const dot = model => model.fields.reduce((v, k, i) => v + (x[k] || 0) * model.coef[i], 0);
  const z = Math.max(-700, Math.min(700, dot(bundle.logit)));
  const prob = 1 / (1 + Math.exp(-z));
  return {
    rent: dot(bundle.ols),
    prob,
    high: prob >= bundle.cutoff,
    support: bundle.coverage[row.market + "|" + rooms],
  };
}

function expenses(rent, fraction, months, personalFee, deposit) {
  const rentVal = toFiniteNumber(rent, "金额与押金月数须为非负有限数值。");
  const feeVal = toFiniteNumber(personalFee, "金额与押金月数须为非负有限数值。");
  const depositVal = toFiniteNumber(deposit, "金额与押金月数须为非负有限数值。");
  const shareVal = toFiniteNumber(fraction, "分摊比例须在 (0, 1] 之间，期间须为正整数月。");
  const monthsVal = toFiniteNumber(months, "分摊比例须在 (0, 1] 之间，期间须为正整数月。");
  if (rentVal < 0 || feeVal < 0 || depositVal < 0) {
    throw new Error("金额与押金月数须为非负有限数值。");
  }
  if (!(shareVal > 0 && shareVal <= 1) || monthsVal < 1 || !Number.isInteger(monthsVal)) {
    throw new Error("分摊比例须在 (0, 1] 之间，期间须为正整数月。");
  }
  const monthly = rentVal * shareVal + feeVal;
  return {
    monthly,
    period: monthly * monthsVal,
    initial: monthly + rentVal * shareVal * depositVal,
  };
}

function activate() {
  const payloadEl = document.getElementById("payload");
  if (!payloadEl) return;
  let data;
  try {
    data = JSON.parse(payloadEl.textContent);
  } catch {
    return;
  }
  const get = id => document.getElementById(id);
  const fmt = n => Math.round(n).toLocaleString("zh-CN");
  const num = id => Number(get(id).value);
  const tag = id => (get(id).checked ? 1 : 0);
  const pageSize = 12;
  const pagePicker = get("listPage");
  let matches = [];

  function showPage(page) {
    const totalPages = Math.max(1, Math.ceil(matches.length / pageSize));
    const current = Math.max(1, Math.min(totalPages, Number(page) || 1));
    const start = (current - 1) * pageSize;
    const end = Math.min(start + pageSize, matches.length);
    pagePicker.value = String(current);
    get("prevPage").disabled = current <= 1;
    get("nextPage").disabled = end >= matches.length;
    get("filterResult").textContent = matches.length
      ? `共 ${matches.length} 条，按整套月租从低到高排列。每页最多 ${pageSize} 条，当前显示第 ${start + 1} 至 ${end} 条。`
      : "没有符合条件的挂牌。可调整板块、户型或月租上限。";
    const body = get("sampleBody");
    body.replaceChildren();
    for (const row of matches.slice(start, end)) {
      const tr = document.createElement("tr");
      for (const value of [row[4], row[0], row[1] + "室1厅", row[2], fmt(row[3])]) {
        const td = document.createElement("td");
        td.textContent = value;
        tr.append(td);
      }
      body.append(tr);
    }
  }

  function filter() {
    const market = get("place").value;
    const rooms = num("layout");
    const capRaw = get("cap").value.trim();
    const cap = capRaw === "" ? Infinity : Number(capRaw);
    matches = !Number.isNaN(cap) && cap >= 0
      ? data.rows.filter(
          row => (!market || row[0] === market) && (!rooms || row[1] === rooms) && row[3] <= cap
        )
      : [];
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
  get("listFilter").addEventListener("input", filter);
  filter();

  get("estimator").addEventListener("submit", event => {
    event.preventDefault();
    try {
      const result = evaluateApartment(data.model, {
        market: get("areaMarket").value,
        rooms: num("bedrooms"),
        area_m2: num("size"),
        floor_band: get("floor").value,
        elevator: tag("elevator"),
        south: tag("south"),
        metro: tag("metro"),
      });
      const s = result.support;
      const outside = !s || num("size") < s.min || num("size") > s.max;
      get("estimate").textContent =
        "估计整套月租 " + fmt(result.rent) + " 元。普通逻辑回归估计达到 " +
        fmt(data.model.threshold) + " 元的预测概率 " + (result.prob * 100).toFixed(1) +
        "%。按 " + fmt(data.model.cutoff * 100) + "% 的提醒门槛，" +
        (result.high ? "提示可能为高报价" : "未触发高报价提醒") +
        "。参与拟合的同板块、同户型挂牌有 " + (s ? s.n : 0) + " 条。" +
        (outside ? "这个面积超出了这组挂牌的面积范围，估价请慎用。" : "") +
        (Number.isFinite(data.model.turning_area_m2) && num("size") > data.model.turning_area_m2
          ? " 面积超过拟合曲线峰值（约 " + data.model.turning_area_m2.toFixed(1) + " ㎡），估价随面积增大而回落。样本有价格上限，请优先按实际挂牌价做预算。" : "");
      get("costRent").value = Math.round(result.rent);
      cost();
    } catch (error) {
      get("estimate").textContent = error.message;
    }
  });

  function cost() {
    if (!get("budgetForm").checkValidity()) {
      get("expense").textContent = "请检查金额、比例与月数。";
      return;
    }
    try {
      const c = expenses(
        num("costRent"),
        num("fraction") / 100,
        num("months"),
        num("extra"),
        num("deposit")
      );
      get("expense").textContent =
        "个人每月支出 " + fmt(c.monthly) + " 元，期间支出 " + fmt(c.period) +
        " 元，首月连同可退押金需准备 " + fmt(c.initial) + " 元。";
    } catch (error) {
      get("expense").textContent = error.message;
    }
  }

  get("budgetForm").addEventListener("input", cost);
  cost();
}

if (typeof document !== "undefined") activate();
if (typeof module !== "undefined") module.exports = { evaluateApartment, expenses };

