"use strict";

function toFiniteNumber(value, message) {
  if (typeof value !== "number" && (typeof value !== "string" || !value.trim())) {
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
  let rent = dot(bundle.ols);
  if (bundle.boost) {
    // 与训练端一致，分裂前将特征转为单精度，阈值和预测仍保留双精度。
    const input = bundle.boost.fields.map(k => Math.fround(x[k] || 0));
    rent = bundle.boost.base;
    for (let node of bundle.boost.trees) {
      while (Array.isArray(node)) node = node[input[node[0]] <= node[1] ? 2 : 3];
      rent += node;
    }
  }
  return {
    rent,
    prob,
    high: prob >= bundle.cutoff,
    support: bundle.coverage[row.market + "|" + rooms],
  };
}

// 使用整数分计算，处理十进制金额处于半分边界时的浮点误差。
function rounded(value) {
  return Math.round(value + Number.EPSILON * Math.abs(value));
}
function cents(value) {
  return rounded(value * 100);
}
function expenses(rent, fraction, months, personalFee, deposit, cycle=1, once=0) {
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
  const payment = toFiniteNumber(cycle, "请检查付款周期。");
  const fixed = toFiniteNumber(once, "请检查一次性费用。");
  if (!Number.isInteger(payment) || payment < 1 || fixed < 0) throw new Error("请检查付款周期和一次性费用。");
  const personal = rounded(cents(rentVal) * shareVal);
  const monthly = personal + cents(feeVal);
  const held = rounded(personal * depositVal);
  return {
    personal: personal / 100, held: held / 100,
    monthly: monthly / 100,
    period: (monthly * monthsVal + cents(fixed)) / 100,
    initial: (personal * Math.min(monthsVal, payment) + held + cents(feeVal) + cents(fixed)) / 100,
  };
}

if (typeof module !== "undefined") module.exports = { evaluateApartment, expenses };
