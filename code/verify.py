"""Independent checks of the source, split, held-out metrics and public inference."""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import subprocess
import sys
import unittest

import numpy as np
import pandas as pd
from pypdf import PdfReader
from scipy.special import expit
from sklearn.metrics import confusion_matrix, roc_auc_score

from common import FULL, ROOT, budget, estimate, vector
from prepare import RAW, SHA256, grouped, iqr_bounds, key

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
        for rooms, lo, hi, count in [(1,15.8125,80.1125,34),(2,28.4,98.0,3)]:
            group = DATA.loc[DATA.rooms.eq(rooms)]
            np.testing.assert_allclose(iqr_bounds(group.area_m2), (lo,hi))
            self.assertTrue(group.area_flag.equals(~group.area_m2.between(lo,hi)))
            self.assertEqual(int(group.area_flag.sum()),count)
            self.assertEqual(int((group.area_m2 < lo).sum()),0)
        self.assertEqual(int(DATA.area_flag.sum()),37)
        self.assertEqual(int(TEST.area_flag.sum()),3)
        self.assertEqual(TEST.area_flag.tolist(), DATA.loc[DATA.split.eq('测试')].set_index('source_row').loc[TEST.source_row].area_flag.tolist())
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

    def test_quadratic_and_linear_baseline(self):
        base = json.loads((ROOT/'models/linear_baseline.json').read_text(encoding='utf-8'))
        self.assertEqual(base['fields'], FULL)
        self.assertEqual(MODEL['ols']['fields'], FULL + ['面积二次项'])
        x = np.array([vector(r, FULL) for r in TEST.to_dict('records')])
        z = (TEST.area_m2.to_numpy()-50)/10
        np.testing.assert_allclose(x @ base['coef'], TEST.pred_linear)
        np.testing.assert_allclose(np.column_stack([x,z**2]) @ MODEL['ols']['coef'], TEST.pred)
        for area, expected in [(75, False),(76, True)]:
            self.assertEqual(estimate(MODEL,dict(TEST.iloc[0],area_m2=area))['above_turning_point'], expected)

    def test_predictions_and_metrics(self):
        for model_key, col, log in [('ols', 'pred', False), ('logit', 'prob', True)]:
            m = MODEL[model_key]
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
                self.active = tag=='script' and dict(attrs).get('id')=='data'
            def handle_data(self, data):
                if getattr(self,'active',False):
                    self.value = json.loads(data)
        parser=Payload()
        html = (ROOT/'系统演示.html').read_text(encoding='utf-8')
        parser.feed(html)
        self.assertEqual(parser.value['model'],MODEL)
        self.assertEqual(len(parser.value['rows']),len(DATA))
        self.assertIn('普通逻辑回归', html)
        self.assertIn('分组交叉验证', html)
        self.assertEqual(len(parser.value['folds']),25)
        self.assertEqual(sum(x['area_flag'] for x in parser.value['rows']),37)
        self.assertEqual(len(list(ROOT.glob('*.html'))),1)

    def test_latex_paper(self):
        paper = REPORT / '项目报告.pdf'
        self.assertEqual(list(REPORT.rglob('项目报告.pdf')), [paper])
        source = (REPORT / 'latex' / '项目报告.tex').read_text(encoding='utf-8')
        pdf = PdfReader(paper)
        self.assertIn('LaTeX', pdf.metadata.creator or '')
        self.assertEqual(pdf.metadata.title, '上海浦东整租房源的租金评估与预算分析')
        sections = [entry.title for entry in pdf.outline if hasattr(entry, 'title')]
        for topic in ('整套月租回归估计', '高报价识别', '模型诊断', '交叉验证'):
            self.assertIn(topic, source)
            self.assertTrue(any(topic in heading for heading in sections), topic)
        for page in pdf.pages:
            self.assertIsNotNone(page.get_contents())

    def test_input_validation_edge_cases(self):
        base = {
            'market': '川沙', 'rooms': 2, 'area_m2': 65, 'floor_band': '中层',
            'elevator': 1, 'metro': 1, 'south': 1,
        }
        invalid_rows = [
            {**base, 'market': '花木'},
            {**base, 'rooms': 3},
            {**base, 'rooms': True},
            {**base, 'floor_band': '顶层'},
            {**base, 'area_m2': math.nan},
            {**base, 'area_m2': math.inf},
            {**base, 'area_m2': 5.0},
            {**base, 'area_m2': 500.0},
            {**base, 'elevator': 2},
            {**base, 'metro': True},
            {**base, 'south': -1},
            {k: v for k, v in base.items() if k != 'area_m2'},
        ]
        for row in invalid_rows:
            with self.assertRaises(ValueError):
                estimate(MODEL, row)
        with self.assertRaises(ValueError):
            estimate({}, base)

        invalid_budgets = [
            (-100, 0.5, 3, 0, 1),
            (4000, 0.0, 3, 0, 1),
            (4000, 1.2, 3, 0, 1),
            (4000, 0.5, 0, 0, 1),
            (4000, 0.5, 2.5, 0, 1),
            (4000, 0.5, 3, -10, 1),
            (4000, 0.5, 3, 0, -1),
            (math.nan, 0.5, 3, 0, 1),
            (True, 0.5, 3, 0, 1),
            (4000, 0.5, True, 0, 1),
        ]
        for args in invalid_budgets:
            with self.assertRaises(ValueError):
                budget(*args)

    def test_grouping_and_normalization(self):
        self.assertEqual(key(' ＡＢＣ　小区 1期 '), 'abc小区1期')
        self.assertEqual(key(None), '')
        self.assertEqual(key(float('nan')), '')
        rows = [
            {'community': '甲小区', 'address': '一号路1号'},
            {'community': '乙小区', 'address': '一号路1号'},
            {'community': '乙小区', 'address': '二号路2号'},
            {'community': '暂无', 'address': '-'},
            {'community': '未知', 'address': ''},
        ]
        groups = grouped(rows)
        self.assertEqual(groups[0], groups[1])
        self.assertEqual(groups[1], groups[2])
        self.assertNotEqual(groups[3], groups[4])
        with self.assertRaises(ValueError):
            iqr_bounds(pd.Series([], dtype=float))

    def test_cli_and_js_parity(self):
        proc = subprocess.run(
            [
                sys.executable, str(ROOT / 'code/common.py'),
                '--market', '川沙', '--rooms', '2', '--area', '65',
                '--floor', '中层', '--south', '1', '--elevator', '1', '--metro', '1',
            ],
            capture_output=True, text=True, encoding='utf-8', check=True,
        )
        cli_out = json.loads(proc.stdout)
        self.assertEqual(round(cli_out['estimated_monthly_rent']), 3693)
        self.assertFalse(cli_out['predicted_high'])

        bad_proc = subprocess.run(
            [sys.executable, str(ROOT / 'code/common.py'), '--area', '9999'],
            capture_output=True, text=True, encoding='utf-8', check=False,
        )
        self.assertNotEqual(bad_proc.returncode, 0)

        node = shutil.which('node')
        if node:
            script = (
                "const fs = require('fs');"
                "const { evaluateApartment, expenses } = require('./code/application.js');"
                "const model = JSON.parse(fs.readFileSync('./models/model.json', 'utf8'));"
                "const row = {market:'川沙',rooms:2,area_m2:65,floor_band:'中层',elevator:1,metro:1,south:1};"
                "const est = evaluateApartment(model, row);"
                "const exp = expenses(4000, 0.5, 3, 200, 1);"
                "let badThrown = 0;"
                "for (const fn of ["
                "  () => evaluateApartment(model, {...row, elevator: true}),"
                "  () => evaluateApartment(model, {...row, area_m2: 999}),"
                "  () => expenses(-1, 0.5, 3, 0, 1),"
                "  () => expenses(4000, 0.5, 2.5, 0, 1),"
                "]) { try { fn(); } catch { badThrown++; } }"
                "console.log(JSON.stringify({est, exp, badThrown}));"
            )
            js_proc = subprocess.run(
                [node, '-e', script], cwd=ROOT,
                capture_output=True, text=True, encoding='utf-8', check=True,
            )
            js_out = json.loads(js_proc.stdout)
            py_est = estimate(MODEL, {'market': '川沙', 'rooms': 2, 'area_m2': 65,
                                      'floor_band': '中层', 'elevator': 1, 'metro': 1, 'south': 1})
            py_exp = budget(4000, 0.5, 3, 200, 1)
            self.assertAlmostEqual(js_out['est']['rent'], py_est['estimated_monthly_rent'], places=9)
            self.assertAlmostEqual(js_out['est']['prob'], py_est['probability'], places=12)
            self.assertEqual(js_out['est']['high'], py_est['predicted_high'])
            self.assertAlmostEqual(js_out['exp']['monthly'], py_exp['monthly_cost'], places=9)
            self.assertAlmostEqual(js_out['exp']['period'], py_exp['period_cost'], places=9)
            self.assertAlmostEqual(js_out['exp']['initial'], py_exp['first_month_cash'], places=9)
            self.assertEqual(js_out['badThrown'], 4)


if __name__ == '__main__':
    unittest.main(verbosity=2)

