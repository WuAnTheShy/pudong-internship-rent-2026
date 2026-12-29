"""在原折上分离模型与补录数据的效果，导出离线可用的月租估计器。"""
import re

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import OneHotEncoder

from analysis_io import write_table
from common import AREAS, FULL, budget
from cross_validation import folds
from import_june import KEYWORDS
from prepare import grouped
from settings import BUDGETS, FEES, K
from train import MODELS, TABLES, matrix, reg_metrics, save_json


def booster():
    # 同一规格用于原数据和扩展数据，固定随机种子，树叶至少有 7 个训练样本。
    return GradientBoostingRegressor(n_estimators=100, learning_rate=.07, max_depth=3,
                                     min_samples_leaf=7, random_state=2026)


def enrich_groups(data):
    data = data.copy()
    data['group'] = grouped(data.to_dict('records'))
    return data


def main_inputs(data, dev, test):
    """只补同平台、同口径的一厅房源。先隔离留出小区，再做开发集验证。"""
    rows = data[data['sample']=='main'].set_index('source_row')
    hold = rows.loc[test.source_row]
    train = rows.loc[dev.source_row]
    if set(train.group) & set(hold.group):
        raise ValueError('补录后原开发集、留出集存在相同小区')
    extra = data[(data.batch=='补录') & (data.platform=='安居客') & (data.halls==1)
                 & data.market.isin(AREAS) & ~data.group.isin(hold.group)]
    return train, extra, hold


def main_validation(dev, train, extra):
    x, add = (matrix(s,FULL[1:]) for s in (train,extra))
    rows = []
    for seed, fold, a, b in folds(dev):
        allow = ~extra.group.isin(train.group.iloc[b])
        if set(train.group.iloc[a]) & set(train.group.iloc[b]):
            raise ValueError('补录后开发集同组跨折')
        for variant, feats, target in [
                ('原样本', x[a],train.rent.iloc[a]),
                ('含补录',np.vstack((x[a],add[allow])), np.r_[train.rent.iloc[a],extra.rent[allow]])]:
            y = booster().fit(feats,target).predict(x[b])
            rows.append(dict(seed=seed,fold=fold,variant=variant,n=len(target),
                             **reg_metrics(train.rent.iloc[b],y)))
    return pd.DataFrame(rows)


def compact_model(fit):
    """保存每棵树的分裂列、阈值与子节点，叶节点已经乘过学习率。"""
    def node(t,i):
        col = int(t.feature[i])
        if col < 0:
            return float(t.value[i,0,0]*fit.learning_rate)
        return [col,float(t.threshold[i]),node(t,t.children_left[i]),node(t,t.children_right[i])]
    return dict(fields=FULL[1:],base=float(fit.init_.constant_[0,0]),
                trees=[node(tree.tree_,0) for tree in fit.estimators_[:,0]])


def side_effects(out, hold):
    """在完全相同的房源上核对分组误差、尾部误差和预算两类误判。"""
    slices, costs = [], []
    for key in ('rooms','market'):
        for value, part in out.groupby(hold[key]):
            record = dict(dimension=key, level=str(value), n=len(part))
            for model in ('original','boost'):
                errors = (part[model]-part.rent).abs()
                record[model+'_mae'] = float(errors.mean())
                record[model+'_p95'] = float(errors.quantile(.95))
            slices.append(record)
            if key!='rooms':
                continue
            for fee in FEES:
                monthly = {col:part[col].map(lambda y: budget(y,1/value,monthly_extra=fee)['monthly_cost'])
                           for col in ('rent','original','boost')}
                for cap in BUDGETS:
                    ok = monthly['rent']<=cap
                    row = dict(rooms=int(value), fee=fee, budget=cap, n=len(part), affordable=int(ok.sum()))
                    for model in ('original','boost'):
                        suggested = monthly[model]<=cap
                        row[model+'_over'] = int((suggested & ~ok).sum())
                        row[model+'_missed'] = int((~suggested & ok).sum())
                    costs.append(row)
    write_table('boost_slices',pd.DataFrame(slices))
    write_table('boost_budget',pd.DataFrame(costs))
    return dict(slices=slices, costs=costs)


def paired_uncertainty(out):
    """对同一批留出组配对重抽样，固定预测，不重新选模型。正值代表改善。"""
    old, same, new = ((out[key]-out.rent).abs() for key in ('original','same','boost'))
    totals = pd.DataFrame(dict(n=1, y=out.rent, yy=out.rent**2, sse=old**2-new**2,
                               mae=old-new, added=same-new)).groupby(out.group).sum().to_numpy()
    rng = np.random.default_rng(2026)
    idx = rng.integers(len(totals), size=(10000,len(totals)))
    n, y, yy, sse, mae, added = totals[idx].sum(axis=1).T
    intervals = dict(r2=sse/(yy-y**2/n), mae=mae/n, added_mae=added/n)
    return {name:np.percentile(values,[2.5,97.5]).tolist() for name, values in intervals.items()}


def live_estimator(data, dev, test):
    train, extra, hold = main_inputs(data,dev,test)
    cv = main_validation(dev,train,extra)
    old = pd.read_csv(TABLES/'model_folds.csv')
    paired = cv[cv.variant=='含补录'].merge(old[old.model=='面积二次项'],on=['seed','fold'],
                                          suffixes=('','_old'), validate='1:1')
    if len(paired)!=len(cv)//2:
        raise ValueError('原回归与增强模型缺少配对折')
    write_table('boost_cv',cv)
    out = hold[['id','group','rent']].copy()
    out['original'] = test.pred.to_numpy()
    if not np.array_equal(hold.rent,test.rent) or not np.array_equal('aj-'+test.listing_id.astype(str),hold.id):
        raise ValueError('论文测试样本匹配失败')
    result = [dict(model='论文回归', n=len(train), **reg_metrics(out.rent,out.original))]
    for label, frame, field in [('原样本',train,'same'),('含补录',pd.concat([train,extra]),'boost')]:
        fit = booster().fit(matrix(frame,FULL[1:]),frame.rent)
        out[field] = fit.predict(matrix(hold,FULL[1:]))
        result.append(dict(model='梯度提升·'+label, n=len(frame), **reg_metrics(out.rent,out[field])))
    save_json(MODELS/'boost.json', compact_model(fit))
    write_table('boost_test',out.reset_index())
    write_table('boost_comparison',pd.DataFrame(result))
    return dict(test=result, count=len(hold), groups=hold.group.nunique(), **side_effects(out,hold),
                ci=paired_uncertainty(out), wins=int((paired.rmse<paired.rmse_old).sum()),
                cv=cv.groupby('variant',sort=False)[['mae','rmse','r2']].mean().reset_index().to_dict('records'))


def features(d):
    """只提取能在看报价之前观察到的结构、位置和住房描述。"""
    values = d[['area_m2','rooms','halls','south']].copy()
    for key in ['metro','elevator','floors_total','subway_m']:
        values[key] = pd.to_numeric(d[key],errors='coerce').fillna(-1)
    for keyword in KEYWORDS:
        values[keyword] = d.attributes.str.contains(keyword,regex=False)
    for pattern in ['公寓|大厦|酒店|商住','路[0-9]+号','新村|小区','苑|花园']:
        values[pattern] = d.community.str.contains(pattern)
    lines = d.lines.map(lambda s: set(re.findall(r'\d+',s)))
    for i in range(1,20):
        values['线路'+str(i)] = lines.map(lambda row: str(i) in row)
    return values.to_numpy(dtype=float)


def predict(train, valid):
    if set(train.group) & set(valid.group) or set(train.platform)!=set(valid.platform):
        raise ValueError('分组跨折或平台混合')
    names = ['rooms','halls','market']
    cats = OneHotEncoder(handle_unknown='ignore',sparse_output=False).fit(train[names])
    def design(frame):
        a = (frame.area_m2.to_numpy()-50)/10
        return np.column_stack((a, a**2, frame.south, cats.transform(frame[names])))
    x, z = design(train),design(valid)
    log = Ridge(alpha=1).fit(x,np.log(train.rent))
    ridge = np.exp(log.predict(z))
    linear = Ridge(alpha=1).fit(x,train.rent).predict(z)
    if train.platform.iloc[0]=='贝壳':
        # 小样本只保留原对数岭回归。
        return ridge, ridge, linear
    cols = ['market','floor_band']
    loc = OneHotEncoder(handle_unknown='ignore',sparse_output=False).fit(train[cols])
    x, z = [np.column_stack((features(a),loc.transform(a[cols]))) for a in (train,valid)]
    pred = booster().fit(x,train.rent).predict(z)
    return pred,ridge,linear


def platform_predictions(data, paired=False):
    # 配对比较保留原记录顺序和原来的分折。排除补录后通过地址连到验证小区的任何记录。
    base = data[data.batch=='原样本'].copy() if paired else data.copy()
    base['split_group'] = grouped(base.to_dict('records')) if paired else base.group
    runs = []
    for platform, d in base.groupby('platform', sort=False):
        extra = data[(data.batch=='补录') & (data.platform==platform)]
        for fold,(a,b) in enumerate(GroupKFold(K).split(d, groups=d.split_group),1):
            train,valid = d.iloc[a],d.iloc[b]
            out = valid[['id','sample','platform','price_type','group','rent']].copy()
            out['fold'] = fold
            out['baseline'] = train.rent.mean()
            out['pred'],out['ridge'],out['linear_control'] = predict(train,valid)
            if paired:
                allow = extra[~extra.group.isin(valid.group)]
                out['added_n'] = len(allow)
                out['same'] = out.pred
                out['pred'] = predict(pd.concat([train,allow]),valid)[0]
            runs.append(out)
    result = pd.concat(runs).sort_index()
    if len(result)!=len(base) or not result.id.is_unique or result.isna().any().any() or not result.pred.gt(0).all():
        raise ValueError('折外预测缺失、重复或无效')
    return result


def paired_evaluation(data):
    out = platform_predictions(data,paired=True)
    summary = []
    for name,d in out.groupby('platform',sort=False):
        row = dict(platform=name,n=len(d),groups=d.group.nunique())
        for col in ['ridge','same','pred']:
            row.update({col+'_'+k:v for k,v in reg_metrics(d.rent,d[col]).items()})
        summary.append(row)
    write_table('paired_predictions',out)
    write_table('paired_regression',pd.DataFrame(summary))
    return summary
