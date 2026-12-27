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


if __name__ == '__main__':
    unittest.main(verbosity=2)
