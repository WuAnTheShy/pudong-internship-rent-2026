"""将论文数据、模型和前端打包成可离线使用的单文件网页。"""
from budget_scenarios import representatives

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
    model = load('models/model.json')
    test = {int(x['source_row']): x for x in rows('report/tables/test_predictions.csv')}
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
        r.update({k:x[k] for k in ('search_area','group')})
        r.update({k:x[k] in ('True','1') for k in ('corrected_name','area_flag')})
        r['similar']=x['same_attributes']=='True'
        if r['similar']:
            r['first_row'] = first[r['source_row']]
            r['floors_total'] = int(float(x['floors_total'])) if x['floors_total'] else None
        r['id'] = 'aj-' + x['listing_id']
        listings.append(r)
    folds = [[int(x['seed']), int(x['fold']),float(x['ols_rmse']),float(x['rmse'])]
             for x in rows('report/tables/model_folds.csv') if x['model']=='面积二次项']
    assert len(folds)==25 and len(test)==sum(x['split']=='测试' for x in listings)
    cv = rows('report/tables/cv_repeats.csv')
    metrics = load('report/tables/evaluation.json')
    selection = metrics['selection']
    auc = metrics['classification'][selection['classification']]['auc']
    scenarios = rows('report/tables/budget_scenarios.csv')
    budgets = sorted({int(t['monthly_budget']) for t in scenarios})
    fees = sorted({int(t['extra_per_person']) for t in scenarios})
    comparison = rows('report/tables/model_comparison.csv')
    regression = {k: metrics['regression'][k] for k in ('扩展线性回归', '面积二次项')}
    payload = dict(model=model, rows=listings, folds=folds, auc=auc,
                   sample=metrics['sample'], splits=metrics['splits'], regression=regression,
                   reference_cutoff=selection['original_f1_cutoff'], comparison=comparison,
                   budgets=budgets, fees=fees, paper_quote=4000,
                   cv_auc=sum(float(t['auc']) for t in cv)/len(cv))
    read = lambda path: (CODE/path).read_text(encoding='utf-8')
    engine = read('application.js')
    html = read('demo.html.in').replace('<!--STYLE-->', '<style>'+read('demo.css')+'</style>')
    html = html.replace('__MONTH__', '2026 年 6 月').replace('__MAIN_COUNT__', f'{len(listings):,}')
    html = html.replace('__ROOM__', base64.b64encode((CODE/'room.jpg').read_bytes()).decode('ascii'))
    scripts = [engine, read('finder.js'), read('demo.js'), read('insights.js')]
    html = html.replace('<!--SCRIPT-->','<script>'+'\n'.join(scripts)+'</script>')
    html = html.replace('<!--DATA-->',json.dumps(payload,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<',r'\u003c'))
    output = ROOT/'系统演示.html'
    output.write_text(html,encoding='utf-8')
    return output

if __name__ == '__main__':
    print(build())
