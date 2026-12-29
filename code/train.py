"""Fit the specified quadratic rent model and ordinary logit, then score unseen groups."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
import inspect
import json
import os
from pathlib import Path
import tempfile
from typing import Any

import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    brier_score_loss,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    root_mean_squared_error,
)
from sklearn.model_selection import GroupShuffleSplit
from sklearn.preprocessing import StandardScaler
import statsmodels.api as sm

from common import BASE, FULL, QUADRATIC, INTERACTION, ROOT, vector
from prepare import prepare
from settings import TEST_SPLIT_SEED, VAL_SPLIT_SEED

RENT_MODEL = '面积二次项'
REG = {RENT_MODEL: QUADRATIC, '基础线性回归': BASE, '扩展线性回归': FULL, '含户型面积交互回归': FULL + [INTERACTION]}
MAIN = '普通逻辑回归（完整变量）'
QUAD_LOGIT = '含面积二次项的普通逻辑回归'
CLS = {
    QUAD_LOGIT: (QUADRATIC, 0),
    '基础普通逻辑回归': (BASE, 0),
    MAIN: (FULL, 0),
    **{f'扩展L2（强度{a:g}）': (FULL, a) for a in (0.1, 1.0, 10.0)},
}

TABLES = ROOT / 'report/tables'
MODELS = ROOT / 'models'
PROCESSED = ROOT / 'data/processed/listings.csv'

TEST_FRACTION = 0.2
VAL_FRACTION = 0.25
RESAMPLE_SEED = 2026
PAIRED_DRAWS = 10000
BOOTSTRAP_DRAWS = 500
HIGH_RENT_QUANTILE = 0.75


def save_json(path: Path, obj: Any) -> None:
    """Atomically write UTF-8 JSON without NaN/Infinity values."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f'.{path.name}.', suffix='.tmp')
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            handle.write(payload)
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def matrix(d: pd.DataFrame, fields: Sequence[str]) -> np.ndarray:
    """Build the 2D numeric design matrix for ``fields``."""
    if d.empty:
        raise ValueError('无法为空数据框构建特征矩阵')
    x = np.asarray([vector(row, fields) for row in d.to_dict('records')], dtype=float)
    if not np.all(np.isfinite(x)):
        raise ValueError('设计矩阵包含非有限值')
    return x


def fit_ols(d: pd.DataFrame, name: str) -> dict[str, Any]:
    """Fit OLS with cluster-robust standard errors grouped by community/address."""
    fields = REG[name]
    x = matrix(d, fields)
    if np.linalg.matrix_rank(x) != len(fields):
        raise ValueError('设计矩阵秩不足')
    fit = sm.OLS(d.rent.to_numpy(), x).fit(
        cov_type='cluster',
        cov_kwds={'groups': d.group},
        use_t=True,
    )
    return {'name': name, 'fields': fields, 'coef': fit.params.tolist(), 'ci': fit.conf_int().tolist()}


def fit_classifier(d: pd.DataFrame, name: str) -> dict[str, Any]:
    """Fit unpenalized GLM Binomial or standardized L2 logistic regression."""
    fields, alpha = CLS[name]
    x = matrix(d, fields)
    if not alpha:
        res = sm.GLM(d.high.to_numpy(), x, family=sm.families.Binomial()).fit()
        if not res.converged:
            raise ValueError('普通逻辑回归未收敛')
        beta = res.params
    else:
        sc = StandardScaler().fit(x[:, 1:])
        param = (
            {'alpha': alpha}
            if 'alpha' in inspect.signature(LogisticRegression).parameters
            else {'C': 1 / alpha}
        )
        m = LogisticRegression(max_iter=3000, tol=1e-8, **param).fit(sc.transform(x[:, 1:]), d.high)
        slopes = m.coef_[0] / sc.scale_
        beta = np.r_[m.intercept_[0] - sc.mean_ @ slopes, slopes]
    return {
        'name': name,
        'fields': fields,
        'coef': beta.tolist(),
        'penalty': 'l2' if alpha else 'none',
        'strength': alpha,
    }


def paired_brier(val: pd.DataFrame, p_main: np.ndarray, p_other: np.ndarray) -> dict[str, Any]:
    """Resample the same validation groups for both fixed predictions."""
    if val.empty:
        raise ValueError('验证集为空，无法进行配对重抽样')
    y = val.high.to_numpy()
    delta = (y - p_main) ** 2 - (y - p_other) ** 2
    groups = pd.DataFrame({'group': val.group.to_numpy(), 'diff': delta}).groupby('group')['diff']
    totals, counts = groups.sum().to_numpy(), groups.size().to_numpy()
    idx = np.random.default_rng(RESAMPLE_SEED).integers(len(counts), size=(PAIRED_DRAWS, len(counts)))
    means = totals[idx].sum(axis=1) / counts[idx].sum(axis=1)
    return dict(
        main_minus_l2=float(delta.mean()),
        groups=len(counts),
        draws=len(means),
        conditional_interval=np.quantile(means, [0.025, 0.975]).tolist(),
    )


def score(model: Mapping[str, Any], d: pd.DataFrame, logistic: bool = False) -> np.ndarray:
    """Compute linear predictions or logistic probabilities for ``d``."""
    val = matrix(d, model['fields']) @ model['coef']
    return expit(val) if logistic else val


def reg_metrics(y: Any, pred: Any) -> dict[str, float]:
    """Compute MAE, RMSE, and R² for rent predictions."""
    return {
        'mae': float(mean_absolute_error(y, pred)),
        'rmse': float(root_mean_squared_error(y, pred)),
        'r2': float(r2_score(y, pred)),
    }


def class_metrics(y: Any, p: np.ndarray, cut: float) -> dict[str, Any]:
    """Compute probability calibration, discrimination, and thresholded metrics."""
    label = p >= cut
    return {
        'brier': float(brier_score_loss(y, p)),
        'auc': float(roc_auc_score(y, p)),
        'precision': float(precision_score(y, label, zero_division=0)),
        'recall': float(recall_score(y, label, zero_division=0)),
        'f1': float(f1_score(y, label, zero_division=0)),
        'cm': confusion_matrix(y, label, labels=[0, 1]).tolist(),
    }


def holdout(df: pd.DataFrame, fraction: float, seed: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split ``df`` into two disjoint group subsets using GroupShuffleSplit."""
    splitter = GroupShuffleSplit(n_splits=1, test_size=fraction, random_state=seed)
    a, b = next(splitter.split(df, groups=df.group))
    return df.iloc[a].copy(), df.iloc[b].copy()


def train() -> dict[str, Any]:
    """Run the full training, validation, test evaluation, and artifact export pipeline."""
    TABLES.mkdir(parents=True, exist_ok=True)
    MODELS.mkdir(parents=True, exist_ok=True)
    PROCESSED.parent.mkdir(parents=True, exist_ok=True)

    all_rows = prepare()
    core = all_rows.loc[all_rows.core == 1].copy()
    dev, test = holdout(core, TEST_FRACTION, TEST_SPLIT_SEED)
    train_df, val = holdout(dev, VAL_FRACTION, VAL_SPLIT_SEED)
    threshold = float(train_df.rent.quantile(HIGH_RENT_QUANTILE))
    for d in (dev, test, train_df, val):
        d['high'] = (d.rent >= threshold).astype(int)

    all_rows['split'] = '仅描述'
    for d, k in [(train_df, '训练'), (val, '验证'), (test, '测试')]:
        all_rows.loc[d.index, 'split'] = k
    all_rows.to_csv(PROCESSED, index=False, encoding='utf-8-sig')

    reg_val = {k: reg_metrics(val.rent, score(fit_ols(train_df, k), val)) for k in REG}
    cls_val: dict[str, dict[str, float]] = {}
    probabilities: dict[str, np.ndarray] = {}
    for k in CLS:
        probabilities[k] = score(fit_classifier(train_df, k), val, True)
        cls_val[k] = {
            'brier': float(brier_score_loss(val.high, probabilities[k])),
            'auc': float(roc_auc_score(val.high, probabilities[k])),
        }

    # Specification chosen from paired, grouped CV on development rows.
    reg_name = RENT_MODEL
    # The ordinary full model is the specified primary analysis. Rank L2 variants
    # only within the comparison experiment, never for deployment.
    cls_name = MAIN
    l2_name = min((k for k in CLS if CLS[k][1]), key=lambda k: cls_val[k]['brier'])
    paired = paired_brier(val, probabilities[MAIN], probabilities[l2_name])

    # Select both operating points before refitting on the development groups.
    candidates: list[dict[str, float]] = []
    for percent in range(10, 91, 5):
        cut = percent / 100
        label = probabilities[cls_name] >= cut
        candidates.append(dict(
            cutoff=cut,
            precision=float(precision_score(val.high, label, zero_division=0)),
            recall=float(recall_score(val.high, label, zero_division=0)),
            f1=float(f1_score(val.high, label, zero_division=0)),
        ))
    balanced = max(
        candidates,
        key=lambda x: (min(x['precision'], x['recall']), x['f1'], -abs(x['cutoff'] - 0.5)),
    )
    original = max(candidates, key=lambda x: (x['f1'], -abs(x['cutoff'] - 0.5)))
    cutoff = balanced['cutoff']

    selection = dict(
        regression=reg_name,
        regression_policy='按开发集五轮五折分组比较采用面积二次项，以扩展线性回归为基准；单次留出仅作复核',
        classification=cls_name,
        cutoff=float(cutoff),
        threshold=threshold,
        classification_policy='完整变量普通逻辑回归用于提醒，L2 仅作对照，按验证集 Brier 选对照强度',
        l2_comparator=l2_name,
        paired_validation_brier=paired,
        original_f1_cutoff=original['cutoff'],
        cutoff_validation=candidates,
        regression_validation=reg_val,
        classification_validation=cls_val,
    )
    save_json(MODELS / 'selection.json', selection)

    ols = fit_ols(dev, reg_name)
    reference = fit_ols(dev, '扩展线性回归')
    save_json(MODELS / 'linear_baseline.json', reference)
    slope, curve = ols['coef'][1], ols['coef'][-1]
    fitted = {k: fit_classifier(dev, k) for k in CLS}
    logit = fitted[MAIN]
    save_json(MODELS / 'comparisons.json', {k: v for k, v in fitted.items() if k != MAIN})

    coverage = {
        f'{place}|{int(rooms)}': dict(n=len(s), min=float(s.area_m2.min()), max=float(s.area_m2.max()))
        for (place, rooms), s in dev.groupby(['market', 'rooms'])
    }
    bundle = dict(
        ols=ols,
        logit=logit,
        coverage=coverage,
        threshold=threshold,
        cutoff=float(cutoff),
        area_range=[float(dev.area_m2.min()), float(dev.area_m2.max())],
        fit_rows=len(dev),
        turning_area_m2=50 - 5 * slope / curve if curve else None,
        area_center_m2=50,
        area_unit_m2=10,
        market_reference='金桥',
        floor_reference='中层',
    )
    save_json(MODELS / 'model.json', bundle)

    pred = score(ols, test)
    test_probs = {k: score(model, test, True) for k, model in fitted.items()}
    prob = test_probs[MAIN]
    test = test.assign(
        pred=pred,
        pred_linear=score(reference, test),
        prob=prob,
        prob_l2=test_probs[l2_name],
        pred_high_l2=(test_probs[l2_name] >= cutoff).astype(int),
        pred_high=(prob >= cutoff).astype(int),
        pred_high_original=(prob >= original['cutoff']).astype(int),
        error=pred - test.rent,
    )
    test.to_csv(TABLES / 'test_predictions.csv', index=False, encoding='utf-8-sig')

    layout_base = test.rooms.map(dev.groupby('rooms').rent.median())
    regression = {
        '开发集总体中位数': reg_metrics(test.rent, np.full(len(test), dev.rent.median())),
        '开发集分户型中位数': reg_metrics(test.rent, layout_base),
        **{k: reg_metrics(test.rent, score(fit_ols(dev, k), test)) for k in REG},
    }
    classification = {
        '开发集正例率': class_metrics(test.high, np.full(len(test), dev.high.mean()), cutoff),
        **{k: class_metrics(test.high, p, cutoff) for k, p in test_probs.items()},
    }

    grouped_indices = list(test.groupby('group').indices.values())
    rng = np.random.default_rng(RESAMPLE_SEED)
    errors: list[float] = []
    aucs: list[float] = []
    for _ in range(BOOTSTRAP_DRAWS):
        idx = np.concatenate(
            [grouped_indices[i] for i in rng.integers(len(grouped_indices), size=len(grouped_indices))]
        )
        s = test.iloc[idx]
        errors.append(float(s.error.abs().mean()))
        if s.high.nunique() == 2:
            aucs.append(float(roc_auc_score(s.high, s.prob)))

    sample = {
        'n': len(all_rows),
        'core': len(core),
        'unique_communities': int(core.community.nunique()),
        'groups': int(core.group.nunique()),
        'floor_unknown': int((all_rows.floor_band == '未标').sum()),
        'floor_total_missing': int(all_rows.floors_total.isna().sum()),
        'name_fixed': int(all_rows.corrected_name.sum()),
        'market_mismatch': int((all_rows.market != all_rows.search_area).sum()),
        'similar': int(all_rows.same_attributes.sum()),
    }
    splits = {
        k: dict(n=len(d), groups=int(d.group.nunique()), high=float(d.high.mean()))
        for k, d in [('训练', train_df), ('验证', val), ('测试', test)]
    }
    by_rooms = {
        str(k): dict(n=len(s), mae=float(s.error.abs().mean()), bias=float(s.error.mean()))
        for k, s in test.groupby('rooms')
    }
    worst = test.loc[
        test.error.abs().idxmax(),
        ['source_row', 'community', 'market', 'rooms', 'area_m2', 'rent', 'pred'],
    ].to_dict()
    for k in ('source_row', 'rooms', 'rent'):
        worst[k] = int(worst[k])

    cutoff_comparison = {
        '原方案': dict(cutoff=original['cutoff'], **class_metrics(test.high, prob, original['cutoff'])),
        '均衡方案': dict(cutoff=cutoff, **classification[cls_name]),
    }
    summary = dict(
        sample=sample,
        splits=splits,
        selection=selection,
        regression=regression,
        classification=classification,
        cutoff_comparison=cutoff_comparison,
        bootstrap={
            'mae': np.quantile(errors, [0.025, 0.975]).tolist(),
            'auc': np.quantile(aucs, [0.025, 0.975]).tolist(),
        },
        by_rooms=by_rooms,
        worst=worst,
    )
    save_json(TABLES / 'evaluation.json', summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


if __name__ == '__main__':
    train()

