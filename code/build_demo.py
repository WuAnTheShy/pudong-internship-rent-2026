"""Build the portable, network-free rental demo from the current project outputs."""
from budget_scenarios import representatives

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
        listings.append(r)
    folds = [[int(x['seed']), int(x['fold']),float(x['ols_rmse']),float(x['rmse'])]
             for x in rows('report/tables/model_folds.csv') if x['model']=='面积二次项']
    assert len(folds)==25 and len(test)==sum(x['split']=='测试' for x in listings)
    cv = rows('report/tables/cv_repeats.csv')
    auc = load('report/tables/evaluation.json')['classification']['普通逻辑回归（完整变量）']['auc']
    payload = dict(model=model, rows=listings, folds=folds, auc=auc,
                   cv_auc=sum(float(t['auc']) for t in cv)/len(cv))
    read = lambda path: (CODE/path).read_text(encoding='utf-8')
    engine = read('application.js')
    html = read('demo.html.in').replace('<!--STYLE-->', '<style>'+read('demo.css')+'</style>')
    html = html.replace('<!--SCENE-->',read('pudong.svg'))
    html = html.replace('<!--SCRIPT-->','<script>'+engine+'\n'+read('demo.js')+'</script>')
    html = html.replace('<!--DATA-->',json.dumps(payload,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<',r'\u003c'))
    output = ROOT/'系统演示.html'
    output.write_text(html,encoding='utf-8')
    return output

if __name__ == '__main__':
    print(build())
