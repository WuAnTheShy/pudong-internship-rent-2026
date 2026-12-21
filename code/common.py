"""Portable inference for whole-unit asking rents. Uses only Python's standard library."""
import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AREAS = ['金桥', '川沙', '曹路', '周浦', '康桥', '北蔡', '御桥', '张江', '唐镇']
BANDS = ['中层', '低层', '高层', '未标']
BASE = ['截距', '面积每10㎡', '两室']
LOCATION = ['板块_' + area for area in AREAS[1:]]
EXTRA = ['电梯标签', '轨交标签', '含南朝向标签', '楼层_低层', '楼层_高层', '楼层_未标']
FULL = BASE + LOCATION + EXTRA
INTERACTION = '两室×面积每10㎡'


def vector(row, fields):
    area = (float(row['area_m2']) - 50) / 10
    two = int(row['rooms']) - 1
    values = dict(zip(BASE, [1, area, two]))
    values.update({'板块_' + place: int(place == row['market']) for place in AREAS[1:]})
    values.update(dict(zip(EXTRA[:3], (int(row[k]) for k in ['elevator', 'metro', 'south']))))
    values.update({'楼层_' + floor: int(floor == row['floor_band']) for floor in BANDS[1:]})
    values[INTERACTION] = area * two
    return [values[field] for field in fields]


def estimate(bundle, row):
    rooms = row['rooms']
    area = float(row['area_m2'])
    if row['market'] not in AREAS or rooms not in (1, 2) or row['floor_band'] not in BANDS:
        raise ValueError('请选择支持的挂牌板块、户型与楼层。')
    if not math.isfinite(area) or not bundle['area_range'][0] <= area <= bundle['area_range'][1]:
        raise ValueError('输入面积须在建模样本面积范围内。')
    if any(row[k] not in (0, 1) for k in ('elevator', 'metro', 'south')):
        raise ValueError('标签值须为0或1。')
    def linear(model):
        return sum(a*b for a, b in zip(vector(row, model['fields']), model['coef'], strict=True))
    rent = linear(bundle['ols'])
    z = linear(bundle['logit'])
    prob = 1 / (1 + math.exp(-max(-700, min(700, z))))
    typical = bundle['coverage'].get(f"{row['market']}|{rooms}", {})
    return {'estimated_monthly_rent': rent, 'probability': prob,
            'predicted_high': prob >= bundle['cutoff'], 'threshold_yuan': bundle['threshold'],
            'fit_support': typical}


def budget(rent, share=1.0, months=3, monthly_extra=0.0, deposit_months=1):
    nums = [rent, share, months, monthly_extra, deposit_months]
    if any(not math.isfinite(v) for v in nums) or min(rent, monthly_extra, deposit_months) < 0:
        raise ValueError('金额与押金月数须为非负有限数值。')
    if not 0 < share <= 1 or months < 1 or int(months) != months:
        raise ValueError('分摊比例须在(0,1]之间，期间须为正整数月。')
    personal = rent * share
    return {'personal_rent': personal, 'monthly_cost': personal + monthly_extra,
            'period_cost': (personal + monthly_extra) * months, 'refundable_deposit': personal * deposit_months,
            'first_month_cash': personal * (1 + deposit_months) + monthly_extra}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='浦东整租挂牌情景估计')
    parser.add_argument('--market', choices=AREAS, default='川沙')
    parser.add_argument('--rooms', type=int, choices=[1, 2], default=2)
    parser.add_argument('--area', type=float, default=65)
    parser.add_argument('--floor', choices=BANDS, default='中层')
    for tag in ['elevator', 'metro', 'south']:
        parser.add_argument('--' + tag, type=int, choices=[0, 1], default=1)
    args = parser.parse_args()
    bundle = json.loads((ROOT / 'models/model.json').read_text(encoding='utf-8'))
    row = dict(vars(args), area_m2=args.area, floor_band=args.floor)
    print(json.dumps(estimate(bundle, row), ensure_ascii=False, indent=2))

