"""Reconcile supplementary tables with the frozen project inputs and published fits."""
from __future__ import annotations

import json
import unittest

import numpy as np
import pandas as pd

from analysis_io import MODEL, development
from common import FULL, QUADRATIC
from train import TABLES, matrix


def table(name):
    return pd.read_csv(TABLES / f'{name}.csv')


def stats(name):
    return json.loads((TABLES / f'{name}.json').read_text(encoding='utf-8'))


class AnalysisChecks(unittest.TestCase):
    def test_budget_scenarios(self):
        from train import PROCESSED
        listings = pd.read_csv(PROCESSED)
        scenarios = table('budget_scenarios').set_index(['monthly_budget', 'extra_per_person', 'rooms'])
        self.assertTrue(scenarios.index.is_unique)
        self.assertEqual(len(scenarios), 16)
        for (limit, fee, rooms), row in scenarios.iterrows():
            rent = listings.loc[listings.rooms == rooms, 'rent']
            monthly = rent / rooms + fee
            self.assertEqual(row.listings, len(rent))
            self.assertEqual(row.affordable, (monthly <= limit).sum())
            self.assertEqual(row.at_limit, (monthly == limit).sum())
            self.assertEqual(row.whole_rent_limit, (limit - fee) * rooms)
            self.assertAlmostEqual(row.affordable_pct, 100 * (monthly <= limit).mean(), places=2)
        for limit, one, two in [(1800, 2, 72), (2000, 3, 205), (2200, 3, 266), (2500, 92, 336)]:
            self.assertEqual(scenarios.loc[(limit, 0, 1), 'affordable'], one)
            self.assertEqual(scenarios.loc[(limit, 0, 2), 'affordable'], two)
        self.assertEqual(scenarios.loc[(2000, 0, 2), 'at_limit'], 51)
        self.assertEqual(scenarios.loc[(2000, 200, 2), 'affordable'], 72)

    def test_similarity_budget(self):
        from train import PROCESSED
        from budget_scenarios import representatives
        import csv
        with PROCESSED.open(encoding='utf-8-sig', newline='') as f:
            rows = list(csv.DictReader(f))
        df = pd.read_csv(PROCESSED).sort_values('source_row')
        key = ['group', 'rooms', 'area_m2', 'rent', 'floor_band', 'floors_total']
        kept = df.drop_duplicates(key, keep='first')
        first = df.groupby(key, dropna=False).source_row.transform('min')
        self.assertEqual(representatives(rows[::-1]), dict(zip(df.source_row, first)))
        self.assertTrue(df.same_attributes.equals(df.duplicated(key, keep=False)))
        self.assertFalse(df.group.isna().any())
        self.assertEqual(df.groupby('group').split.nunique().max(), 1)
        self.assertEqual((len(df), df.same_attributes.sum(), kept.same_attributes.sum(),
                          len(kept), len(df)-len(kept)), (1262, 231, 98, 1129, 133))
        self.assertEqual((df.rent.median(), kept.rent.median()), (3700, 3700))
        idx = ['monthly_budget','extra_per_person','rooms']
        ref = table('budget_scenarios').set_index(idx)
        comp = table('budget_similarity').set_index(idx)
        pd.testing.assert_frame_equal(ref, comp[ref.columns])
        for (limit, fee, rooms), row in comp.iterrows():
            sample = kept.loc[kept.rooms == rooms, 'rent']
            spending = sample / rooms + fee
            fraction = (spending <= limit).mean()
            self.assertEqual(row.kept_listings, len(sample))
            self.assertEqual(row.kept_affordable, (spending <= limit).sum())
            self.assertEqual(row.kept_at_limit, (spending == limit).sum())
            self.assertAlmostEqual(row.kept_affordable_pct, 100*fraction, places=2)
            self.assertAlmostEqual(row.change_pp, 100*(fraction-row.affordable/row.listings), places=2)

    def test_ols(self):
        dev = development()
        est, info = table('regression_summary'), stats('ols_diagnostics')
        self.assertEqual(list(est.term), QUADRATIC)
        np.testing.assert_allclose(est[['ci_low', 'ci_high']], MODEL['ols']['ci'], atol=1e-6)
        np.testing.assert_allclose(est.coef / est.cluster_se, est.t)
        self.assertEqual(info['df_denom'], dev.group.nunique() - 1)
        self.assertEqual(info['df_num'], len(QUADRATIC) - 1)
        self.assertTrue(est.p.between(0, 1).all())

        x = matrix(dev, QUADRATIC)
        vif = np.diag(np.linalg.inv(np.corrcoef(x[:, 1:], rowvar=False)))
        np.testing.assert_allclose(table('vif').vif, vif)
        cases = table('ols_influence')
        np.testing.assert_array_equal(cases.source_row, dev.source_row)
        np.testing.assert_allclose(cases.fitted + cases.residual, dev.rent)
        self.assertAlmostEqual(cases.leverage.sum(), len(QUADRATIC))
        self.assertEqual((cases.cooks_d > 4/len(dev)).sum(), info['cook_count'])
        self.assertEqual((cases.leverage > 2*len(QUADRATIC)/len(dev)).sum(), info['leverage_count'])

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

    def test_logit(self):
        from scipy.special import expit
        from scipy.optimize import approx_fprime
        from logistic_analysis import margin
        dev = development()
        est, info = table('logistic_summary'), stats('logistic_diagnostics')
        beta = np.array(MODEL['logit']['coef'])
        np.testing.assert_allclose(est.odds_ratio, np.exp(beta))
        np.testing.assert_allclose(est.or_low, np.exp(est.ci_low))
        np.testing.assert_allclose(est.or_high, np.exp(est.ci_high))
        self.assertAlmostEqual(info['lr'], 2*(info['log_likelihood'] - info['null_log_likelihood']))
        self.assertEqual(info['df_denom'], dev.group.nunique()-1)
        effects = table('logistic_margins').set_index('term')
        x = matrix(dev, FULL)
        for j in [1, 2, 3, 11, 16]:
            _, effect, grad = margin(x, beta, j)
            approx = approx_fprime(beta, lambda v: margin(x, v, j)[1], 1e-7)
            np.testing.assert_allclose(grad, approx, atol=1e-7)
            self.assertAlmostEqual(effects.loc[FULL[j], 'ame_pp'], effect*100)
        # Compare actual alternate data encodings, including switches from third markets.
        def prob(place):
            return expit(matrix(dev.assign(market=place), FULL) @ beta)
        self.assertAlmostEqual(effects.loc['板块_川沙', 'ame_pp'], 100*(prob('川沙')-prob('金桥')).mean())

    def test_comparison(self):
        from model_comparison import GRIDS, tune
        from cross_validation import folds
        dev = development()
        cv, detail = table('cross_validation'), table('model_folds')
        summary = table('model_comparison').set_index('model')
        base = detail[detail.model == MODEL['ols']['name']]
        np.testing.assert_allclose(cv[['seed','fold','mae','rmse','r2']], base[['seed','fold','mae','rmse','r2']])
        for name, rows in detail.groupby('model'):
            self.assertEqual(len(rows), len(cv))
            self.assertAlmostEqual(summary.loc[name, 'rmse_mean'], rows.rmse.mean(), places=5)
            self.assertEqual(summary.loc[name, 'better_folds'], (rows.delta_rmse < 0).sum())
        seed, fold, a, b = next(folds(dev))
        x = matrix(dev, FULL)[:, 1:]
        y = dev.rent.to_numpy()
        for name, grid in GRIDS.items():
            rows = detail[detail.model == name]
            self.assertTrue(rows.alpha.isin(grid).all())
            fit = tune(name, x[a], y[a], dev.group.to_numpy()[a], seed*10+fold)
            ref = rows[(rows.seed == seed) & (rows.fold == fold)].iloc[0]
            self.assertEqual(fit['reg'].alpha, ref.alpha)
            self.assertAlmostEqual(np.sqrt(np.mean((fit.predict(x[b])-y[b])**2)), ref.rmse, places=5)
            np.testing.assert_allclose(fit['scale'].mean_, x[a].mean(axis=0))
        quad = stats('quadratic_test')
        estimate = np.linalg.lstsq(np.column_stack([np.ones(len(dev)), x, x[:, 0]**2]), y, rcond=None)[0]
        self.assertAlmostEqual(quad['coef'], estimate[-1])

    def test_sensitivity(self):
        from cross_validation import K, SEEDS
        from sensitivity import BASELINE
        slices, test = table('group_errors'), table('test_predictions')
        self.assertEqual(slices.dimension.nunique(), 5)
        for _, d in slices.groupby('dimension'):
            self.assertEqual(d.n.sum(), len(test))
            self.assertEqual((d.tp.sum(), d.fp.sum(), d.fn.sum()), (78, 32, 28))
            self.assertAlmostEqual(np.average(d.bias, weights=d.n), test.error.mean(), places=6)
            self.assertAlmostEqual(np.average(d.mae, weights=d.n), test.error.abs().mean(), places=6)
        detail = table('sensitivity_folds')
        cv = table('cross_validation')
        for name, rows in detail.groupby('scenario'):
            np.testing.assert_array_equal(rows.n_valid, cv.n)
            self.assertEqual(len(rows), len(cv))
            if name == BASELINE:
                np.testing.assert_allclose(rows[['mae','rmse','auc','brier']], cv[['mae','rmse','auc','brier']])
                q = table('model_folds')
                np.testing.assert_allclose(rows.linear_rmse, q[q.model == '扩展线性回归'].rmse)
        summary = table('sensitivity').set_index('scenario')
        self.assertEqual(summary.loc['去除全部相似标记', 'affected_full'], 231)
        self.assertEqual(summary.loc['去除面积标记', 'affected_full'], 37)
        self.assertEqual(summary.loc['去除面积标记', 'affected_dev'], 34)
        self.assertEqual(summary.loc['去除面积标记和上限且相似留一', 'affected_dev'], 243)
        self.assertEqual(summary.loc['去除4500元挂牌', 'affected_full'], 167)
        for name, rows in detail.groupby('scenario'):
            # Each affected listing occurs in exactly K-1 training folds per repeat.
            self.assertEqual(rows.removed.sum(), summary.loc[name, 'affected_dev']*(K-1)*len(SEEDS))
        thresholds = table('threshold_sensitivity')
        self.assertEqual(len(thresholds), 17)
        now = thresholds[thresholds.current].iloc[0]
        self.assertEqual(now.cutoff, MODEL['cutoff'])
        repeats = table('cv_repeats')
        for metric in ['precision', 'recall', 'f1', 'fp', 'fn']:
            self.assertAlmostEqual(now['cv_'+metric+'_mean'], repeats[metric].mean())

    def test_area_residuals(self):
        from common import ROOT
        self.assertTrue((ROOT/'report/figures/area_residuals.png').is_file())
        full = pd.read_csv(ROOT/'data/processed/listings.csv')
        rows = full[full.split.eq('训练')].sort_values('source_row')
        points = table('area_residual_points').sort_values('source_row')
        self.assertEqual(len(points), 764)
        self.assertTrue(points.split.eq('训练').all())
        np.testing.assert_array_equal(points.source_row, rows.source_row)
        np.testing.assert_allclose(points.area_m2, rows.area_m2)
        np.testing.assert_allclose(points.rent, rows.rent)
        saved = table('area_residuals')
        self.assertEqual(len(saved), 6)
        self.assertTrue(saved.scope.eq('训练集').all())
        self.assertEqual(saved.n.sum(), len(rows))
        groups = np.digitize(rows.area_m2, [40, 50, 60, 70, 80])
        np.testing.assert_array_equal(saved.n, np.bincount(groups))
        np.testing.assert_array_equal(points.band, saved.band.to_numpy()[groups])
        np.testing.assert_allclose(saved.mean_area,
                                   np.bincount(groups, weights=rows.area_m2)/saved.n)
        for names, col in [(FULL, 'linear'), (QUADRATIC, 'quadratic')]:
            x = matrix(rows, names)
            y = rows.rent.to_numpy()
            coeff = np.linalg.lstsq(x, y, rcond=None)[0]
            if col == 'linear':
                self.assertAlmostEqual(coeff[1], 133.10632735, places=6)
            residual = y - x @ coeff
            np.testing.assert_allclose(points[col], residual, rtol=0, atol=1e-6)
            means = np.bincount(groups, weights=residual) / np.bincount(groups)
            np.testing.assert_allclose(saved[col+'_mean'], means, rtol=0, atol=1e-6)
            self.assertAlmostEqual(float(saved.n @ saved[col+'_mean'])/len(rows), 0, places=7)

    def test_figures(self):
        import xml.etree.ElementTree as ET
        from PIL import Image, ImageChops
        from common import ROOT
        dest = ROOT / 'report/figures/modeling'
        names = ['coefficients', 'vif', 'qq', 'cook_distance', 'confusion', 'precision_recall',
                 'thresholds', 'cross_validation', 'model_comparison', 'market_errors']
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        self.assertIn('(report/figures/modeling/svg)', readme)
        for name in names:
            vector = dest / 'svg' / f'{name}.svg'
            self.assertTrue(vector.is_file(), vector)
            svg = ET.parse(vector).getroot()
            self.assertEqual(svg.tag, '{http://www.w3.org/2000/svg}svg')
            self.assertIsNone(svg.find('.//{*}image'), '矢量文件内不应嵌入栅格图')
            self.assertIsNone(svg.find('.//{*}text'), '字符应转为路径，避免依赖本地字体')
            self.assertTrue(svg.findall('.//{*}path'))
            _, _, width, height = map(float, svg.attrib['viewBox'].split())
            path = dest / f'{name}.png'
            self.assertIn(path.relative_to(ROOT).as_posix(), readme)
            with Image.open(path) as img:
                self.assertEqual(img.format, 'PNG')
                self.assertEqual(img.info['Title'], svg.findtext('{*}title'))
                self.assertAlmostEqual(img.width / img.height, width / height, delta=.003)
                self.assertAlmostEqual(img.info['dpi'][0], 360, delta=.1)
                self.assertGreaterEqual(img.width, 2500)
                self.assertGreaterEqual(img.height, 1000)
                diff = ImageChops.difference(img.convert('RGB'), Image.new('RGB', img.size, 'white'))
                bounds = diff.getbbox()
                self.assertIsNotNone(bounds)
                left, top, right, bottom = bounds
                self.assertGreater(min(left, top, img.width-right, img.height-bottom), 5)


if __name__ == '__main__':
    unittest.main(verbosity=2)
