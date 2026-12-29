"""独立核对扩展数据口径、分组、预算误判、区间和网页一致性。"""
import csv
import hashlib
import json
import math
import re
import unittest

import numpy as np
import pandas as pd

from common import ROOT, budget, estimate
from import_june import KEYWORDS, tags
from prepare import grouped
from settings import MONTH, MAX_DATA_BYTES, K, TARGET_COVERAGE
from sources import ARCHIVE, COMBINED, OUTPUT, SOURCES, combine, prepare_archive

TABLES = ROOT/'report/tables'
REPORT = json.loads((TABLES/'decision_analysis.json').read_text(encoding='utf-8'))
SAMPLE = pd.read_csv(COMBINED, keep_default_na=False)


class JuneChecks(unittest.TestCase):
    def test_snapshot(self):
        self.assertEqual(MONTH, '2026-06')
        self.assertEqual(set(SAMPLE.month), {MONTH})
        self.assertTrue(SAMPLE.id.is_unique)
        self.assertEqual(len(SAMPLE), 2669)
        self.assertEqual(SAMPLE['sample'].value_counts().to_dict(),
                         dict(main=1262,more=377,fang=988,beike=42))
        self.assertEqual(set(SAMPLE.district), {'浦东新区'})
        self.assertEqual(set(SAMPLE.platform), {'安居客','房天下','贝壳'})
        self.assertEqual(set(SAMPLE.price_type), {'挂牌'})
        self.assertTrue(SAMPLE.area_m2.between(15,200).all() and SAMPLE.rent.gt(0).all())
        self.assertTrue(SAMPLE.rooms.isin([1,2]).all())
        self.assertEqual(SAMPLE.rental_type.eq('未核实').sum(), 648)
        extra = SAMPLE[SAMPLE.batch=='补录']
        self.assertEqual(extra.platform.value_counts().to_dict(),{'安居客':39,'房天下':241,'贝壳':20})
        self.assertTrue(extra.rental_type.eq('整租').all())
        self.assertEqual(len(pd.read_csv(ARCHIVE/'fang_type_evidence.csv')),23)
        self.assertTrue(set('|'.join(SAMPLE.attributes).split('|'))<=set(KEYWORDS)|{''})
        self.assertEqual(tags('精装 900元/月'),tags('精装 5500元/月'))
        self.assertLess(sum(p.stat().st_size for p in (ROOT/'data').rglob('*') if p.is_file()), MAX_DATA_BYTES)
        source = prepare_archive()
        with COMBINED.open(encoding='utf-8-sig', newline='') as file:
            combined = list(csv.DictReader(file))
        self.assertEqual(combined, [{k:'' if v is None else str(v) for k,v in r.items()} for r in combine(source)])
        self.assertEqual(len([x for x in source['fang'] if 'lon' in x]), 187)
        self.assertEqual({r['district'] for r in csv.DictReader(
            (ARCHIVE/'more_listings.csv').read_text(encoding='utf-8-sig').splitlines())}, {'浦东'})

    def test_expanded_budget(self):
        rows = pd.read_csv(TABLES/'pudong_budget.csv')
        self.assertEqual(len(rows),32)
        self.assertEqual(rows.to_dict('records'),REPORT['pudong_budget'])
        for r in rows.itertuples():
            sample = SAMPLE[SAMPLE.rooms==r.rooms]
            if r.scope=='有整租标记':
                sample = sample[sample.rental_type=='整租']
            self.assertEqual(len(sample),r.n)
            self.assertEqual(sample.rent.median(),r.median)
            self.assertEqual((sample.rent/r.rooms+r.fee<=r.budget).sum(),r.affordable)

    def test_platforms(self):
        pred = pd.read_csv(TABLES/'platform_predictions.csv')
        self.assertEqual(set(pred.id),set(SAMPLE.id))
        self.assertTrue(pred.id.is_unique)
        self.assertTrue(np.isfinite(pred.pred).all() and pred.pred.gt(0).all())
        self.assertEqual(pred.groupby(['platform','group']).fold.nunique().max(), 1)
        data = SAMPLE.merge(pred, on=['id','rent','platform','price_type','sample'], validate='1:1')
        self.assertEqual(len(data),len(pred))
        for col in ['community','address']:
            names = data[col].str.normalize('NFKC').str.replace(r'\s+', '', regex=True).str.lower()
            group = data[names!=''].groupby(['platform',names]).fold.nunique()
            self.assertEqual(group.max(),1)
        for platform, items in data.groupby('platform'):
            self.assertEqual(set(items.fold), set(range(1,K+1)))
            for fold, sub in items.groupby('fold'):
                train = items[items.fold!=fold]
                np.testing.assert_allclose(sub.baseline, train.rent.mean())
            result = next(r for r in REPORT['platforms'] if r['platform']==platform and r['scope']=='全量')
            self.assertEqual(result['n'],len(items))
            self.assertEqual(result['nonpositive'],items.linear_control.le(0).sum())
            self.assertAlmostEqual(result['mae'], (items.pred-items.rent).abs().mean(), places=4)
            self.assertAlmostEqual(result['rmse'], math.sqrt(((items.pred-items.rent)**2).mean()), places=4)

    def test_paired(self):
        pred = pd.read_csv(TABLES/'paired_predictions.csv')
        self.assertEqual(pred.id.tolist(),SAMPLE[SAMPLE.batch=='原样本'].id.tolist())
        # 补录前按挂牌编号与旧验证折生成的指纹，防止比较时重排小区。
        fingerprint = ''.join(f'{r.id}|{int(r.fold)}\n' for r in pred.itertuples()).encode()
        self.assertEqual(hashlib.sha256(fingerprint).hexdigest(),
                         '73f3543f2252eea4eeac914860d4c63f51dfb5a89f565f636d4932baf54f9487')
        full = SAMPLE.assign(group=grouped(SAMPLE.to_dict('records')))
        for row in REPORT['paired']:
            part = pred[pred.platform==row['platform']]
            extra = full[(full.platform==row['platform']) & (full.batch=='补录')]
            for fold,valid in part.groupby('fold'):
                self.assertEqual(set(valid.added_n),{int((~extra.group.isin(valid.group)).sum())})
                self.assertFalse(set(valid.group) & set(part[part.fold!=fold].group))
            for col in ('ridge','same','pred'):
                error = part.rent-part[col]
                r2 = 1-(error**2).sum()/((part.rent-part.rent.mean())**2).sum()
                self.assertAlmostEqual(row[col+'_r2'],r2,places=6)
                self.assertAlmostEqual(row[col+'_mae'],error.abs().mean(),places=4)

    def test_enhanced(self):
        old = pd.read_csv(TABLES/'test_predictions.csv')
        test = pd.read_csv(TABLES/'boost_test.csv')
        self.assertEqual(test.id.tolist(), ('aj-'+old.listing_id.astype(str)).tolist())
        self.assertEqual(test.group.nunique(),67)
        full = SAMPLE.assign(group=grouped(SAMPLE.to_dict('records')))
        blocked = full[full.id.isin(test.id)].group.unique()
        extra = full[(full.platform=='安居客') & (full.batch=='补录') & ~full.group.isin(blocked)]
        self.assertEqual(len(extra),24)
        self.assertEqual([row['n'] for row in REPORT['live']['test']],[993,993,993+len(extra)])
        bundle = json.loads((ROOT/'models/model.json').read_text(encoding='utf-8'))
        bundle['boost'] = json.loads((ROOT/'models/boost.json').read_text(encoding='utf-8'))
        outside = old.loc[old.area_m2<bundle['area_range'][0]]
        self.assertEqual(len(outside),1)
        with self.assertRaises(ValueError):
            estimate(bundle,outside.iloc[0].to_dict())
        bundle['area_range'][0] = old.area_m2.min()
        results = [estimate(bundle,row) for row in old.to_dict('records')]
        np.testing.assert_allclose([r['estimated_monthly_rent'] for r in results],test.boost,rtol=0,atol=1e-5)
        np.testing.assert_allclose([r['probability'] for r in results],old.prob,atol=1e-8)
        for r in REPORT['live']['costs']:
            idx = old.rooms==r['rooms']
            ok = test.rent[idx]/r['rooms']+r['fee']<=r['budget']
            for name in ('original','boost'):
                pick = test[name][idx].map(lambda p:budget(p,1/r['rooms'],monthly_extra=r['fee'])['monthly_cost'])<=r['budget']
                self.assertEqual(r[name+'_missed'],(ok&~pick).sum())
                self.assertEqual(r[name+'_over'],(~ok&pick).sum())

    def test_html(self):
        html = (ROOT/'系统演示.html').read_text(encoding='utf-8')
        payload = json.loads(re.search(r'<script[^>]*id="data"[^>]*>(.*?)</script>',html,re.S)[1])
        checksum = hashlib.sha256(COMBINED.read_bytes()).hexdigest()
        external = payload['external']
        self.assertEqual(payload['decision'],REPORT)
        self.assertEqual(payload['boost'],json.loads((ROOT/'models/boost.json').read_text(encoding='utf-8')))
        self.assertEqual(external['checksum'],checksum)
        self.assertEqual(REPORT['checksum'],checksum)
        self.assertEqual(external['month'],MONTH)
        self.assertEqual(external['total'],len(SAMPLE))
        self.assertEqual(external['district'],'浦东新区')
        self.assertEqual(set(external)-{'checksum','month','district','total'},set(SOURCES)-{'main'})
        rows = payload['rows']+[item for key in SOURCES if key!='main' for item in external[key]]
        self.assertEqual(len(rows), len(SAMPLE))
        self.assertEqual({r['id']:r['rent'] for r in rows}, dict(zip(SAMPLE.id,SAMPLE.rent)))
        details = json.loads(OUTPUT.read_text(encoding='utf-8'))['extra']
        self.assertIn('标题与电梯标签冲突',details['87']['flags'])
        self.assertEqual(sum('lat' in x for x in details.values()), 70)

    def test_evaluation(self):
        rows = pd.read_csv(TABLES/'candidate_predictions.csv')
        self.assertEqual(len(rows),5*993)
        self.assertEqual(rows.groupby(['seed','group']).fold.nunique().max(), 1)
        self.assertTrue(rows.candidate.between(0,1).all())
        self.assertEqual((REPORT['wins_auc'],REPORT['wins_brier']), (24,23))
        band = REPORT['interval']
        data = pd.read_csv(TABLES/'prediction_intervals.csv')
        self.assertTrue(np.array_equal(data.inside, data.rent.between(data.lower,data.upper)))
        self.assertAlmostEqual(band['observed'], data.groupby('group').inside.all().mean())
        self.assertEqual(band['target'],TARGET_COVERAGE)
        self.assertEqual((band['fit'],band['calibration_groups'],band['test_groups']),(764,67,67))
        self.assertEqual(round(band['radius'],2),1240.02)
        cases = [x for x in REPORT['errors'] if x['budget']==2000 and x['rooms']==2]
        self.assertEqual([(r['fee'],r['over'],r['missed']) for r in cases],[(0,14,8),(200,0,13)])

    def test_payments(self):
        self.assertEqual(budget(4000,.5,3,200,1,3,500),
                         dict(personal_rent=2000,monthly_cost=2200,period_cost=7100,
                              refundable_deposit=2000,first_month_cash=8700))
        self.assertEqual(budget(4000,.5,2,200,1,3,500)['first_month_cash'],6700)
        self.assertEqual(budget(1200.01,.5)['personal_rent'],600.01)
        for key,value in [('one_time',-1),('payment_months',0),('payment_months',1.1)]:
            with self.assertRaises(ValueError):
                budget(4000,**{key:value})


if __name__=='__main__':
    unittest.main()
