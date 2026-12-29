"""Repeated grouped CV of the two published specifications on development groups only."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

from analysis_io import exported_probabilities, MODEL, development, write_table
from train import class_metrics, fit_classifier, fit_ols, reg_metrics, score

SEEDS = range(2026, 2031)
K = 5
METRICS = ['mae', 'rmse', 'r2', 'auc', 'brier', 'precision', 'recall', 'f1']


def folds(dev: pd.DataFrame):
    """Reuse these outer splits for paired comparisons, including nested tuning."""
    if not dev.split.isin(['训练', '验证']).all():
        raise ValueError('分组验证只能使用开发集')
    for seed in SEEDS:
        cv = GroupKFold(K, shuffle=True, random_state=seed)
        for fold, (train, valid) in enumerate(cv.split(dev, groups=dev.group), 1):
            if set(dev.group.iloc[train]) & set(dev.group.iloc[valid]):
                raise ValueError('同组泄漏')
            yield seed, fold, train, valid


def metrics(rows: pd.DataFrame) -> dict:
    cls = class_metrics(rows.high, rows.prob, MODEL['cutoff'])
    (tn, fp), (fn, tp) = cls.pop('cm')
    return dict(n=len(rows), groups=rows.group.nunique(), high_rate=rows.high.mean(),
                **reg_metrics(rows.rent, rows.pred), **cls, tn=tn, fp=fp, fn=fn, tp=tp)


def main() -> None:
    dev = development()
    predictions, scores = [], []
    # Keep the published 4,000-yuan event and 35% operating point fixed.
    # This assesses the specifications conditional on these choices, not their selection.
    for seed, fold, train, valid in folds(dev):
        a, b = dev.iloc[train], dev.iloc[valid]
        ols = fit_ols(a, MODEL['ols']['name'])
        logit = fit_classifier(a, MODEL['logit']['name'])
        # Match the CSV precision before ranking probabilities, including ties.
        rows = b[['source_row', 'group', 'rent', 'high']].assign(
            seed=seed, fold=fold, pred=score(ols, b), prob=exported_probabilities(score(logit, b, True)),
        )
        predictions.append(rows)
        scores.append(dict(seed=seed, fold=fold, **metrics(rows)))

    oof = pd.concat(predictions, ignore_index=True)
    by_fold = pd.DataFrame(scores)
    by_repeat = pd.DataFrame([dict(seed=seed, **metrics(frame)) for seed, frame in oof.groupby('seed')])
    summary = []
    for level, frame in [('单折', by_fold), ('每轮合并折外预测', by_repeat)]:
        summary.extend(dict(level=level, metric=metric, n=len(frame), mean=frame[metric].mean(),
                            sd=frame[metric].std(), minimum=frame[metric].min(), maximum=frame[metric].max())
                       for metric in METRICS)
    if oof.duplicated(['seed', 'source_row']).any() or len(oof) != len(SEEDS)*len(dev):
        raise ValueError('每轮必须对每条开发集挂牌恰好预测一次')
    if not np.isfinite(by_fold[METRICS].to_numpy()).all():
        raise ValueError('分组验证出现无效指标')
    write_table('cv_predictions', oof)
    write_table('cross_validation', by_fold)
    write_table('cv_repeats', by_repeat)
    write_table('cv_summary', pd.DataFrame(summary))
    print(by_repeat.round(4).to_string(index=False))


if __name__ == '__main__':
    main()
