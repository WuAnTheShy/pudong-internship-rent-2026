from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import numpy as np
from sklearn.metrics import roc_curve
from common import ROOT, AREAS

DEST = ROOT / 'report/figures'
TEAL, OCHRE = '#146769', '#b66b28'


def finish(fig, name):
    fig.tight_layout(pad=1.4)
    fig.savefig(DEST/(name+'.png'), dpi=145, bbox_inches='tight', facecolor='white')
    plt.close(fig)


def draw(d, test):
    DEST.mkdir(exist_ok=True)
    for font in ['Microsoft YaHei', 'Noto Sans CJK SC', 'SimHei']:
        if any(f.name == font for f in fm.fontManager.ttflist):
            plt.rcParams['font.family'] = font
            break
    plt.rcParams.update({'axes.spines.top':False, 'axes.spines.right':False, 'axes.unicode_minus':False,
                         'axes.labelsize':9,'axes.titlesize':11,'xtick.labelsize':8,'ytick.labelsize':8})
    fig,axes=plt.subplots(1,2,figsize=(9,3))
    bins=np.arange(1650,4660,200)
    for rooms,color in [(1,TEAL),(2,OCHRE)]:
        s=d[d.rooms==rooms]
        axes[0].hist(s.rent,bins,weights=np.ones(len(s))*100/len(s),alpha=.64,color=color,label=f'{rooms}室1厅')
    axes[0].set(xlabel='整套挂牌月租（元）',ylabel='各户型内占比（%）',title='不同户型的报价分布')
    axes[0].legend(frameon=False,fontsize=8)
    order=d[d.market.isin(AREAS)].groupby('market').rent.median().sort_values().index
    axes[1].boxplot([d.loc[d.market==k,'rent'] for k in order],tick_labels=list(order),
                    medianprops={'color':OCHRE,'linewidth':2},
                    flierprops={'markersize':3, 'markeredgecolor':TEAL, 'alpha':.5})
    axes[1].set(title='九个主要挂牌板块',ylabel='整套挂牌月租（元）')
    finish(fig,'market')

    fig,axes=plt.subplots(1,2,figsize=(9,2.65),sharex=True,sharey=True)
    for ax,rooms,color in zip(axes,[1,2],[TEAL,OCHRE]):
        part=d[d.rooms==rooms]
        ax.scatter(part.area_m2,part.rent,s=11,color=color,alpha=.40,edgecolors='none')
        ax.set(xlabel='整套面积（平方米）',
               title=f'{rooms}室1厅（{len(part)} 条）   r = {part.area_m2.corr(part.rent):.3f}')
    axes[0].set_ylabel('整套挂牌月租（元）')
    finish(fig,'area')

    fig,axes=plt.subplots(1,2,figsize=(9,3))
    axes[0].scatter(test.rent,test.pred,s=13,color=TEAL,alpha=.48)
    lo=min(test.rent.min(),test.pred.min());hi=max(test.rent.max(),test.pred.max())
    axes[0].plot([lo,hi],[lo,hi],'--',color=OCHRE,lw=1)
    axes[0].set(title='独立测试挂牌',xlabel='实际整套报价（元/月）',ylabel='模型估计（元/月）')
    for rooms,color in [(1,TEAL),(2,OCHRE)]:
        sub=test[test.rooms==rooms]
        axes[1].scatter(sub.pred,sub.error,s=13,color=color,alpha=.48,label=f'{rooms}室1厅')
    axes[1].axhline(0,ls='--',color='#4b5355',lw=1)
    axes[1].set(title='预测偏差',xlabel='模型估计（元/月）',ylabel='估计减实际（元/月）')
    axes[1].legend(frameon=False,fontsize=8)
    finish(fig,'errors')

    fig,axes=plt.subplots(1,2,figsize=(9,3))
    fpr,tpr,_=roc_curve(test.high,test.prob)
    axes[0].plot(fpr,tpr,color=TEAL,lw=2)
    axes[0].plot([0,1],[0,1],'--',color='#859297')
    for column, label, marker, color in [('pred_high_original','F1 优先 15%','o',OCHRE),
                                         ('pred_high','现用 35%','s',TEAL)]:
        false_alarm = test.loc[test.high == 0, column].mean()
        recall = test.loc[test.high == 1, column].mean()
        axes[0].scatter(false_alarm, recall, label=label, marker=marker, color=color, zorder=3)
    axes[0].legend(loc='lower right', frameon=False, fontsize=8)
    axes[0].set(title='测试集 ROC',xlabel='普通挂牌被误报的比例',ylabel='高报价被识别的比例')
    cuts=np.array([0,.2,.4,.6,.8,1.000001])
    means=[];actual=[];counts=[]
    for a,b in zip(cuts[:-1],cuts[1:]):
        s=test[(test.prob>=a)&(test.prob<b)]
        if len(s):
            means.append(s.prob.mean());actual.append(s.high.mean());counts.append(len(s))
    axes[1].plot([0,1],[0,1],'--',color='#859297')
    axes[1].scatter(means,actual,s=np.array(counts)*1.2,color=OCHRE)
    axes[1].set(title='概率校准（圆点大小表示记录数）',xlabel='分箱内平均预测概率',ylabel='分箱内实际高报价比例',xlim=(0,1),ylim=(0,1.05))
    finish(fig,'classification')

