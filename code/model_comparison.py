"""Paired outer-fold comparisons, with within-group-safe inner tuning for Ridge and Lasso."""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm
from sklearn.linear_model import Lasso, LinearRegression, Ridge
from sklearn.model_selection import GridSearchCV, GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from analysis_io import MODEL, development, write_table
from common import BASE, FULL, INTERACTION
from cross_validation import K, SEEDS, folds
from train import TABLES, matrix, reg_metrics, save_json

GRIDS = {
    'Ridge': [0.1, 1, 10, 30, 100, 300, 1000, 3000, 10000],
    'Lasso': [0.1, 0.3, 1, 3, 10, 20, 30, 60, 100, 200, 400],
}


def tune(name: str, x: np.ndarray, y: np.ndarray, groups: np.ndarray, seed: int):
    # Pass unscaled X. Pipeline refits the scaler separately in EVERY inner fold.
    estimator = Ridge() if name == 'Ridge' else Lasso(max_iter=20000, tol=1e-8)
    search = GridSearchCV(
        Pipeline([('scale', StandardScaler()), ('reg', estimator)]),
        {'reg__alpha': GRIDS[name]}, scoring='neg_root_mean_squared_error',
        cv=GroupKFold(K, shuffle=True, random_state=seed), error_score='raise',
    )
    search.fit(x, y, groups=groups)
    return search.best_estimator_


def main() -> None:
    dev = development()
    y, groups = dev.rent.to_numpy(), dev.group.to_numpy()
    x = matrix(dev, FULL)[:, 1:]  # sklearn fits its own unpenalized intercept
    area = x[:, FULL.index('面积每10㎡')-1]
    designs = {
        '基础线性回归': matrix(dev, BASE)[:, 1:],
        MODEL['ols']['name']: x,
        '户型面积交互': matrix(dev, FULL + [INTERACTION])[:, 1:],
        '面积二次项': np.column_stack((x, area**2)),
    }
    scores = []
    selected = {name: [] for name in GRIDS}
    for seed, fold, a, b in folds(dev):
        for name, design in designs.items():
            reg = LinearRegression().fit(design[a], y[a])
            scores.append(dict(seed=seed, fold=fold, model=name,
                               **reg_metrics(y[b], reg.predict(design[b]))))
        for name in GRIDS:
            fit = tune(name, x[a], y[a], groups[a], seed*10 + fold)
            selected[name].append(fit['reg'].coef_ != 0)
            scores.append(dict(seed=seed, fold=fold, model=name,
                               alpha=fit['reg'].alpha, **reg_metrics(y[b], fit.predict(x[b]))))

    results = pd.DataFrame(scores)
    ref = results[results.model == MODEL['ols']['name']][['seed', 'fold', 'rmse']]
    results = results.merge(ref.rename(columns={'rmse': 'ols_rmse'}), on=['seed', 'fold'], validate='m:1')
    results['delta_rmse'] = results.rmse - results.ols_rmse
    write_table('model_folds', results)
    summary = results.groupby('model', sort=False).agg(
        n=('fold', 'size'), mae_mean=('mae', 'mean'), mae_sd=('mae', 'std'),
        rmse_mean=('rmse', 'mean'), rmse_sd=('rmse', 'std'), r2_mean=('r2', 'mean'),
        r2_sd=('r2', 'std'), delta_rmse_mean=('delta_rmse', 'mean'),
        better_folds=('delta_rmse', lambda d: (d < 0).sum()),
    )
    write_table('model_comparison', summary.reset_index())

    # Separate descriptive refits on all development rows. Never scored on test.
    coefs = []
    for name in GRIDS:
        fit = tune(name, x, y, groups, SEEDS[0])
        reg, scale = fit['reg'], fit['scale']
        beta = reg.coef_ / scale.scale_
        coefs.append(pd.DataFrame(dict(
            model=name, alpha=reg.alpha, term=FULL,
            coef=np.r_[reg.intercept_ - scale.mean_ @ beta, beta],
            nonzero_outer_folds=np.r_[np.nan, np.sum(selected[name], axis=0)],
        )))
    write_table('regularized_coefficients', pd.concat(coefs, ignore_index=True))

    quad = sm.OLS(y, sm.add_constant(designs['面积二次项'])).fit(
        cov_type='cluster', cov_kwds={'groups': groups}, use_t=True,
    )
    save_json(TABLES / 'quadratic_test.json', dict(
        term='((面积-50)/10)²', n=len(dev), groups=dev.group.nunique(), coef=quad.params[-1],
        cluster_se=quad.bse[-1], t=quad.tvalues[-1], p=quad.pvalues[-1], ci=quad.conf_int()[-1].tolist(),
    ))
    print(summary.round(4).to_string())


if __name__ == '__main__':
    main()
