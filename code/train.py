"""Fit course baselines and candidate models, select on validation, score unseen groups."""
import json
import inspect
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import GroupShuffleSplit
from sklearn.metrics import (mean_absolute_error, root_mean_squared_error, r2_score, roc_auc_score,
                             brier_score_loss, f1_score, precision_score, recall_score, confusion_matrix)
from common import ROOT, BASE, FULL, INTERACTION, vector
from prepare import prepare

REG = {'基础线性回归':BASE, '扩展线性回归':FULL, '含户型面积交互回归':FULL+[INTERACTION]}
MAIN = '普通逻辑回归（完整变量）'
CLS = {'基础普通逻辑回归':(BASE, 0), MAIN:(FULL, 0),
       **{f'扩展L2（强度{a:g}）':(FULL, a) for a in (0.1, 1., 10.)}}
TABLES = ROOT / 'report/tables'


def save_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


def matrix(d, fields):
    return np.asarray([vector(row, fields) for row in d.to_dict('records')])


def fit_ols(d, name):
    fields = REG[name]
    x = matrix(d, fields)
    if np.linalg.matrix_rank(x) != len(fields):
        raise ValueError('设计矩阵秩不足')
    fit = sm.OLS(d.rent.to_numpy(), x).fit(cov_type='cluster', cov_kwds={'groups': d.group}, use_t=True)
    return {'name':name, 'fields':fields, 'coef':fit.params.tolist(), 'ci':fit.conf_int().tolist()}


def fit_classifier(d, name):
    fields, alpha = CLS[name]
    x = matrix(d, fields)
    if not alpha:
        res = sm.GLM(d.high.to_numpy(), x, family=sm.families.Binomial()).fit()
        if not res.converged:
            raise ValueError('普通逻辑回归未收敛')
        beta = res.params
    else:
        sc = StandardScaler().fit(x[:,1:])
        param = {'alpha':alpha} if 'alpha' in inspect.signature(LogisticRegression).parameters else {'C':1/alpha}
        m = LogisticRegression(max_iter=3000, tol=1e-8, **param).fit(sc.transform(x[:,1:]), d.high)
        slopes = m.coef_[0] / sc.scale_
        beta = np.r_[m.intercept_[0] - sc.mean_ @ slopes, slopes]
    return {'name':name,'fields':fields,'coef':beta.tolist(),
            'penalty':'l2' if alpha else 'none','strength':alpha}


def paired_brier(val, p_main, p_other):
    """Resample the same validation groups for both fixed predictions."""
    y = val.high.to_numpy()
    delta = (y-p_main)**2 - (y-p_other)**2
    groups = pd.DataFrame({'group':val.group.to_numpy(),'diff':delta}).groupby('group')['diff']
    totals, counts = groups.sum().to_numpy(), groups.size().to_numpy()
    idx = np.random.default_rng(2026).integers(len(counts), size=(10000,len(counts)))
    means = totals[idx].sum(axis=1)/counts[idx].sum(axis=1)
    return dict(main_minus_l2=float(delta.mean()), groups=len(counts), draws=len(means),
                conditional_interval=np.quantile(means,[.025,.975]).tolist())


def score(model, d, logistic=False):
    val = matrix(d, model['fields']) @ model['coef']
    return expit(val) if logistic else val


def reg_metrics(y, pred):
    return {'mae':float(mean_absolute_error(y,pred)), 'rmse':float(root_mean_squared_error(y,pred)),
            'r2':float(r2_score(y,pred))}


def class_metrics(y, p, cut):
    label = p >= cut
    return {'brier':float(brier_score_loss(y,p)), 'auc':float(roc_auc_score(y,p)),
            'precision':float(precision_score(y,label,zero_division=0)), 'recall':float(recall_score(y,label)),
            'f1':float(f1_score(y,label)), 'cm':confusion_matrix(y,label,labels=[0,1]).tolist()}


def holdout(df, fraction, seed):
    a,b = next(GroupShuffleSplit(n_splits=1,test_size=fraction,random_state=seed).split(df, groups=df.group))
    return df.iloc[a].copy(),df.iloc[b].copy()


def train():
    TABLES.mkdir(exist_ok=True)
    all_rows = prepare()
    core = all_rows.loc[all_rows.core == 1].copy()
    dev,test = holdout(core, .2, 2026)
    train,val = holdout(dev, .25, 2027)
    threshold = float(train.rent.quantile(.75))
    for d in (dev,test,train,val):
        d['high'] = (d.rent >= threshold).astype(int)
    all_rows['split'] = '仅描述'
    for d,k in [(train,'训练'),(val,'验证'),(test,'测试')]:
        all_rows.loc[d.index,'split'] = k
    all_rows.to_csv(ROOT/'data/processed/listings.csv',index=False,encoding='utf-8-sig')
    reg_val = {k:reg_metrics(val.rent,score(fit_ols(train,k),val)) for k in REG}
    cls_val = {}
    probabilities = {}
    for k in CLS:
        probabilities[k] = score(fit_classifier(train,k), val, True)
        cls_val[k] = {'brier':float(brier_score_loss(val.high,probabilities[k])),
                      'auc':float(roc_auc_score(val.high,probabilities[k]))}
    reg_name = min(reg_val,key=lambda k:reg_val[k]['rmse'])
    # The ordinary full model is the specified primary analysis. Rank L2 variants
    # only within the comparison experiment, never for deployment.
    cls_name = MAIN
    l2_name = min((k for k in CLS if CLS[k][1]),key=lambda k:cls_val[k]['brier'])
    paired = paired_brier(val, probabilities[MAIN], probabilities[l2_name])
    # Select both operating points before refitting on the development groups.
    candidates = []
    for percent in range(10, 91, 5):
        cut = percent / 100
        label = probabilities[cls_name] >= cut
        candidates.append(dict(cutoff=cut, precision=float(precision_score(val.high,label,zero_division=0)),
                               recall=float(recall_score(val.high,label)), f1=float(f1_score(val.high,label))))
    balanced = max(candidates, key=lambda x: (min(x['precision'],x['recall']), x['f1'], -abs(x['cutoff']-.5)))
    original = max(candidates, key=lambda x: (x['f1'], -abs(x['cutoff']-.5)))
    cutoff = balanced['cutoff']
    selection = dict(regression=reg_name,classification=cls_name,cutoff=float(cutoff),threshold=threshold,
                     classification_policy='完整变量普通逻辑回归用于提醒，L2 仅作对照，按验证集 Brier 选对照强度',
                     l2_comparator=l2_name,paired_validation_brier=paired,
                     original_f1_cutoff=original['cutoff'], cutoff_validation=candidates,
                     regression_validation=reg_val,classification_validation=cls_val)
    save_json(ROOT/'models/selection.json',selection)
    ols = fit_ols(dev,reg_name)
    fitted = {k:fit_classifier(dev,k) for k in CLS}
    logit = fitted[MAIN]
    save_json(ROOT/'models/comparisons.json', {k:v for k,v in fitted.items() if k != MAIN})
    coverage = {f'{place}|{int(rooms)}':dict(n=len(s),min=float(s.area_m2.min()),max=float(s.area_m2.max()))
                for (place,rooms),s in dev.groupby(['market','rooms'])}
    bundle = dict(ols=ols,logit=logit,coverage=coverage,threshold=threshold,cutoff=float(cutoff),
                  area_range=[float(dev.area_m2.min()),float(dev.area_m2.max())], fit_rows=len(dev),
                  area_center_m2=50,area_unit_m2=10,market_reference='金桥',floor_reference='中层')
    save_json(ROOT/'models/model.json',bundle)
    pred = score(ols,test)
    test_probs = {k:score(model,test,True) for k,model in fitted.items()}
    prob = test_probs[MAIN]
    test = test.assign(pred=pred,prob=prob,prob_l2=test_probs[l2_name],
                       pred_high_l2=(test_probs[l2_name]>=cutoff).astype(int),
                       pred_high=(prob>=cutoff).astype(int),
                       pred_high_original=(prob>=original['cutoff']).astype(int),error=pred-test.rent)
    test.to_csv(TABLES/'test_predictions.csv',index=False,encoding='utf-8-sig')
    layout_base = test.rooms.map(dev.groupby('rooms').rent.median())
    regression = {'开发集总体中位数':reg_metrics(test.rent,np.full(len(test),dev.rent.median())),
                  '开发集分户型中位数':reg_metrics(test.rent,layout_base),
                  **{k:reg_metrics(test.rent,score(fit_ols(dev,k),test)) for k in REG}}
    classification = {'开发集正例率':class_metrics(test.high,np.full(len(test),dev.high.mean()),cutoff),
                      **{k:class_metrics(test.high,p,cutoff) for k,p in test_probs.items()}}
    grouped_indices = list(test.groupby('group').indices.values())
    rng = np.random.default_rng(2026)
    errors,aucs = [],[]
    for _ in range(500):
        idx = np.concatenate([grouped_indices[i] for i in rng.integers(len(grouped_indices),size=len(grouped_indices))])
        s = test.iloc[idx]
        errors.append(s.error.abs().mean())
        if s.high.nunique()==2:
            aucs.append(roc_auc_score(s.high,s.prob))
    sample = {'n':len(all_rows),'core':len(core),'unique_communities':int(core.community.nunique()),
              'groups':int(core.group.nunique()),'floor_unknown':int((all_rows.floor_band=='未标').sum()),
              'floor_total_missing':int(all_rows.floors_total.isna().sum()),
              'name_fixed':int(all_rows.corrected_name.sum()),'market_mismatch':int((all_rows.market!=all_rows.search_area).sum()),
              'similar':int(all_rows.same_attributes.sum())}
    splits = {k:dict(n=len(d),groups=int(d.group.nunique()),high=float(d.high.mean())) for k,d in [('训练',train),('验证',val),('测试',test)]}
    by_rooms = {str(k):dict(n=len(s),mae=float(s.error.abs().mean()),bias=float(s.error.mean())) for k,s in test.groupby('rooms')}
    worst = test.loc[test.error.abs().idxmax(),['source_row','community','market','rooms','area_m2','rent','pred']].to_dict()
    for k in ('source_row','rooms','rent'):
        worst[k] = int(worst[k])
    cutoff_comparison = {'原方案':dict(cutoff=original['cutoff'], **class_metrics(test.high,prob,original['cutoff'])),
                         '均衡方案':dict(cutoff=cutoff, **classification[cls_name])}
    summary = dict(sample=sample,splits=splits,selection=selection,regression=regression,classification=classification,
                   cutoff_comparison=cutoff_comparison,
                   bootstrap={'mae':np.quantile(errors,[.025,.975]).tolist(),'auc':np.quantile(aucs,[.025,.975]).tolist()},
                   by_rooms=by_rooms,worst=worst)
    save_json(TABLES/'evaluation.json',summary)
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    train()

