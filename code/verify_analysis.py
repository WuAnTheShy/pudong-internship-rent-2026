"""Reconcile supplementary tables with the frozen project inputs and published fits."""
from __future__ import annotations

import json
import unittest

import numpy as np
import pandas as pd

from analysis_io import MODEL, development
from common import FULL
from train import TABLES, matrix


def table(name):
    return pd.read_csv(TABLES / f'{name}.csv')


def stats(name):
    return json.loads((TABLES / f'{name}.json').read_text(encoding='utf-8'))


class AnalysisChecks(unittest.TestCase):
    def test_ols(self):
        dev = development()
        est, info = table('regression_summary'), stats('ols_diagnostics')
        self.assertEqual(list(est.term), FULL)
        np.testing.assert_allclose(est[['ci_low', 'ci_high']], MODEL['ols']['ci'], atol=1e-6)
        np.testing.assert_allclose(est.coef / est.cluster_se, est.t)
        self.assertEqual(info['df_denom'], dev.group.nunique() - 1)
        self.assertEqual(info['df_num'], len(FULL) - 1)
        self.assertTrue(est.p.between(0, 1).all())

        x = matrix(dev, FULL)
        vif = np.diag(np.linalg.inv(np.corrcoef(x[:, 1:], rowvar=False)))
        np.testing.assert_allclose(table('vif').vif, vif)
        cases = table('ols_influence')
        np.testing.assert_array_equal(cases.source_row, dev.source_row)
        np.testing.assert_allclose(cases.fitted + cases.residual, dev.rent)
        self.assertAlmostEqual(cases.leverage.sum(), len(FULL))
        self.assertEqual((cases.cooks_d > 4/len(dev)).sum(), info['cook_count'])
        self.assertEqual((cases.leverage > 2*len(FULL)/len(dev)).sum(), info['leverage_count'])

    def test_cv(self):
        from sklearn.metrics import roc_auc_score
        from cross_validation import K, SEEDS, folds
        dev = development()
        oof, results = table('cv_predictions'), table('cross_validation')
        self.assertEqual(len(results), K * len(SEEDS))
        self.assertEqual(len(oof), len(dev) * len(SEEDS))
        self.assertFalse(oof.duplicated(['seed', 'source_row']).any())
        self.assertTrue(oof.prob.between(0, 1).all())
        for seed, fold, a, b in folds(dev):
            part = oof.query('seed == @seed and fold == @fold')
            row = results.query('seed == @seed and fold == @fold').iloc[0]
            np.testing.assert_array_equal(part.source_row, dev.source_row.iloc[b])
            self.assertTrue(set(dev.group.iloc[a]).isdisjoint(part.group))
            self.assertAlmostEqual(row.mae, (part.pred - part.rent).abs().mean(), places=5)
            self.assertAlmostEqual(row.auc, roc_auc_score(part.high, part.prob))
            self.assertEqual(row.tp, ((part.prob >= MODEL['cutoff']) & (part.high == 1)).sum())
        for row in table('cv_repeats').itertuples():
            part = oof[oof.seed == row.seed]
            self.assertAlmostEqual(row.auc, roc_auc_score(part.high, part.prob))
            self.assertAlmostEqual(row.rmse, np.sqrt(((part.rent - part.pred)**2).mean()), places=5)
        with self.assertRaises(ValueError):
            next(folds(dev.assign(split='测试')))


if __name__ == '__main__':
    unittest.main(verbosity=2)
