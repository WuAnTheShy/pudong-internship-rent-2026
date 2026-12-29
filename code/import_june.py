"""从公开归档提取浦东 6 月房源事实。仅读本地文件，不保存联系人和网页。"""
import argparse
import csv
import hashlib
import html
import io
import re
import json
from pathlib import Path

from common import ROOT

ARCHIVE = ROOT / 'data/archive'
INPUTS = {
    'anjuke_all_target_v3.json': '1c04fcea77949bd2edf4e01a1262c73f889fe9d9aaa4e2fa8471fd1c12128ab9',
    'anjuke_merged.json': '9a09ea9691764d06d12f8bbc3ee37a83dbec92b1f773909c12b26bdaeb74dbe2',
    'beike_parsed.json': 'c6ac5bea5797bb408da7e2efd6cd295281a4d82193355c3c75bf5aee52939ee9',
}


def export_csv(path, records):
    if not records:
        raise ValueError('没有可用的记录')
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        out = csv.DictWriter(f, fieldnames=list(records[0]), lineterminator='\n')
        out.writeheader()
        out.writerows(records)
    print(path.name, len(records), hashlib.sha256(path.read_bytes()).hexdigest())


# 仅提取预先定义的房源描述。严禁把报价、标题数字、搜索价档、链接或评分用作模型特征。
KEYWORDS = {
    '复式': '复式|复试|阁楼|挑高|loft',
    '独卫': '独卫|独立卫浴|独立卫生间|独厨独卫',
    '独厨': '独厨|独立厨房|独立厨卫',
    '阳台': '阳台|露台|院子',
    '装修': '精装|豪装|精修|全新装修',
    '简装': '简装|毛坯|老装修',
    '公寓': '公寓|酒店|商住|商务楼',
    '卧室出租': '主卧|次卧|单间|隔断|分租',
    '民用': '民用水电|民水民电',
    '近地铁': '地铁|轨交|轨道交通',
}
NEW_INPUTS = ['anjuke_candidates_raw.csv','beike_raw.json'] + [
    'fang_'+s+'.html' for s in ('bei','beicai_zr','jinqiao_zr','kang','kangqiao_zr',
                                'sanlin_zr','zhang','zhangjiang_zr','zhoupu_zr')
]


def tags(text):
    return '|'.join(name for name, pattern in KEYWORDS.items() if re.search(pattern,text,re.I))


def total_floors(text):
    match = re.search(r'共(\d+)层',text)
    return int(match[1]) if match else ''


def listings(folder):
    with (ROOT/'data/raw/anjuke_candidates_clean.csv').open(encoding='utf-8-sig', newline='') as f:
        seen = {r['source_url'].split('/')[-1] for r in csv.DictReader(f)}
    records = []
    for name, sha in INPUTS.items():
        data = (folder/name).read_bytes()
        if hashlib.sha256(data).hexdigest() != sha:
            raise ValueError(f'{name} 与固定版本不同')
        beike = name.startswith('beike')
        for index, r in enumerate(json.loads(data), 1):
            if not re.fullmatch(r'[12]室\d厅', r['layout']) or '浦东-'+r['business_area'] not in r['address']:
                continue
            if beike:
                if not r['title'].startswith('整租·'):
                    continue
            elif r['rental_type'] != '整租' or '整租' not in r['tags']:
                continue
            uid = r['url'].split('/')[-1].removesuffix('.html')
            if uid in seen:
                continue
            seen.add(uid)
            floor = (r.get('floor_level') or r.get('floor') or '').replace('楼层','层')
            records.append(dict(district='浦东', file=name, index=index, url=r['url'], community=r['community'],
                                market=r['business_area'], address=r.get('street_address',''),
                                layout=r['layout'], area_m2=r['area_m2'], rent=r['rent_int'],
                                orientation=r['orientation'], floor=floor or '未标',
                                subway=r.get('subway_lines',''), elevator=int(r['has_elevator']) if not beike else '',
                                floors_total=total_floors(r.get('details','')), attributes=tags(r['title'])))
    return records


def extra_records(folder):
    """回查原始列表，按卡片上的行政区、整租标志和户型识别有效记录。"""
    for name in NEW_INPUTS:
        raw = (folder/name).read_bytes()
        if name.endswith('.csv'):
            for n,r in enumerate(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))),2):
                evidence = r['raw_evidence']
                if (r['city']!='上海' or not r['district_business'].startswith('浦东-') or
                        r['district_business'] not in evidence or not r['community'] or
                        re.search('商业|工厂|园区|广场|中心', r['community']) or ' 整租 ' not in evidence):
                    continue
                match = re.search(r'([12]室\d厅)\|([\d.]+)平米\|',evidence)
                rent = re.search(r'(\d+)\s*元/月\s*$',evidence)
                if not (match and match[1]==r['layout'] and float(match[2])==float(r['area_m2'])
                        and rent and rent[1]==r['rent']):
                    continue
                label = evidence.rsplit(' 整租 ',1)[-1]
                floor = re.match('高层|中层|低层',r['floor'])
                lines = re.findall(r'[\d/]+号线|机场联络线|磁悬浮',label)
                yield dict(file=name, position=n, district='浦东', id='aj-'+r['source_url'].split('/')[-1],
                           market=r['district_business'][3:], community=r['community'], address=r['address'],
                           layout=r['layout'], area_m2=float(r['area_m2']), rent=int(r['rent']),
                           floor=floor[0] if floor else '未标', south=int(any(t in ('朝南','南北','西南','东南') for t in label.split())),
                           floors_total=total_floors(r['floor']),
                           subway=' '.join(lines), elevator=int('有电梯' in label), attributes=tags(r['title']))
        elif name.endswith('.json'):
            for n,r in enumerate(json.loads(raw),1):
                link = re.fullmatch(r'https://sh\.zu\.ke\.com/zufang/(SH\d+)\.html',r['url'])
                mt = re.search(r'浦东-([^-/]+)-([^/]+)\s*/\s*([\d.]+)㎡\s*/\s*([^/]+?)\s*/\s*([12]室\d厅)\d+卫',r['info'])
                if not (mt and link and r['title'].startswith('整租·') and mt[5] in r['title']):
                    continue
                floor = re.search('[高中低]楼层',r['info'])
                yield dict(file=name, position=n, district='浦东', id='bk-'+link[1],
                           market=mt[1].strip(), community=mt[2].strip(), address='',
                           layout=mt[5], area_m2=float(mt[3]), rent=int(r['rent']),
                           floor=floor[0].replace('楼层','层') if floor else '未标',
                           south=int('南' in mt[4]), floors_total='', subway='', elevator='', attributes=tags(r['title']))
        else:
            for n, card in enumerate(re.findall(r'<dl class="list [^"]*".*?</dl>',raw.decode('utf8'),re.S),1):
                paragraphs = [html.unescape(re.sub('<[^>]+>', '',x)).strip()
                              for x in re.findall(r'<p[^>]*>(.*?)</p>',card,re.S)]
                link = re.search(r'/chuzu/(\d+_\d+_\d+\.htm)',card)
                addr = next((s for s in paragraphs if s.startswith('浦东-')), '')
                desc = next((s for s in paragraphs if s.startswith('整租|')), '')
                layout = re.match(r'整租\|([12]室\d厅)\|([\d.]+)㎡\|(.+)',desc)
                rent = re.fullmatch(r'(\d+)元/月',paragraphs[-1])
                if not (link and addr and layout and rent):
                    continue
                _,market,community = addr.split('-',2)
                subway = next((s for s in paragraphs if re.search(r'站约?\d+米', s)), '')
                title = paragraphs[paragraphs.index(desc)-1]
                yield dict(file=name, position=n, district='浦东', id='ft-'+link[1], market=market,
                           community=community, address='', layout=layout[1], area_m2=float(layout[2]),
                           rent=int(rent[1]), floor='未标', south=int('南' in layout[3]),
                           floors_total='', subway=subway.removeprefix('距').rstrip('。'), elevator='', attributes=tags(title))


def supplement(folder, more):
    manifest = json.loads((ARCHIVE/'manifest.json').read_text(encoding='utf8'))
    for name in NEW_INPUTS:
        if hashlib.sha256((folder/name).read_bytes()).hexdigest() != manifest['inputs'][name]:
            raise ValueError(f'补录版本不符 {name}')
    with (ROOT/'data/raw/anjuke_candidates_clean.csv').open(encoding='utf-8-sig',newline='') as f:
        seen = {'aj-'+r['source_url'].split('/')[-1] for r in csv.DictReader(f)}
    seen.update(('bk-' if r['file']=='beike_parsed.json' else 'aj-')+
                r['url'].split('/')[-1].removesuffix('.html') for r in more)
    fang = json.loads((ARCHIVE/'fang_listings_all.json').read_text(encoding='utf8'))
    seen.update('ft-'+r['source_id'] for r in fang)
    missing = {'ft-'+r['source_id'] for r in fang if '整租|' not in r.get('raw_text','')}
    selected, evidence = {}, {}
    for row in extra_records(folder):
        if row['id'] in missing:
            evidence.setdefault(row['id'],row)
        if row['id'] in seen or not 15<=row['area_m2']<=200 or row['rent']<=0:
            continue
        old = selected.setdefault(row['id'],row)
        if any(old[k]!=row[k] for k in ('community','layout','area_m2','rent')):
            raise ValueError(f'同一房源出现冲突 {row["id"]}')
    return list(selected.values()), list(evidence.values())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--listings', type=Path, required=True, help='固定版本原始挂牌文件所在目录')
    args = parser.parse_args()
    more = listings(args.listings)
    extra, evidence = supplement(args.listings, more)
    export_csv(ARCHIVE/'more_listings.csv', more)
    export_csv(ARCHIVE/'supplement.csv', extra)
    export_csv(ARCHIVE/'fang_type_evidence.csv', evidence)
