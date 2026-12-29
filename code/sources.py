"""核验浦东同月挂牌，生成离线网页和分组回归的输入。"""
import csv
import hashlib
import json
import re

from common import ROOT
from import_june import ARCHIVE, export_csv, tags
from settings import MAX_DATA_BYTES, MONTH

MANIFEST = ARCHIVE / 'manifest.json'
OUTPUT = ROOT / 'data/processed/sources.json'
COMBINED = OUTPUT.with_name('pudong_202606.csv')
SOURCES = dict(main='安居客·原样本', more='安居客·扩展', fang='房天下', beike='贝壳')
DISTRICT = '浦东新区'


def read(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def validate_files():
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    archive = {p.name for p in ARCHIVE.iterdir() if p.is_file() and p != MANIFEST}
    if manifest['district'] != DISTRICT or manifest['month'] != MONTH or set(manifest['files']) != archive:
        raise ValueError('数据月份或快照文件与清单不一致')
    for name, digest in manifest['files'].items():
        if hashlib.sha256((ARCHIVE / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f'补充数据的版本发生变化：{name}')


def geo_fields(row, level):
    x, y = float(row['longitude']), float(row['latitude'])
    if not (121 < x < 122 and 30.7 < y < 31.6):
        return {}
    return dict(lon=x, lat=y, precision=level)


def prepare_archive():
    validate_files()
    sources = {k: [] for k in SOURCES if k!='main'}
    for n, r in enumerate(read(ARCHIVE/'more_listings.csv'), 2):
        beike = r['file']=='beike_parsed.json'
        link = re.fullmatch(r'https://sh\.zu\.ke\.com/zufang/(SH\d+)\.html' if beike else
                            r'https://sh\.zu\.anjuke\.com/g?fangyuan/(\d+)', r['url'])
        if r['district']!='浦东' or not link or not re.fullmatch(r'[12]室\d厅', r['layout']):
            raise ValueError(f'扩展挂牌第 {n} 行缺少有效链接或户型')
        sources['beike' if beike else 'more'].append(dict(
            id=('bk-' if beike else 'aj-')+link[1], source_row=n, market=r['market'],
            community=r['community'], address=r['address'], rooms=int(r['layout'][0]),
            halls=int(r['layout'][2]), area_m2=float(r['area_m2']), rent=int(r['rent']),
            floor_band=r['floor'], south=int('南' in r['orientation']),
            metro=None if beike else int(bool(r['subway'])), subway=r['subway'],
            attributes=r['attributes'], floors_total=r['floors_total'],
            elevator=None if beike else int(r['elevator']), detail='原记录标为整租，标签缺失不代表没有设施',
        ))
    geo = {r['source_id']: r for r in json.loads((ARCHIVE/'fang_listings_geo.json').read_text(encoding='utf-8'))}
    if any(r['district']!='浦东' for r in geo.values()):
        raise ValueError('房天下位置表含浦东以外的记录')
    records = json.loads((ARCHIVE/'fang_listings_all.json').read_text(encoding='utf-8'))
    recovered = {r['id']:r for r in read(ARCHIVE/'fang_type_evidence.csv')}
    for n, r in enumerate(records, 1):
        market, community = r['business_area'], r['community']
        if not community:
            market, community = re.search(r'浦东-([^\n-]+)-([^\n]+)', r['raw_text']).groups()
        location = geo.get(r['source_id'])
        if location and (location['rent'], location['community']) != (r['rent'], community):
            raise ValueError('地理数据和挂牌不一致')
        if r['district'] != '浦东' or not re.fullmatch(r'[12]室\d厅', r['layout']):
            raise ValueError('房天下的地区或户型不符')
        evidence = '整租|' in r.get('raw_text','')
        proof = recovered.pop('ft-'+r['source_id'],None)
        if proof:
            if (proof['district'],proof['market'],proof['community'],proof['layout'],float(proof['area_m2']),int(proof['rent'])) != (
                    '浦东',market,community,r['layout'],r['area_m2'],r['rent']):
                raise ValueError('原页的整租证据与挂牌不匹配')
            evidence = True
        sources['fang'].append(dict(
            id='ft-'+r['source_id'], source_row=n, market=market, community=community, rent=r['rent'],
            rooms=int(r['layout'][0]), halls=int(r['layout'][2]), area_m2=r['area_m2'],
            floor_band='未标', elevator=None, south=int('南' in r['orientation']),
            metro=int(bool(r['subway'])), subway=r['subway'], verified_type=evidence,
            attributes=tags(r['title']),
            detail='原文标为整租' if evidence else '未附整租原文，请先核实出租方式和计价单位',
            **(geo_fields(location, '小区') if location else {}),
        ))
    if recovered:
        raise ValueError('存在未匹配的房天下原页证据')
    for n, r in enumerate(read(ARCHIVE/'supplement.csv'), 2):
        key = {'aj': 'more', 'ft': 'fang', 'bk': 'beike'}.get(r['id'][:2])
        if (not key or r['district']!='浦东' or not re.fullmatch(r'[12]室\d厅', r['layout'])
                or not re.fullmatch(r'(aj-\d+|ft-\d+_\d+_\d+\.htm|bk-SH\d+)', r['id'])):
            raise ValueError(f'补录第 {n} 行地区、编号或户型不符')
        sources[key].append(dict(
            id=r['id'], source_row=n, added=True, market=r['market'], community=r['community'],
            address=r['address'], rooms=int(r['layout'][0]), halls=int(r['layout'][2]),
            area_m2=float(r['area_m2']), rent=int(r['rent']), floor_band=r['floor'],
            south=int(r['south']), metro=None if key=='beike' else int(bool(r['subway'])),
            subway=r['subway'], elevator=int(r['elevator']) if r['elevator'] else None,
            attributes=r['attributes'], floors_total=r['floors_total'], verified_type=True, detail='6 月补录，原文标为整租',
        ))
    return sources


def combine(sources):
    rows = []
    raw = read(ROOT/'data/raw/anjuke_candidates_clean.csv')
    with (ROOT/'data/processed/listings.csv').open(encoding='utf-8-sig', newline='') as f:
        main = [dict(r, id='aj-'+r['listing_id'], halls=1) for r in csv.DictReader(f)]
    for key, items in {'main': main, **sources}.items():
        for r in items:
            if (not r['community'] or not r['market'] or int(r['rooms']) not in (1,2)
                    or r['halls']<0 or not 15<=float(r['area_m2'])<=200 or int(r['rent'])<=0):
                raise ValueError(f'无效租赁数据 {r["id"]}')
            attributes = tags(raw[int(r['source_row'])-2]['title']) if key=='main' else r['attributes']
            distance = re.search(r'站约?(\d+)米', r.get('subway',''))
            subway = raw[int(r['source_row'])-2]['tags'] if key=='main' else r.get('subway','')
            lines = re.findall(r'[\d/]+号线|机场联络线|磁悬浮',subway)
            rows.append(dict(month=MONTH, sample=key, platform=SOURCES[key].split('·')[0],
                             batch='补录' if r.get('added') else '原样本',
                             price_type='挂牌', id=r['id'],
                             source_row=r['source_row'], district=DISTRICT,
                             market=r['market'], community=r['community'],
                             address=r.get('address',''), rooms=r['rooms'], halls=r['halls'],
                             area_m2=r['area_m2'], rent=r['rent'], south=r['south'],
                             floor_band=r['floor_band'], floors_total=r.get('floors_total'),
                             metro=r['metro'], elevator=r['elevator'], attributes=attributes,
                             subway_m=int(distance[1]) if distance else None, lines=' '.join(lines),
                             rental_type='整租' if r.get('verified_type',True) else '未核实'))
    if len({r['id'] for r in rows}) != len(rows):
        raise ValueError('同平台编号发生重复')
    return rows


def enrich():
    """地理位置按挂牌链接匹配，建成年代与车站信息仅在小区和地址完全相同时引用。"""
    raw = read(ROOT / 'data/raw/anjuke_candidates_clean.csv')
    if any(r['city']!='上海' or not r['district_business'].startswith('浦东-') for r in raw):
        raise ValueError('安居客主表含浦东以外的记录')
    points = {r['url']: r for r in read(ARCHIVE/'anjuke_shortlist_15km.csv')}
    if not set(points).issubset({r['source_url'] for r in raw}):
        raise ValueError('安居客位置表存在非主表记录')
    years = {(r['community'], r['address']): r['build_year'] for r in read(ARCHIVE/'zhangjiang_community_build_years.csv')}
    stations = read(ARCHIVE/'zhangjiang_shortlist_15km_geocoded.csv')
    if any(r['district']!='浦东' for r in stations):
        raise ValueError('站点对照表含浦东以外的记录')
    subway = {(r['community'], r['address']): r['subway'] for r in stations}
    details = {}
    for n, r in enumerate(raw, 2):
        extra = {}
        key = (r['community'].removeprefix('7日内实拍验真').strip(), r['address'])
        if key in years:
            extra['year'] = years[key]
        if key in subway:
            extra['subway'] = subway[key]
        point = points.get(r['source_url'])
        if point and point['geocode_precision'] in ('门址','门牌号','住宅区','道路'):
            extra.update(geo_fields(point, point['geocode_precision']))
        title = r['title']
        flags = []
        if re.search('步梯|无电梯|没电梯', title) and '有电梯' in r['tags']:
            flags.append('标题与电梯标签冲突')
        if re.search('单间|分租|朝南主卧配套', title):
            flags.append('核查是否整套出租')
        if re.search(r'两房|两室|二室|2室', title) and r['layout'].startswith('1'):
            flags.append('核对房间数')
        if flags:
            extra.update(flags=flags, evidence=title)
        hints = [word for word in ('可短租','民水民电','民用水电','免中介费','免佣','精装','毛坯','押一付一')
                 if word in title and '不'+word not in title]
        if hints:
            extra['detail'] = '标题提及' + '、'.join(hints) + '，需核实'
        if extra:
            details[str(n)] = extra
    return details


def main():
    sources = prepare_archive()
    OUTPUT.parent.mkdir(exist_ok=True)
    records = combine(sources)
    export_csv(COMBINED, records)
    payload = dict(**sources, extra=enrich(), month=MONTH, district=DISTRICT, total=len(records),
                   checksum=hashlib.sha256(COMBINED.read_bytes()).hexdigest())
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':'), allow_nan=False), encoding='utf-8')
    size = sum(p.stat().st_size for p in (ROOT/'data').rglob('*') if p.is_file())
    if size > MAX_DATA_BYTES:
        raise ValueError('数据目录已超出容量限制')
    print({SOURCES[k]: len(v) for k, v in sources.items()}, f'数据目录 {size:,} 字节')


if __name__ == '__main__':
    main()
