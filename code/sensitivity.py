"""Fixed-test error slices and development-only perturbations of the training sample."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.metrics import precision_recall_fscore_support, roc_auc_score

from analysis_io import exported_probabilities, MODEL, development, write_table
from common import FULL
from cross_validation import folds
from train import MODELS, PROCESSED, TABLES, fit_classifier, matrix, reg_metrics

KEY = ['group', 'rooms', 'area_m2', 'rent', 'floor_band', 'floors_total']
BASELINE = '全部保留'


def error_slices() -> pd.DataFrame:
    """Describe only the already saved predictions. Bias is estimate minus listing."""
    test = pd.read_csv(TABLES / 'test_predictions.csv')
    dimensions = {
        '板块': test.market, '户型': test.rooms.map({1: '一居', 2: '两居'}),
        '面积㎡': pd.cut(test.area_m2, [-np.inf, 40, 50, 60, 70, np.inf], right=False,
                       labels=['<40', '40–<50', '50–<60', '60–<70', '≥70']),
        '整套月租元': pd.cut(test.rent, [-np.inf, 3000, 3500, 4000, 4500, np.inf], right=False,
                           labels=['<3000', '3000–<3500', '3500–<4000', '4000–<4500', '≥4500']),
        '高报价': test.high.map({0: '普通', 1: '高报价'}),
    }
    rows = []
    for dimension, labels in dimensions.items():
        for level, d in test.groupby(labels, observed=True):
            err = d.pred - d.rent
            actual, alert = d.high.eq(1), d.pred_high.eq(1)
            rows.append(dict(dimension=dimension, level=level, n=len(d), groups=d.group.nunique(),
                             mae=err.abs().mean(), rmse=np.sqrt((err**2).mean()), bias=err.mean(),
                             under_rate=(err < 0).mean(), high=actual.sum(), alerts=alert.sum(),
                             tp=(actual & alert).sum(), fp=(~actual & alert).sum(), fn=(actual & ~alert).sum()))
    return pd.DataFrame(rows)


def exclusions(d: pd.DataFrame) -> dict[str, pd.Series]:
    """Use the archive's published flags only for stress tests, never as predictors."""
    similar = d.duplicated(KEY, keep='first')
    ceiling = d.rent.eq(4500)
    return {
        BASELINE: pd.Series(False, index=d.index),
        '去除面积标记': d.area_flag,
        '相似挂牌每组同属性留一条': similar,
        '去除全部相似标记': d.same_attributes,
        '去除4500元挂牌': ceiling,
        '去除面积标记和上限且相似留一': d.area_flag | ceiling | similar,
    }


def perturbations(dev: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    full = pd.read_csv(PROCESSED)
    if not full.same_attributes.equals(full.duplicated(KEY, keep=False)):
        raise ValueError('相似挂牌标记与分组口径不符')
    # Duplicates are nested within groups. First = smallest original source row.
    masks, all_masks = exclusions(dev), exclusions(full)
    x = matrix(dev, FULL)
    quad = np.column_stack((x, x[:, FULL.index('面积每10㎡')]**2))
    y = dev.rent.to_numpy()
    scores = []
    for seed, fold, a, b in folds(dev):
        for name, mask in masks.items():
            train = a[~mask.to_numpy()[a]]
            # Perturb the fit rows only. Every scenario predicts the exact same validation rows.
            pred = x[b] @ np.linalg.lstsq(x[train], y[train], rcond=None)[0]
            pred2 = quad[b] @ np.linalg.lstsq(quad[train], y[train], rcond=None)[0]
            logit = fit_classifier(dev.iloc[train], MODEL['logit']['name'])
            p = exported_probabilities(expit(x[b] @ logit['coef']))
            high = dev.high.to_numpy()[b]
            scores.append(dict(seed=seed, fold=fold, scenario=name, removed=len(a)-len(train), n_valid=len(b),
                               **reg_metrics(y[b], pred2), linear_rmse=np.sqrt(np.mean((pred-y[b])**2)),
                               auc=roc_auc_score(high, p), brier=np.mean((p-high)**2)))
    detail = pd.DataFrame(scores)
    detail['quadratic_gain'] = detail.linear_rmse - detail.rmse
    summary = detail.groupby('scenario', sort=False).agg(
        mae=('mae', 'mean'), rmse=('rmse', 'mean'), r2=('r2', 'mean'),
        linear_rmse=('linear_rmse', 'mean'), quadratic_gain=('quadratic_gain', 'mean'),
        quadratic_wins=('quadratic_gain', lambda d: (d > 0).sum()),
        auc=('auc', 'mean'), brier=('brier', 'mean'),
    )
    summary.insert(0, 'affected_full', [all_masks[k].sum() for k in summary.index])
    summary.insert(1, 'affected_dev', [masks[k].sum() for k in summary.index])
    for metric in ['mae', 'rmse', 'auc', 'brier']:
        summary['delta_' + metric] = summary[metric] - summary.loc[BASELINE, metric]
    return detail, summary.reset_index()


def threshold_sensitivity() -> pd.DataFrame:
    original = json.loads((MODELS / 'selection.json').read_text(encoding='utf-8'))
    oof = pd.read_csv(TABLES / 'cv_predictions.csv')
    rows = []
    for candidate in original['cutoff_validation']:
        cut = candidate['cutoff']
        scores = []
        for _, d in oof.groupby('seed'):
            alert = d.prob >= cut
            p, r, f, _ = precision_recall_fscore_support(d.high, alert, average='binary', zero_division=0)
            scores.append(dict(precision=p, recall=r, f1=f, fp=(alert & (d.high == 0)).sum(),
                               fn=(~alert & (d.high == 1)).sum()))
        frame = pd.DataFrame(scores)
        rows.append(dict(cutoff=cut, current=cut == MODEL['cutoff'],
                         **{'validation_'+k: candidate[k] for k in ['precision', 'recall', 'f1']},
                         **{'cv_'+k+'_mean': v for k, v in frame.mean().items()},
                         **{'cv_'+k+'_sd': v for k, v in frame.std().items()}))
    return pd.DataFrame(rows)


def main() -> None:
    detail, summary = perturbations(development())
    write_table('sensitivity_folds', detail)
    write_table('sensitivity', summary)
    write_table('threshold_sensitivity', threshold_sensitivity())
    write_table('group_errors', error_slices())
    print(summary.round(4).to_string(index=False))


if __name__ == '__main__':
    main()
