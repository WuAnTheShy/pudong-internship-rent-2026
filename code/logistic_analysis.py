"""Cluster-robust logit coefficients, odds ratios and standardized probability contrasts."""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.special import expit
from scipy.stats import chi2, t

from analysis_io import development, estimates, joint_test, write_table
from common import FULL
from train import TABLES, matrix, save_json


def margin(x: np.ndarray, beta: np.ndarray, j: int) -> tuple[str, float, np.ndarray]:
    """Average effect and gradient w.r.t. beta, holding empirical covariates fixed."""
    term = FULL[j]
    if term == '面积每10㎡':
        p = expit(x @ beta)
        w = p*(1-p)
        gradient = beta[j] * ((w*(1-2*p)) @ x) / len(x)
        gradient[j] += w.mean()
        return '面积局部斜率（每10㎡）', beta[j]*w.mean(), gradient

    # Reset *all* indicators in a category before switching between valid levels.
    ref = x.copy()
    label = '未标注 → 标注'
    for prefix, base in [('板块_', '金桥'), ('楼层_', '中层')]:
        if term.startswith(prefix):
            ref[:, [name.startswith(prefix) for name in FULL]] = 0
            label = base + ' → ' + term.removeprefix(prefix)
    if term == '两室':
        label = '一室 → 两室'
    ref[:, j] = 0
    alt = ref.copy()
    alt[:, j] = 1
    p0, p1 = expit(ref @ beta), expit(alt @ beta)
    gradient = ((p1*(1-p1)) @ alt - (p0*(1-p0)) @ ref) / len(x)
    return label, (p1-p0).mean(), gradient


def main() -> None:
    dev = development()
    x = matrix(dev, FULL)
    y = dev.high.to_numpy()
    fit = sm.GLM(y, x, family=sm.families.Binomial()).fit(
        cov_type='cluster', cov_kwds={'groups': dev.group.to_numpy()}, use_t=True,
    )
    if not fit.converged:
        raise ValueError('逻辑回归未收敛')
    summary = estimates(fit, 'logit')
    summary[['odds_ratio', 'or_low', 'or_high']] = np.exp(summary[['coef', 'ci_low', 'ci_high']])
    write_table('logistic_summary', summary)

    # Delta method for the sample-average effect. Report changes in percentage points.
    effects = []
    critical = t.ppf(.975, dev.group.nunique()-1)
    for j in range(1, len(FULL)):
        label, effect, gradient = margin(x, fit.params, j)
        se = np.sqrt(gradient @ fit.cov_params() @ gradient)
        effects.append(dict(term=FULL[j], contrast=label, ame_pp=100*effect, cluster_se_pp=100*se,
                            ci_low_pp=100*(effect-critical*se), ci_high_pp=100*(effect+critical*se)))
    write_table('logistic_margins', pd.DataFrame(effects))
    lr = 2*(fit.llf-fit.llnull)
    diagnostics = dict(
        n=len(dev), groups=dev.group.nunique(), high=int(y.sum()), log_likelihood=fit.llf,
        null_log_likelihood=fit.llnull, lr=lr, lr_df=int(fit.df_model), lr_p=chi2.sf(lr, fit.df_model),
        mcfadden_r2=1-fit.llf/fit.llnull, aic=fit.aic, bic=fit.bic_llf, **joint_test(fit),
        note='似然比检验使用常规独立观测参考分布。联合显著性以按小区或地址聚类的 Wald F 检验为主。优势比和平均边际效应描述条件关联。',
    )
    save_json(TABLES / 'logistic_diagnostics.json', diagnostics)
    print(summary[['term', 'odds_ratio', 'or_low', 'or_high', 'p']].round(4).to_string(index=False))


if __name__ == '__main__':
    main()
