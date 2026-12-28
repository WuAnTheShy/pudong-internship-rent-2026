"""OLS diagnostics for the final development fit. All flagged rows stay in the model."""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.stats.diagnostic import het_breuschpagan
from statsmodels.stats.outliers_influence import variance_inflation_factor
from statsmodels.stats.stattools import jarque_bera

from analysis_io import development, estimates, joint_test, write_table
from common import QUADRATIC
from train import TABLES, matrix, save_json


def main() -> None:
    dev = development()
    x = matrix(dev, QUADRATIC)
    n, k = x.shape
    if np.linalg.matrix_rank(x) < k:
        raise ValueError('回归设计矩阵秩不足')
    ols = sm.OLS(dev.rent.to_numpy(), x).fit()
    fit = ols.get_robustcov_results(cov_type='cluster', groups=dev.group.to_numpy(), use_t=True)
    write_table('regression_summary', estimates(fit, 'ols'))
    vif = [variance_inflation_factor(x, j) for j in range(1, k)]
    write_table('vif', pd.DataFrame(dict(term=QUADRATIC[1:], vif=vif, tolerance=1 / np.array(vif))))

    # Classical case deletion diagnostics use the OLS residual scale, not robust SEs.
    influence = ols.get_influence()
    cooks = influence.cooks_distance[0]
    leverage = influence.hat_matrix_diag
    cases = dev[['source_row', 'group']].assign(
        fitted=ols.fittedvalues, residual=ols.resid,
        studentized=influence.resid_studentized_internal,
        leverage=leverage, cooks_d=cooks, high_cook=cooks > 4/n, high_leverage=leverage > 2*k/n,
    )
    write_table('ols_influence', cases)
    bp, bp_p, _, _ = het_breuschpagan(ols.resid, x, robust=True)
    jb, jb_p, skew, kurt = jarque_bera(ols.resid)
    summary = dict(
        n=n, groups=dev.group.nunique(), parameters=k, r2=ols.rsquared,
        adjusted_r2=ols.rsquared_adj, aic=ols.aic, bic=ols.bic, **joint_test(fit),
        koenker_breusch_pagan=dict(lm=bp, df=k-1, p=bp_p),
        jarque_bera=dict(statistic=jb, p=jb_p, skew=skew, kurtosis=kurt),
        cook_cutoff=4/n, cook_count=int(cases.high_cook.sum()),
        leverage_cutoff=2*k/n, leverage_count=int(cases.high_leverage.sum()),
        note='系数和联合检验按小区或地址组聚类。BP、JB 的常规 p 值未校正组内相关，仅供诊断。影响点只标记，未删除。',
    )
    save_json(TABLES / 'ols_diagnostics.json', summary)
    print(f"OLS  n={n}  adjusted R²={ols.rsquared_adj:.4f}  max VIF={max(vif):.2f}")


if __name__ == '__main__':
    main()
