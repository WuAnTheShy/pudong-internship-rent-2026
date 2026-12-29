"""Portable inference for whole-unit asking rents. Uses only Python's standard library."""
from __future__ import annotations

import argparse
from array import array
from decimal import Decimal, ROUND_HALF_UP
from collections.abc import Mapping, Sequence
import json
import math
import numbers
from pathlib import Path
import sys
from typing import Any

__all__ = [
    'ROOT',
    'AREAS',
    'BANDS',
    'BASE',
    'LOCATION',
    'EXTRA',
    'FULL',
    'INTERACTION',
    'vector',
    'estimate',
    'budget',
]

ROOT = Path(__file__).resolve().parents[1]
AREAS = ['金桥', '川沙', '曹路', '周浦', '康桥', '北蔡', '御桥', '张江', '唐镇']
BANDS = ['中层', '低层', '高层', '未标']
BASE = ['截距', '面积每10㎡', '两室']
LOCATION = ['板块_' + area for area in AREAS[1:]]
EXTRA = ['电梯标签', '轨交标签', '含南朝向标签', '楼层_低层', '楼层_高层', '楼层_未标']
FULL = BASE + LOCATION + EXTRA
AREA_SQ = '面积二次项'
QUADRATIC = FULL + [AREA_SQ]
INTERACTION = '两室×面积每10㎡'

_REQUIRED_ROW_KEYS = ('market', 'rooms', 'area_m2', 'floor_band', 'elevator', 'metro', 'south')
_REQUIRED_BUNDLE_KEYS = ('ols', 'logit', 'area_range', 'cutoff', 'threshold', 'coverage')
_LOGIT_CLAMP = 700.0


def _to_finite_float(value: Any, message: str) -> float:
    """Convert a non-boolean real number to a finite float or raise ValueError."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(message)
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(message)
    return result


def _to_int_in(value: Any, allowed: tuple[int, ...], message: str) -> int:
    """Convert a non-boolean integer in ``allowed`` or raise ValueError."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(message)
    numeric = float(value)
    if not math.isfinite(numeric) or int(numeric) != numeric or int(numeric) not in allowed:
        raise ValueError(message)
    return int(numeric)


def vector(
    row: Mapping[str, Any],
    fields: Sequence[str],
    *,
    area_center: float = 50.0,
    area_unit: float = 10.0,
) -> list[float]:
    """Build the ordered feature vector matching ``fields`` for a listing row."""
    if area_unit <= 0 or not math.isfinite(area_unit) or not math.isfinite(area_center):
        raise ValueError('面积标准化参数须为有效数值。')
    area = (float(row['area_m2']) - area_center) / area_unit
    two = int(row['rooms']) - 1
    values: dict[str, float] = dict(zip(BASE, [1.0, area, float(two)]))
    values.update({'板块_' + place: float(int(place == row['market'])) for place in AREAS[1:]})
    values.update(
        dict(zip(EXTRA[:3], (float(int(row[k])) for k in ('elevator', 'metro', 'south'))))
    )
    values.update({'楼层_' + floor: float(int(floor == row['floor_band'])) for floor in BANDS[1:]})
    values[INTERACTION] = area * two
    values[AREA_SQ] = area ** 2
    try:
        return [values[field] for field in fields]
    except KeyError as exc:
        raise ValueError(f'未知特征字段：{exc.args[0]}') from exc


def estimate(bundle: Mapping[str, Any], row: Mapping[str, Any]) -> dict[str, Any]:
    """Estimate whole-unit asking rent and high-rent probability from a model bundle."""
    if not isinstance(bundle, Mapping) or any(k not in bundle for k in _REQUIRED_BUNDLE_KEYS):
        raise ValueError('模型配置缺少必要字段。')
    if not isinstance(row, Mapping):
        raise ValueError('输入房源信息须为映射对象。')
    missing = [k for k in _REQUIRED_ROW_KEYS if k not in row]
    if missing:
        raise ValueError(f'缺少必要房源字段：{", ".join(missing)}。')

    rooms = _to_int_in(row['rooms'], (1, 2), '请选择支持的挂牌板块、户型与楼层。')
    if row['market'] not in AREAS or row['floor_band'] not in BANDS:
        raise ValueError('请选择支持的挂牌板块、户型与楼层。')

    area_range = bundle['area_range']
    if len(area_range) != 2 or area_range[0] > area_range[1]:
        raise ValueError('模型面积范围配置无效。')
    area = _to_finite_float(row['area_m2'], '输入面积须在建模样本面积范围内。')
    if not area_range[0] <= area <= area_range[1]:
        raise ValueError('输入面积须在建模样本面积范围内。')

    normalized = dict(row)
    normalized['rooms'] = rooms
    normalized['area_m2'] = area
    for tag in ('elevator', 'metro', 'south'):
        normalized[tag] = _to_int_in(row[tag], (0, 1), '标签值须为0或1。')

    area_center = float(bundle.get('area_center_m2', 50.0))
    area_unit = float(bundle.get('area_unit_m2', 10.0))

    def linear(model: Mapping[str, Any]) -> float:
        features = vector(normalized, model['fields'], area_center=area_center, area_unit=area_unit)
        return sum(a * b for a, b in zip(features, model['coef'], strict=True))

    rent = linear(bundle['ols'])
    if 'boost' in bundle:
        model = bundle['boost']
        # 梯度提升树按单精度特征分裂，叶节点含学习率。
        features = array('f', vector(normalized, model['fields'], area_center=area_center, area_unit=area_unit))
        rent = model['base']
        for node in model['trees']:
            while isinstance(node, list):
                node = node[2] if features[node[0]] <= node[1] else node[3]
            rent += node
    z = linear(bundle['logit'])
    prob = 1.0 / (1.0 + math.exp(-max(-_LOGIT_CLAMP, min(_LOGIT_CLAMP, z))))
    typical = bundle['coverage'].get(f"{normalized['market']}|{rooms}", {})
    return {
        'estimated_monthly_rent': rent,
        'probability': prob,
        'predicted_high': prob >= bundle['cutoff'],
        'threshold_yuan': bundle['threshold'],
        'fit_support': typical,
        'above_turning_point': None if 'boost' in bundle else area > (bundle.get('turning_area_m2') or math.inf),
    }


def budget(
    rent: float,
    share: float = 1.0,
    months: int = 3,
    monthly_extra: float = 0.0,
    deposit_months: float = 1,
    payment_months: int = 1,
    one_time: float = 0,
) -> dict[str, float]:
    """每笔金额按分四舍五入。押金只占用签约现金，一次性个人费用只收一次。"""
    rent_val = _to_finite_float(rent, '金额与押金月数须为非负有限数值。')
    extra_val = _to_finite_float(monthly_extra, '金额与押金月数须为非负有限数值。')
    deposit_val = _to_finite_float(deposit_months, '金额与押金月数须为非负有限数值。')
    share_val = _to_finite_float(share, '分摊比例须在(0,1]之间，期间须为正整数月。')
    months_val = _to_finite_float(months, '分摊比例须在(0,1]之间，期间须为正整数月。')

    if min(rent_val, extra_val, deposit_val) < 0:
        raise ValueError('金额与押金月数须为非负有限数值。')
    if not 0 < share_val <= 1 or months_val < 1 or int(months_val) != months_val:
        raise ValueError('分摊比例须在(0,1]之间，期间须为正整数月。')

    cycle = _to_finite_float(payment_months, '付款周期须为正整数月。')
    fixed = _to_finite_float(one_time, '一次性费用须为非负数。')
    if cycle < 1 or int(cycle) != cycle or fixed < 0:
        raise ValueError('付款周期须为正整数月，一次性费用须为非负数。')

    def rounded(amount):
        return int(Decimal(str(amount)).quantize(Decimal('1'), rounding=ROUND_HALF_UP))

    def cents(amount):
        return rounded(Decimal(str(amount)) * 100)

    personal = rounded(cents(rent_val) * Decimal(str(share_val)))
    monthly = personal + cents(extra_val)
    deposit = rounded(personal * Decimal(str(deposit_val)))
    upfront = personal * min(int(months_val), int(cycle)) + deposit + cents(extra_val) + cents(fixed)
    return {
        'personal_rent': personal / 100,
        'monthly_cost': monthly / 100,
        'period_cost': (monthly * int(months_val) + cents(fixed)) / 100,
        'refundable_deposit': deposit / 100,
        'first_month_cash': upfront / 100,
    }


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for single-listing rent estimation."""
    parser = argparse.ArgumentParser(description='浦东整租挂牌情景估计')
    parser.add_argument('--market', choices=AREAS, default='川沙')
    parser.add_argument('--rooms', type=int, choices=[1, 2], default=2)
    parser.add_argument('--area', type=float, default=65)
    parser.add_argument('--floor', choices=BANDS, default='中层')
    for tag in ('elevator', 'metro', 'south'):
        parser.add_argument('--' + tag, type=int, choices=[0, 1], default=1)
    parser.add_argument('--model', type=Path, default=ROOT / 'models/model.json')
    parser.add_argument('--boost', action='store_true', help='使用同目录下的增强月租模型 boost.json')
    args = parser.parse_args(argv)
    try:
        bundle = json.loads(args.model.read_text(encoding='utf-8'))
        if args.boost:
            bundle['boost'] = json.loads(args.model.with_name('boost.json').read_text(encoding='utf-8'))
        row = dict(vars(args), area_m2=args.area, floor_band=args.floor)
        print(json.dumps(estimate(bundle, row), ensure_ascii=False, indent=2))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f'错误：{exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

