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

if (typeof module !== "undefined") module.exports = { evaluateApartment, expenses };
