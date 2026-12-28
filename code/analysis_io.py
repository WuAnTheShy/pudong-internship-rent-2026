"""Shared inputs for secondary analyses. Never change the published split or model."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from common import FULL, QUADRATIC
from train import MODELS, PROCESSED, TABLES

MODEL = json.loads((MODELS / 'model.json').read_text(encoding='utf-8'))


def development() -> pd.DataFrame:
    rows = pd.read_csv(PROCESSED)
    core = rows.loc[rows.core == 1]
    if (core.group.isna().any() or set(core.split) != {'训练', '验证', '测试'}
            or core.groupby('group').split.nunique().max() != 1):
        raise ValueError('分组缺失或同一组跨越了不同数据集')
    dev = core.loc[core.split.isin(['训练', '验证'])].reset_index(drop=True)
    if len(dev) != MODEL['fit_rows'] or not dev.source_row.is_unique:
        raise ValueError('开发集与已发布模型不匹配')
    dev['high'] = (dev.rent >= MODEL['threshold']).astype(int)
    return dev


def exported_probabilities(values: np.ndarray) -> np.ndarray:
    """Apply the same tie handling for AUC before and after CSV export."""
    return np.array([float(format(p, '.10g')) for p in values])


def write_table(name: str, table: pd.DataFrame) -> None:
    if table.empty or np.isinf(table.select_dtypes('number').to_numpy()).any():
        raise ValueError(f'无效结果表 {name}')
    TABLES.mkdir(parents=True, exist_ok=True)
    table.to_csv(TABLES / f'{name}.csv', index=False, encoding='utf-8-sig', float_format='%.10g')


def estimates(fit, model_key: str) -> pd.DataFrame:
    """Check the published parameterization before reporting clustered inference."""
    published = MODEL[model_key]
    fields = FULL if model_key == "logit" else QUADRATIC
    if published['fields'] != fields or not np.allclose(fit.params, published['coef'], atol=1e-7, rtol=0):
        raise ValueError(f'{model_key} 系数与发布版本不一致')
    lower, upper = fit.conf_int().T
    return pd.DataFrame(dict(term=fields, coef=fit.params, cluster_se=fit.bse, t=fit.tvalues,
                             p=fit.pvalues, ci_low=lower, ci_high=upper))


def joint_test(fit) -> dict:
    """Cluster-robust F test of all non-intercept coefficients together."""
    test = fit.f_test(np.eye(len(fit.params))[1:])
    return dict(wald_f=float(test.fvalue), df_num=int(test.df_num),
                df_denom=int(test.df_denom), wald_p=float(test.pvalue))
