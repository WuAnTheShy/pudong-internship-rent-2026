"""Validate the frozen upstream CSV. Preserve source-row references and group related adverts."""
import hashlib
import re
import unicodedata
import pandas as pd
from common import AREAS, ROOT

RAW = ROOT / 'data/raw/anjuke_candidates_clean.csv'
SHA256 = 'fd19b2668b7514e764365dd0f6a8dd9c7d953061d40cabd8425318f89d57f3d8'


def key(text):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', str(text))).lower()


def iqr_bounds(series):
    """Compute descriptive boxplot fences. No records are trimmed or used as features."""
    q1, q3 = series.quantile([0.25, 0.75])
    distance = 1.5 * (q3 - q1)
    return q1 - distance, q3 + distance


def grouped(rows):
    # Same normalized community OR street address connects advertisements.
    parents = list(range(len(rows)))
    def find(i):
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i
    seen = {}
    for i, row in enumerate(rows):
        for kind in ('community', 'address'):
            identifier = (kind, key(row[kind]))
            if identifier[1] not in ('', '-', '暂无', '未知'):
                previous = seen.setdefault(identifier, i)
                parents[find(i)] = find(previous)
    return [f'G{find(i)+1:04d}' for i in range(len(rows))]


def prepare():
    if hashlib.sha256(RAW.read_bytes()).hexdigest() != SHA256:
        raise ValueError('原始文件与已核验版本不一致')
    source = pd.read_csv(RAW, keep_default_na=False)
    if len(source) != 1262 or source.source_url.duplicated().any():
        raise ValueError('候选数量或链接唯一性发生变化')
    rows = []
    for i, r in enumerate(source.itertuples(index=False), 2):
        evidence = r.raw_evidence
        amount = re.search(r'(\d+(?:\.\d+)?)\s*元/月\s*$', evidence)
        units = re.findall(r'([12]室1厅)\s*\|\s*([\d.]+)平米\s*\|', evidence)
        if not any(layout == r.layout and float(area) == r.area_m2 for layout,area in units):
            raise ValueError(f'原文户型或面积不一致，第{i}行')
        mode = re.search(r'\s整租\s', evidence)
        if not (mode and amount and float(amount[1]) == r.rent and r.rent > 0 and r.area_m2 > 0
                and r.city == '上海' and r.district_business.startswith('浦东-')
                and r.layout in ('1室1厅', '2室1厅')):
            raise ValueError(f'请核验原始记录第{i}行')
        floor = re.match(r'(低层|中层|高层)', r.floor)
        total = re.search(r'共(\d+)层', r.floor)
        # Use only the upstream tags after their last listing-mode marker.
        tags = r.tags.rsplit('整租', 1)[-1].strip().split()
        market = r.district_business.split('-', 1)[1]
        rows.append(dict(source_row=i, listing_id=r.source_url.rsplit('/', 1)[-1], search_area=r.source_area,
                         market=market, community=re.sub(r'^\s*7日内实拍验真\s*', '', r.community).strip(),
                         address=r.address, rent=int(r.rent), area_m2=float(r.area_m2), rooms=int(r.layout[0]),
                         floor_band=floor[1] if floor else '未标', floors_total=int(total[1]) if total else None,
                         south=int(bool(set(tags) & {'朝南','南北','西南','东南'})), elevator=int('有电梯' in tags),
                         metro=int(any(re.search('号线|机场联络线|磁悬浮', tag) for tag in tags)),
                         core=int(market in AREAS), corrected_name=int('7日内实拍验真' in r.community)))
    df = pd.DataFrame(rows)
    df['area_flag'] = ~df.area_m2.between(*iqr_bounds(df.area_m2))
    df['rent_flag'] = ~df.rent.between(*iqr_bounds(df.rent))
    df['group'] = grouped(rows)
    df['same_attributes'] = df.duplicated(['group','rooms','area_m2','rent','floor_band','floors_total'],keep=False)
    return df


if __name__ == '__main__':
    print(prepare().groupby(['core','rooms']).size())

