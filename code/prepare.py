"""Validate the frozen upstream CSV. Preserve source-row references and group related adverts."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
import hashlib
import re
from typing import Any
import unicodedata

import pandas as pd

from common import AREAS, ROOT

RAW = ROOT / 'data/raw/anjuke_candidates_clean.csv'
SHA256 = 'fd19b2668b7514e764365dd0f6a8dd9c7d953061d40cabd8425318f89d57f3d8'
EXPECTED_ROWS = 1262
REQUIRED_COLUMNS = frozenset({
    'source_url', 'raw_evidence', 'layout', 'area_m2', 'rent', 'city',
    'district_business', 'floor', 'tags', 'source_area', 'community', 'address',
})
MISSING_IDENTIFIERS = frozenset({'', '-', '暂无', '未知'})
SOUTH_TAGS = frozenset({'朝南', '南北', '西南', '东南'})

_RENT_RE = re.compile(r'(\d+(?:\.\d+)?)\s*元/月\s*$')
_UNIT_RE = re.compile(r'([12]室1厅)\s*\|\s*([\d.]+)平米\s*\|')
_WHOLE_RENT_RE = re.compile(r'\s整租\s')
_FLOOR_BAND_RE = re.compile(r'(低层|中层|高层)')
_FLOORS_TOTAL_RE = re.compile(r'共(\d+)层')
_METRO_RE = re.compile(r'号线|机场联络线|磁悬浮')
_VERIFIED_PREFIX_RE = re.compile(r'^\s*7日内实拍验真\s*')


def key(text: Any) -> str:
    """Normalize community or street text for deduplication and grouping."""
    if text is None or (isinstance(text, float) and pd.isna(text)):
        return ''
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', str(text))).lower()


def iqr_bounds(series: pd.Series) -> tuple[float, float]:
    """Compute descriptive boxplot fences. No records are trimmed or used as features."""
    if series.empty:
        raise ValueError('无法对空序列计算四分位距边界')
    q1, q3 = series.quantile([0.25, 0.75])
    distance = 1.5 * (q3 - q1)
    return float(q1 - distance), float(q3 + distance)


def grouped(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    """Connect advertisements sharing the same normalized community or street address."""
    parents = list(range(len(rows)))

    def find(i: int) -> int:
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    seen: dict[tuple[str, str], int] = {}
    for i, row in enumerate(rows):
        for kind in ('community', 'address'):
            identifier = (kind, key(row.get(kind, '')))
            if identifier[1] not in MISSING_IDENTIFIERS:
                previous = seen.setdefault(identifier, i)
                parents[find(i)] = find(previous)
    return [f'G{find(i) + 1:04d}' for i in range(len(rows))]


def prepare() -> pd.DataFrame:
    """Verify the frozen raw CSV and return the cleaned, grouped listings DataFrame."""
    if not RAW.is_file():
        raise FileNotFoundError(f'缺少原始数据文件：{RAW}')
    if hashlib.sha256(RAW.read_bytes()).hexdigest() != SHA256:
        raise ValueError('原始文件与已核验版本不一致')
    source = pd.read_csv(RAW, keep_default_na=False)
    missing_cols = sorted(REQUIRED_COLUMNS - set(source.columns))
    if missing_cols:
        raise ValueError(f'原始 CSV 缺少必要字段：{", ".join(missing_cols)}')
    if len(source) != EXPECTED_ROWS or source.source_url.duplicated().any():
        raise ValueError('候选数量或链接唯一性发生变化')

    rows: list[dict[str, Any]] = []
    for i, r in enumerate(source.itertuples(index=False), 2):
        evidence = str(r.raw_evidence)
        amount = _RENT_RE.search(evidence)
        units = _UNIT_RE.findall(evidence)
        if not any(layout == r.layout and float(area) == r.area_m2 for layout, area in units):
            raise ValueError(f'原文户型或面积不一致，第{i}行')
        mode = _WHOLE_RENT_RE.search(evidence)
        if not (
            mode and amount and float(amount[1]) == r.rent and r.rent > 0 and r.area_m2 > 0
            and r.city == '上海' and str(r.district_business).startswith('浦东-')
            and r.layout in ('1室1厅', '2室1厅')
        ):
            raise ValueError(f'请核验原始记录第{i}行')
        floor_text = str(r.floor)
        floor = _FLOOR_BAND_RE.match(floor_text)
        total = _FLOORS_TOTAL_RE.search(floor_text)
        # Use only the upstream tags after their last listing-mode marker.
        tags = str(r.tags).rsplit('整租', 1)[-1].strip().split()
        market = str(r.district_business).split('-', 1)[1]
        community_raw = str(r.community)
        rows.append(dict(
            source_row=i,
            listing_id=str(r.source_url).rsplit('/', 1)[-1],
            search_area=r.source_area,
            market=market,
            community=_VERIFIED_PREFIX_RE.sub('', community_raw).strip(),
            address=r.address,
            rent=int(r.rent),
            area_m2=float(r.area_m2),
            rooms=int(r.layout[0]),
            floor_band=floor[1] if floor else '未标',
            floors_total=int(total[1]) if total else None,
            south=int(bool(set(tags) & SOUTH_TAGS)),
            elevator=int('有电梯' in tags),
            metro=int(any(_METRO_RE.search(tag) for tag in tags)),
            core=int(market in AREAS),
            corrected_name=int('7日内实拍验真' in community_raw),
        ))

    df = pd.DataFrame(rows)
    # Compare areas within layout, before excluding sparse markets. Keep every listing.
    df['area_flag'] = df.groupby('rooms')['area_m2'].transform(
        lambda areas: ~areas.between(*iqr_bounds(areas))
    )
    df['rent_flag'] = ~df.rent.between(*iqr_bounds(df.rent))
    df['group'] = grouped(rows)
    df['same_attributes'] = df.duplicated(
        ['group', 'rooms', 'area_m2', 'rent', 'floor_band', 'floors_total'],
        keep=False,
    )
    return df


if __name__ == '__main__':
    print(prepare().groupby(['core', 'rooms']).size())

