"""Build the portable, network-free rental demo from the current project outputs."""
from budget_scenarios import representatives
from settings import BUDGETS, FEES, MAX_DATA_BYTES, MONTH, PAPER_QUOTE
from sources import COMBINED, DISTRICT, SOURCES, validate_files
import hashlib
import base64

import csv
import json
from pathlib import Path

CODE = Path(__file__).resolve().parent
ROOT = CODE.parent

def load(path):
    return json.loads((ROOT/path).read_text(encoding='utf-8'))

def rows(path):
    with (ROOT/path).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

def build():
    validate_files()
    if sum(f.stat().st_size for f in (ROOT/'data').rglob('*') if f.is_file()) > MAX_DATA_BYTES:
        raise ValueError('数据目录超出容量上限')
    model = load('models/model.json')
    external = load('data/processed/sources.json')
    details = external.pop('extra')
    test = {int(x['source_row']): x for x in rows('report/tables/test_predictions.csv')}
    boosted = {int(x['source_row']): x for x in rows('report/tables/boost_test.csv')}
    listings = []
    source = rows('data/processed/listings.csv')
    first = representatives(source)
    for x in source:
        r = {k: x[k] for k in ('community','market','floor_band','split')}
        r.update({k: int(x[k]) for k in ('rooms','rent','south','metro','elevator','source_row')})
        r['area_m2'] = float(x['area_m2'])
        if r['split'] == '测试':
            t = test[r['source_row']]
            assert float(t['rent']) == r['rent']
            r.update({k:float(t[k]) for k in ('pred','prob','pred_linear')})
            enhanced = boosted.pop(r['source_row'])
            if enhanced['id']!='aj-'+x['listing_id'] or float(enhanced['rent'])!=r['rent']:
                raise ValueError('梯度提升测试结果和原挂牌不符')
            r['boost_pred'] = float(enhanced['boost'])
        r.update({k:x[k] for k in ('search_area','group')})
        r.update({k:x[k] in ('True','1') for k in ('corrected_name','area_flag')})
        r['similar']=x['same_attributes']=='True'
        if r['similar']:
            r['first_row'] = first[r['source_row']]
            r['floors_total'] = int(float(x['floors_total'])) if x['floors_total'] else None
        r.update(details.get(str(r['source_row']), {}))
        r['id'] = 'aj-' + x['listing_id']
        listings.append(r)
    folds = [[int(x['seed']), int(x['fold']),float(x['ols_rmse']),float(x['rmse'])]
             for x in rows('report/tables/model_folds.csv') if x['model']=='面积二次项']
    assert len(folds)==25 and len(test)==sum(x['split']=='测试' for x in listings)
    cv = rows('report/tables/cv_repeats.csv')
    metrics = load('report/tables/evaluation.json')
    decision = load('report/tables/decision_analysis.json')
    checksum = hashlib.sha256(COMBINED.read_bytes()).hexdigest()
    if (external['month'] != MONTH or external['district'] != DISTRICT or
            external['checksum'] != checksum or decision['checksum'] != checksum):
        raise ValueError('月份或回归结果与合并数据不一致，请先运行 run_analysis.py')
    validation = {r['id']:r for r in rows('report/tables/platform_predictions.csv')}
    for key in SOURCES:
        for item in listings if key=='main' else external[key]:
            v = validation.pop(item['id'])
            if v['sample'] != key or float(v['rent']) != item['rent']:
                raise ValueError('平台折外预测与网页数据不一致')
            item.update(fold=int(v['fold']), platform_pred=round(float(v['pred']), 2))
    if validation or boosted:
        raise ValueError('存在没有匹配挂牌的预测')
    auc = metrics['classification'][model['logit']['name']]['auc']
    if metrics['selection'] != load('models/selection.json') or model['cutoff'] != metrics['selection']['cutoff']:
        raise ValueError('评估结果与当前模型不一致，请运行完整流程')
    payload = dict(model=model, boost=load('models/boost.json'), rows=listings, folds=folds, auc=auc, external=external,
                   decision=decision, sample=metrics['sample'], splits=metrics['splits'],
                   reference_cutoff=metrics['selection']['original_f1_cutoff'],
                   budgets=BUDGETS, fees=FEES, paper_quote=PAPER_QUOTE,
                   cv_auc=sum(float(t['auc']) for t in cv)/len(cv))
    read = lambda path: (CODE/path).read_text(encoding='utf-8')
    engine = read('application.js')
    html = read('demo.html.in').replace('<!--STYLE-->', '<style>'+read('demo.css')+'</style>')
    year, month = map(int, MONTH.split('-'))
    html = html.replace('__MONTH__', f'{year} 年 {month} 月')
    html = html.replace('__MAIN_COUNT__', f'{len(listings):,}')
    html = html.replace('__ROOM__', base64.b64encode((CODE/'room.jpg').read_bytes()).decode('ascii'))
    scripts = [engine, read('finder.js'), read('demo.js'), read('insights.js')]
    html = html.replace('<!--SCRIPT-->','<script>'+'\n'.join(scripts)+'</script>')
    html = html.replace('<!--DATA-->',json.dumps(payload,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<',r'\u003c'))
    output = ROOT/'系统演示.html'
    output.write_text(html,encoding='utf-8')
    return output

if __name__ == '__main__':
    print(build())
