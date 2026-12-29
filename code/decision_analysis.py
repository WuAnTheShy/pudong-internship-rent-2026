"""从整套报价推到个人预算，按原有分组复核候选模型、区间与同期平台差异。"""
import json
import math

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression, QuantileRegressor

from analysis_io import MODEL, development, write_table, exported_probabilities
from common import QUADRATIC, budget
from cross_validation import folds, metrics
from enhancement import enrich_groups, live_estimator, paired_evaluation, platform_predictions
from settings import BUDGETS, FEES, MONTH, TARGET_COVERAGE
from sources import COMBINED, DISTRICT, OUTPUT
from train import (QUAD_LOGIT, RENT_MODEL, TABLES, fit_classifier,
                   fit_ols, matrix, reg_metrics, save_json, score)


def candidates(dev, original):
    """候选与原模型严格配对。每个估计器只接触本折训练组，超参数事先固定。"""
    y = dev.rent.to_numpy()
    z = matrix(dev, QUADRATIC)[:, 1:]
    x = z[:, :-1]
    a, two = x[:, 0], x[:, 1]
    designs = {
        '面积二次项': z,
        '分户型二次曲线': np.column_stack((z, a * two, a ** 2 * two)),
        '分段线性回归': np.column_stack((x, np.maximum(a, 0), np.maximum(a - 2, 0))),
    }
    trials, outputs = [], []
    for seed, fold, train, valid in folds(dev):
        ref = original.loc[(original.seed == seed) & (original.fold == fold)].set_index('source_row')
        frame = dev.iloc[valid][['source_row', 'group', 'rent', 'high']].copy()
        ref = ref.loc[frame.source_row]
        if not np.array_equal(ref.group, frame.group) or not np.array_equal(ref.rent, frame.rent):
            raise ValueError('候选模型与原模型分组不一致')
        model = fit_classifier(dev.iloc[train], QUAD_LOGIT)
        frame['seed'], frame['fold'] = seed, fold
        frame['prob'] = exported_probabilities(score(model, dev.iloc[valid], True))
        frame['pred'] = ref.pred.to_numpy()
        outputs.append(frame)
        estimators = {name: (features, LinearRegression()) for name, features in designs.items()}
        estimators.update({
            '随机森林': (x, RandomForestRegressor(n_estimators=80, min_samples_leaf=6, random_state=seed)),
            '梯度提升': (x, GradientBoostingRegressor(n_estimators=80, max_depth=2, random_state=seed)),
            '中位数回归': (z, QuantileRegressor(quantile=.5, alpha=0, solver='highs')),
        })
        for name, (features, estimator) in estimators.items():
            pred = estimator.fit(features[train], y[train]).predict(features[valid])
            if name == '面积二次项':
                np.testing.assert_allclose(pred, ref.pred, atol=1e-5)
            trials.append(dict(seed=seed, fold=fold, model=name, **reg_metrics(y[valid], pred)))
    results = pd.DataFrame(trials)
    write_table('candidate_regression', results)
    summary = results.groupby('model', sort=False)[['mae','rmse','r2']].mean().reset_index()
    write_table('candidate_regression_summary', summary)
    return pd.concat(outputs, ignore_index=True), summary.to_dict('records')


def compare_classifiers(original, other, dev):
    keys = ['seed','fold','source_row']
    pair = original.merge(other[keys + ['prob']].rename(columns={'prob':'candidate'}), on=keys, validate='1:1')
    if len(pair) != len(original):
        raise ValueError('候选预测不完整')
    write_table('candidate_predictions', pair)
    repeats, scores, curves, slices = [], [], [], []
    for name, data in [('现用分类',original), ('面积二次项',other)]:
        for seed, r in data.groupby('seed'):
            repeats.append(dict(model=name, seed=seed, **metrics(r)))
            for fold, sub in r.groupby('fold'):
                scores.append(dict(model=name, seed=seed, fold=fold, **metrics(sub)))
            temp = r.merge(dev[['source_row','rooms','market','area_m2']], on='source_row', validate='1:1')
            temp['size'] = np.where(temp.area_m2>MODEL['turning_area_m2'], '超过拐点', '拐点及以下')
            for dim in ('rooms','market','size'):
                for level, sub in temp.groupby(dim):
                    flag = sub.prob >= MODEL['cutoff']
                    slices.append(dict(seed=seed, model=name, dimension=dim, level=level, n=len(sub),
                                       rate=sub.high.mean(), predicted=sub.prob.mean(),
                                       brier=((sub.high-sub.prob)**2).mean(),
                                       fp=(flag & sub.high.eq(0)).sum(), fn=(~flag & sub.high.eq(1)).sum()))
        bins = np.minimum(9, np.floor(data.prob * 10).astype(int))
        for index, r in data.groupby(bins):
            curves.append(dict(model=name, bin=int(index), n=len(r), predicted=r.prob.mean(), observed=r.high.mean()))
    write_table('candidate_slices', pd.DataFrame(slices))
    write_table('calibration', pd.DataFrame(curves))
    fold_df = pd.DataFrame(scores)
    write_table('candidate_folds', fold_df)
    by_repeat = pd.DataFrame(repeats)
    write_table('candidate_repeats', by_repeat)
    left, right = (v.set_index(['seed','fold']) for _,v in fold_df.groupby('model', sort=False))
    summary = by_repeat.groupby('model',sort=False)[['auc','brier','precision','recall','fp','fn']].mean()
    return dict(comparison=summary.reset_index().to_dict('records'), calibration=curves,
                wins_auc=int((right.auc>left.auc).sum()), wins_brier=int((right.brier<left.brier).sum()),
                folds=len(left))


def decisions(data, dev, test):
    """等于限额可负担。高报价的 >= 与超预算的 > 必须分别判断。"""
    rows = []
    for seed, sub in [*data.groupby('seed'), ('留出', test)]:
        frame = sub if seed=='留出' else sub.merge(dev[['source_row','rooms']], on='source_row', validate='1:1')
        for rooms, part in frame.groupby('rooms'):
            predicted = np.array([budget(p, 1/rooms)['monthly_cost'] for p in part.pred])
            actual = part.rent.to_numpy()/rooms
            for b in BUDGETS:
                for f in FEES:
                    ok, suggest = actual+f <= b, predicted+f <= b
                    over = actual[suggest & ~ok]+f-b
                    rows.append(dict(seed=seed, rooms=int(rooms), budget=b, fee=f, n=len(part),
                                     affordable=int(ok.sum()), suggested=int(suggest.sum()), over=len(over),
                                     missed=int((ok & ~suggest).sum()), mean_over=over.mean() if len(over) else None))
    df = pd.DataFrame(rows)
    write_table('budget_errors', df)
    keys = ['rooms','budget','fee']
    dev_rows = df[df.seed!='留出'].groupby(keys)[['over','missed','mean_over']].agg(['mean','min','max'])
    dev_rows.columns = ['_'.join(col) for col in dev_rows.columns]
    write_table('budget_errors_summary', dev_rows.reset_index())
    return [r for r in rows if r['seed']=='留出']


def interval(dev, test):
    """固定模型另用训练组拟合，按验证组的最大绝对误差校准，测试组只复核。"""
    train, val = dev[dev.split=='训练'], dev[dev.split=='验证']
    if set(train.group)&set(val.group) or set(dev.group)&set(test.group):
        raise ValueError('校准与评估组存在交集')
    ols = fit_ols(train, RENT_MODEL)
    residual = (val.rent - score(ols, val)).abs().groupby(val.group).max().sort_values()
    order = math.ceil((len(residual)+1)*TARGET_COVERAGE)
    if order>len(residual):
        raise ValueError('校准组不足')
    radius = float(residual.iloc[order-1])
    center = score(ols, test)
    inside = (test.rent-center).abs()<=radius
    save = test[['source_row','group','rent']].assign(center=center, lower=center-radius, upper=center+radius, inside=inside)
    write_table('prediction_intervals', save)
    return dict(ols={k:ols[k] for k in ('fields','coef')}, target=TARGET_COVERAGE, radius=radius,
                fit=len(train), calibration_groups=len(residual), test_groups=test.group.nunique(),
                observed=float(inside.groupby(test.group).all().mean()), row_coverage=float(inside.mean()))


def by_platform(dev, test):
    """所有新增记录参与分平台复核，原分折和论文留出组另行锁定。"""
    data = enrich_groups(pd.read_csv(COMBINED, keep_default_na=False))
    if set(data.month) != {MONTH} or set(data.district) != {DISTRICT}:
        raise ValueError('分组回归仅接收本月浦东样本')
    live = live_estimator(data, dev, test)
    paired = paired_evaluation(data)
    output = platform_predictions(data)
    results = []
    for (platform, price_type), d in data.groupby(['platform','price_type'], sort=False):
        out = output.loc[d.index]
        common = d.rooms.isin([1,2]) & d.halls.eq(1) & d.rent.between(1750,4500)
        for scope, sub in [('全量',out), ('一厅同价档',out[common])]:
            if len(sub) >= 2:
                results.append(dict(platform=platform, price_type=price_type, scope=scope,
                                    n=len(sub), groups=sub.group.nunique(),
                                    baseline_mae=float((sub.rent-sub.baseline).abs().mean()),
                                    linear_mae=float((sub.rent-sub.linear_control).abs().mean()),
                                    nonpositive=int((sub.linear_control<=0).sum()),
                                    ridge_r2=reg_metrics(sub.rent,sub.ridge)['r2'],
                                    **reg_metrics(sub.rent, sub.pred)))
    write_table('platform_predictions', output)
    write_table('platform_regression', pd.DataFrame(results))
    summary = []
    for label, part in [('全部挂牌',data), ('有整租标记',data[data.rental_type=='整租'])]:
        for rooms, group in part.groupby('rooms'):
            for b in BUDGETS:
                for f in FEES:
                    costs = group.rent.map(lambda rent: budget(rent, 1/rooms, monthly_extra=f)['monthly_cost'])
                    summary.append(dict(scope=label, rooms=int(rooms), budget=b, fee=f, n=len(group),
                                        affordable=int((costs<=b).sum()), median=float(group.rent.median())))
    write_table('pudong_budget', pd.DataFrame(summary))
    return results, summary, paired, live


def price_cap(dev, original, test):
    """比较靠近挂牌上限和其余样本。按实际租金分层仅作事后误差分析。"""
    upper = int(dev.rent.max())
    for_export = []
    for label, frame in [('开发集折外', original), ('留出集', test)]:
        for near in (True, False):
            sel = frame[(frame.rent>=upper-100)==near]
            for_export.append(dict(dataset=label, band=f'{upper-100}–{upper} 元' if near else f'低于 {upper-100} 元',
                                   n=sel.source_row.nunique(), mae=float((sel.pred-sel.rent).abs().mean()),
                                   bias=float((sel.pred-sel.rent).mean())))
    write_table('price_cap', pd.DataFrame(for_export))
    return for_export


def main():
    dev = development()
    baseline = pd.read_csv(TABLES/'cv_predictions.csv')
    test = pd.read_csv(TABLES/'test_predictions.csv')
    other, regressors = candidates(dev, baseline)
    report = compare_classifiers(baseline, other, dev)
    extra = json.loads(OUTPUT.read_text(encoding='utf-8'))
    platforms, pudong_budget, paired, live = by_platform(dev,test)
    report.update(regressors=regressors, interval=interval(dev,test), errors=decisions(baseline,dev,test),
                  live=live, paired=paired, platforms=platforms, pudong_budget=pudong_budget, price_cap=price_cap(dev,baseline,test),
                  checksum=extra['checksum'])
    save_json(TABLES/'decision_analysis.json',report)
    print(report['comparison'], report['platforms'])


if __name__=='__main__':
    main()
