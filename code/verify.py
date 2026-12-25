"""Independent checks of the source, split, held-out metrics and public inference."""
import csv
import hashlib
import json
from pathlib import Path
import unittest

import numpy as np
import pandas as pd
from pypdf import PdfReader
from scipy.special import expit
from sklearn.metrics import confusion_matrix, roc_auc_score
from common import ROOT, FULL, budget, estimate, vector
from prepare import RAW, SHA256

REPORT = ROOT/'report'
DATA = pd.read_csv(ROOT/'data/processed/listings.csv')
TEST = pd.read_csv(REPORT/'tables/test_predictions.csv')
MODEL = json.loads((ROOT/'models/model.json').read_text(encoding='utf-8'))
RESULTS = json.loads((REPORT/'tables/evaluation.json').read_text(encoding='utf-8'))


class ProjectChecks(unittest.TestCase):
    def test_source_lineage(self):
        self.assertEqual(hashlib.sha256(RAW.read_bytes()).hexdigest(), SHA256)
        raw = pd.read_csv(RAW)
        self.assertEqual(len(DATA),1262)
        self.assertEqual(DATA.listing_id.nunique(),1262)
        self.assertEqual(DATA.source_row.tolist(),list(range(2,len(raw)+2)))
        np.testing.assert_equal(DATA.rent.to_numpy(),raw.rent.to_numpy())
        self.assertTrue(raw.raw_evidence.str.contains(r'\s整租\s').all())
        self.assertLess(sum(p.stat().st_size for p in (ROOT/'data').rglob('*') if p.is_file()),10_000_000)

    def test_coverage_and_tags(self):
        self.assertEqual(DATA.rooms.value_counts().to_dict(),{1:926,2:336})
        self.assertEqual(DATA.query('core==0').market.value_counts().to_dict(),{'花木':2,'王港':1})
        self.assertEqual(int((DATA.floor_band=='未标').sum()),138)
        self.assertEqual(int(DATA.floors_total.isna().sum()),2)
        self.assertTrue(DATA.area_flag.equals(~DATA.area_m2.between(15.6,86.0)))
        self.assertEqual(int(DATA.area_flag.sum()),38)
        self.assertFalse(DATA.rent_flag.any())
        self.assertEqual(int(((DATA.rooms==2)&(DATA.rent==4000)).sum()),51)
        for name in ['south','metro','elevator']:
            self.assertTrue(set(DATA[name]) <= {0,1})

    def test_split_and_outcome(self):
        d = DATA[DATA.core==1]
        for col in ['group','community','address','listing_id']:
            self.assertEqual(d.groupby(col).split.nunique().max(),1)
        self.assertEqual(d[d.split=='训练'].rent.quantile(.75),MODEL['threshold'])
        self.assertEqual(set(d[d.split=='测试'].listing_id),set(TEST.listing_id))
        self.assertEqual(MODEL['fit_rows'],len(d[d.split!='测试']))
        self.assertTrue((TEST.high==(TEST.rent>=MODEL['threshold'])).all())

    def test_predictions_and_metrics(self):
        for key,col,log in [('ols','pred',False),('logit','prob',True)]:
            m = MODEL[key]
            x = np.array([vector(r,m['fields']) for r in TEST.to_dict('records')])
            v = x @ m['coef']
            np.testing.assert_allclose(TEST[col],expit(v) if log else v,atol=1e-9)
        r = RESULTS['regression'][MODEL['ols']['name']]
        c = RESULTS['classification'][MODEL['logit']['name']]
        self.assertAlmostEqual((TEST.rent-TEST.pred).abs().mean(),r['mae'])
        self.assertAlmostEqual(roc_auc_score(TEST.high,TEST.prob),c['auc'])
        self.assertEqual(confusion_matrix(TEST.high,TEST.prob>=MODEL['cutoff']).tolist(),c['cm'])
        self.assertAlmostEqual(((TEST.high-TEST.prob)**2).mean(),c['brier'])

    def test_ordinary_logit_and_l2_controls(self):
        import statsmodels.api as sm
        selection=json.loads((ROOT/'models/selection.json').read_text(encoding='utf-8'))
        self.assertEqual(selection,RESULTS['selection'])
        primary=MODEL['logit']
        self.assertEqual(primary['name'],selection['classification'])
        self.assertEqual(primary['fields'],FULL)
        self.assertEqual((primary['penalty'],primary['strength']),('none',0))
        # Independent, unpenalized maximum-likelihood fit on the development rows.
        dev=DATA[DATA.split.isin(['训练','验证'])]
        x=np.array([vector(row,FULL) for row in dev.to_dict('records')])
        fit=sm.Logit((dev.rent>=MODEL['threshold']).astype(int).to_numpy(),x).fit(disp=False)
        np.testing.assert_allclose(primary['coef'],fit.params,atol=1e-7)
        controls=json.loads((ROOT/'models/comparisons.json').read_text(encoding='utf-8'))
        self.assertNotIn(primary['name'],controls)
        l2=[k for k,m in controls.items() if m['penalty']=='l2']
        self.assertEqual(sorted(controls[k]['strength'] for k in l2),[.1,1,10])
        best=min(l2,key=lambda k:selection['classification_validation'][k]['brier'])
        self.assertEqual(best,selection['l2_comparator'])
        for k,m in controls.items():
            z=np.array([vector(row,m['fields']) for row in TEST.to_dict('records')])
            p=expit(z @ m['coef'])
            scores=RESULTS['classification'][k]
            self.assertAlmostEqual(((TEST.high-p)**2).mean(),scores['brier'])
            self.assertEqual(confusion_matrix(TEST.high,p>=MODEL['cutoff']).tolist(),scores['cm'])
            if k==best:
                np.testing.assert_allclose(p,TEST.prob_l2,atol=1e-9)
                np.testing.assert_array_equal(p>=MODEL['cutoff'],TEST.pred_high_l2)

    def test_alert_thresholds(self):
        selection = RESULTS['selection']
        candidates = selection['cutoff_validation']
        chosen = max(candidates, key=lambda x: (min(x['recall'], x['precision']), x['f1'], -abs(x['cutoff']-.5)))
        self.assertEqual(chosen['cutoff'], MODEL['cutoff'])
        for scheme, column, cutoff in [('原方案','pred_high_original',selection['original_f1_cutoff']),
                                       ('均衡方案','pred_high',MODEL['cutoff'])]:
            rows = RESULTS['cutoff_comparison'][scheme]
            self.assertEqual(cutoff, rows['cutoff'])
            np.testing.assert_array_equal(TEST[column], TEST.prob >= cutoff)
            tn, fp, fn, tp = confusion_matrix(TEST.high, TEST[column]).ravel()
            self.assertEqual(rows['cm'], [[tn, fp], [fn, tp]])
            self.assertAlmostEqual(rows['precision'], tp/(tp+fp))
            self.assertAlmostEqual(rows['recall'], tp/(tp+fn))
            self.assertAlmostEqual(rows['f1'], 2*tp/(2*tp+fp+fn))

    def test_cost_and_scenario(self):
        b = budget(4000,.5,3,200,1)
        self.assertEqual([b[k] for k in ['monthly_cost','period_cost','first_month_cash','refundable_deposit']],
                         [2200,6600,4200,2000])
        self.assertEqual(budget(3500)['personal_rent'],3500)
        for row in TEST.to_dict('records'):
            if MODEL['area_range'][0] <= row['area_m2'] <= MODEL['area_range'][1]:
                result = estimate(MODEL,row)
                self.assertAlmostEqual(result['estimated_monthly_rent'],row['pred'])
                self.assertAlmostEqual(result['probability'],row['prob'])
                self.assertEqual(result['predicted_high'],bool(row['pred_high']))
            else:
                with self.assertRaises(ValueError):
                    estimate(MODEL,row)

    def test_report_and_interactive_payload(self):
        from html.parser import HTMLParser
        class Payload(HTMLParser):
            def handle_starttag(self, tag, attrs):
                self.active = tag=='script' and dict(attrs).get('id')=='payload'
            def handle_data(self, data):
                if getattr(self,'active',False):
                    self.value = json.loads(data)
        parser=Payload()
        parser.feed((REPORT/'研究报告与预算工具.html').read_text(encoding='utf-8'))
        self.assertEqual(parser.value['model'],MODEL)
        self.assertEqual(len(parser.value['rows']),len(DATA))
        pdf=PdfReader(REPORT/'项目报告.pdf')
        self.assertEqual(len(pdf.pages),8)
        self.assertIn('普通逻辑回归',pdf.pages[4].extract_text())
        self.assertIn('L2',pdf.pages[4].extract_text())
        for i,page in enumerate(pdf.pages,1):
            self.assertIn(f'{i} / 8',page.extract_text())


if __name__ == '__main__':
    unittest.main(verbosity=2)

