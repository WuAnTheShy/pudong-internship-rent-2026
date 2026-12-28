"""Draw supplementary figures at double-column width from frozen project results."""
from __future__ import annotations

import json

import matplotlib
matplotlib.use('Agg')
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.ticker import PercentFormatter
import numpy as np
import pandas as pd
from scipy.stats import probplot
from sklearn.metrics import average_precision_score, confusion_matrix, precision_recall_curve, roc_auc_score, roc_curve

from analysis_io import MODEL, development
from common import FULL, ROOT
from figures import CJK_FONTS
from train import TABLES, matrix

DEST = ROOT / 'report/figures/modeling'
INK, GREY, GRID = '#181a1c', '#4c555e', '#dedfe1'
BLUE, ORANGE, RED = '#2176ad', '#cd5908', '#b83932'


def read(name):
    return pd.read_csv(TABLES / f'{name}.csv')


def paper_style():
    fonts = {f.name for f in fm.fontManager.ttflist}
    cjk = next((name for name in (*CJK_FONTS, 'Hiragino Sans GB', 'Source Han Sans SC')
                if name in fonts), None)
    if not cjk:
        raise RuntimeError('绘图需要中文字体，例如 Noto Sans CJK SC 或 Microsoft YaHei')
    sans = next(f for f in ['Arial', 'Liberation Sans', 'DejaVu Sans'] if f in fonts)
    plt.rcParams.update({
        'font.family': [sans, cjk, 'DejaVu Sans'], 'font.size': 7.5, 'text.color': INK,
        'axes.labelcolor': INK, 'axes.edgecolor': INK, 'axes.linewidth': .55,
        'axes.labelpad': 3, 'axes.titlesize': 8, 'axes.titlepad': 6,
        'xtick.color': INK, 'ytick.color': INK, 'xtick.major.size': 2.6, 'ytick.major.size': 2.6,
        'xtick.major.width': .55, 'ytick.major.width': .55, 'xtick.labelsize': 7, 'ytick.labelsize': 7,
        'axes.spines.top': False, 'axes.spines.right': False, 'axes.axisbelow': True,
        'axes.spines.bottom': True, 'axes.spines.left': True,
        'grid.color': GRID, 'grid.linewidth': .35, 'lines.linewidth': 1,
        'legend.frameon': False, 'legend.fontsize': 7.2, 'legend.handlelength': 1.9,
        'legend.handletextpad': .55, 'figure.facecolor': 'white', 'savefig.dpi': 360,
        'svg.hashsalt': 'pudong-2026', 'svg.fonttype': 'path', 'axes.unicode_minus': True,
    })
    (DEST / 'svg').mkdir(parents=True, exist_ok=True)


def plate(height=2.85):
    return plt.figure(figsize=(180/25.4, height))


def panel(fig, x, y, letter):
    fig.text(x, y, letter, fontsize=10, weight='bold', va='baseline')


def export(fig, name, title):
    # Store the accessible title in the file rather than drawing a second caption.
    try:
        meta = {'Title': title}
        fig.savefig(DEST / f'{name}.png', metadata=meta)
        path = DEST / 'svg' / f'{name}.svg'
        fig.savefig(path, metadata={**meta, 'Date': None})
        # Keep generated path definitions free of backend-dependent trailing spaces.
        lines = path.read_text(encoding='utf-8').splitlines()
        path.write_text('\n'.join(line.rstrip() for line in lines) + '\n', encoding='utf-8')
    finally:
        plt.close(fig)


def coefficients():
    """Grouped forest plots of rent coefficients and high-rent odds ratios."""
    ols = read('regression_summary').set_index('term')
    logit = read('logistic_summary').set_index('term')
    fig = plate(4.65)
    groups = [('面积与户型', [FULL[1], '面积二次项', FULL[2]]), ('板块（参照金桥）', FULL[3:11]),
              ('房源标签', FULL[11:14]), ('楼层（参照中层）', FULL[14:])]
    rows, labels = [], []
    for heading, names in groups:
        labels.append((len(rows)+len(labels), heading))
        for term in names:
            rows.append((len(rows)+len(labels), term))
    positions = [r for r, _ in rows]
    order = [name for _, name in rows]
    for j, (d, col, low, high, null, label) in enumerate([
        (ols.loc[order], 'coef', 'ci_low', 'ci_high', 0, '月租系数（元/月，95% CI）'),
        (logit.reindex(order), 'odds_ratio', 'or_low', 'or_high', 1, '高报价 OR（95% CI）'),
    ]):
        left = .19 + j*.415
        panel(fig, left-.022, .95, 'ab'[j])
        ax = fig.add_axes([left, .105, .365, .85])
        ax.set_xlabel(label)
        ax.set_ylim(len(order)+len(labels)-.5, -.5)
        ax.spines['left'].set_visible(False)
        ax.set_yticks([])
        if j:
            ax.set_xscale('log')
            ax.set_xlim(.061, 5)
            ax.set_xticks([.1, .25, .5, 1, 2, 4], ['0.1', '0.25', '0.5', '1', '2', '4'])
            ax.minorticks_off()
        else:
            ax.set_xlim(-840, 460)
            ax.set_xticks([-600, -300, 0, 300])
        ax.axvline(null, color=RED, ls=(0, (1.5, 1.8)), lw=.85)
        ax.errorbar(d[col], positions, xerr=[d[col]-d[low], d[high]-d[col]], fmt='o',
                    ms=3.35, color=INK, capsize=2.1, capthick=.75, elinewidth=.8)
        trans = ax.get_yaxis_transform()
        if j == 0:
            for y, name in rows:
                term = name.split('_')[-1].replace('两室', '两居（参照一居）').replace('面积每10㎡', '面积一次项')
                ax.text(-.41, y, term.removesuffix('标签'), transform=trans, va='center', size=7.2)
            for y, heading in labels:
                ax.text(-.45, y, heading, transform=trans, weight='bold', va='center', size=7.4)
    export(fig, 'coefficients', '月租差额与高报价优势比')


def collinearity():
    d = read('vif').sort_values('vif', ascending=False)
    terms = list(d.term)
    x = matrix(development(), terms)
    corr = np.corrcoef(x, rowvar=False)
    fig = plate(3.27)
    panel(fig, .025, .932, 'a')
    panel(fig, .505, .932, 'b')
    ax = fig.add_axes([.185, .103, .275, .79])
    ax.set_title('VIF')
    y = np.arange(len(d))
    ax.barh(y, d.vif, color='#377faa', edgecolor=INK, lw=.35, height=.64)
    ax.set(yticks=y, yticklabels=[], ylim=(len(y)-.5, -.5), xlim=(0, 3), xticks=[0, 1, 2, 3])
    ax.tick_params(axis='y', length=0)
    for i, term in enumerate(terms):
        ax.text(-.56, i, str(i+1), transform=ax.get_yaxis_transform(), color=GREY, va='center', size=6.6)
        label = {'楼层_未标': '楼层未标', '面积每10㎡': '面积'}.get(term, term.split('_')[-1])
        ax.text(-.45, i, label.removesuffix('标签'), transform=ax.get_yaxis_transform(), va='center', size=7)
    heat = fig.add_axes([.535, .103, .376, .79])
    heat.set_title('Pearson r')
    palette = LinearSegmentedColormap.from_list('corr', ['#b74618', '#fffdfa', '#1668a1'])
    edge = np.arange(len(d)+1)-.5
    mesh = heat.pcolormesh(edge, edge, corr, cmap=palette, vmin=-1, vmax=1, lw=.28, edgecolor='#e2e2e2')
    heat.set(xticks=y, yticks=y, ylim=(len(y)-.5, -.5))
    ticks = [str(i+1) for i in y]
    heat.set_xticklabels(ticks)
    heat.set_yticklabels(ticks)
    heat.tick_params(length=0, labelsize=6.3, pad=2)
    heat.spines[:].set_visible(False)
    cb = fig.colorbar(mesh, cax=fig.add_axes([.929, .103, .011, .79]), ticks=[-1, -.5, 0, .5, 1])
    cb.solids.set_rasterized(False)
    cb.solids.set_edgecolor('face')
    cb.ax.tick_params(length=2, pad=2, labelsize=6.3)
    export(fig, 'vif', '方差膨胀因子与相关矩阵')


def residuals():
    data = read('ols_influence')
    info = json.loads((TABLES / 'ols_diagnostics.json').read_text(encoding='utf-8'))
    (x, y), (slope, intercept, _) = probplot(data.studentized)
    fig = plate()
    panel(fig, .02, .922, 'a')
    panel(fig, .515, .922, 'b')
    ax = fig.add_axes([.102, .17, .355, .765])
    ax.plot(x, slope*x + intercept, '--', lw=.85, color=INK)
    ax.scatter(x, y, color=BLUE, s=4, alpha=.75, linewidth=0)
    ax.set(xlabel='正态理论分位数', ylabel='学生化残差', xlim=(-3.5, 3.5), ylim=(-3.5, 3.5))
    ax = fig.add_axes([.605, .17, .355, .765])
    ax.axhline(0, ls='--', lw=.8, color=INK)
    ax.scatter(data.fitted, data.residual, color=BLUE, s=3.5, alpha=.44, linewidth=0)
    means = data.groupby(pd.qcut(data.fitted, 10), observed=True)[['fitted', 'residual']].mean()
    ax.plot(means.fitted, means.residual, 'o-', ms=3.6, lw=.85, color=ORANGE, mec='white', mew=.4, label='分组均值')
    ax.legend(loc='upper right', borderaxespad=.1)
    ax.set(xlabel='拟合月租（元/月）', ylabel='残差（元/月）', xticks=range(2000, 4501, 500),
           yticks=range(-1500, 1501, 500), xlim=(1950, 4550), ylim=(-1680, 1550))
    export(fig, 'qq', '回归残差诊断')

    cutoff = info['cook_cutoff']
    fig = plate()
    panel(fig, .02, .922, 'a')
    panel(fig, .515, .922, 'b')
    ax = fig.add_axes([.107, .17, .353, .765])
    other = fig.add_axes([.60, .17, .36, .765])
    for flag, color in [(False, BLUE), (True, ORANGE)]:
        d = data[data.high_cook == flag]
        ax.vlines(d.source_row, 0, d.cooks_d, color=color, lw=.55)
        other.scatter(d.leverage, d.studentized, color=color, s=7 if flag else 4.5,
                      alpha=.95 if flag else .48, lw=0, marker='^' if flag else 'o')
    ax.axhline(cutoff, color=INK, ls='--', lw=.75)
    ax.set(xlabel='原始行号', ylabel='Cook 距离', xlim=(0, 1300), ylim=(0, .036),
           yticks=[0, .01, .02, .03], xticks=range(0, 1201, 300))
    ax.text(1280, cutoff+.0013, '4/n', ha='right', size=7,
            bbox={'fc': 'white', 'ec': 'none', 'pad': .3})
    other.axvline(info['leverage_cutoff'], color=INK, ls='--', lw=.75)
    other.set(xlabel='杠杆值', ylabel='学生化残差', xlim=(0, .145), ylim=(-3.35, 3.35))
    other.text(info['leverage_cutoff']+.002, 2.88, '2p/n', size=7)
    for row in data.nlargest(2, 'cooks_d').itertuples():
        ax.annotate(str(row.source_row), (row.source_row, row.cooks_d), xytext=(0, 3),
                    textcoords='offset points', ha='center', size=7)
        other.annotate(str(row.source_row), (row.leverage, row.studentized), xytext=(4, 0),
                       textcoords='offset points', va='center', size=7)
    export(fig, 'cook_distance', 'Cook 距离与杠杆值')


def confusion(cuts, cms):
    # Rows are predictions and columns are actual classes, positive first.
    # sklearn uses the opposite convention and orders the negative class first.
    fig = plate()
    colors = LinearSegmentedColormap.from_list('count', ['#f5f9fc', '#b1d4e7', '#195e90'])
    vmax = np.max(cms)
    for j, (letter, cut, cm) in enumerate(zip('ab', cuts, cms)):
        panel(fig, .025+.489*j, .91, letter)
        table = cm[::-1, ::-1].T
        ax = fig.add_axes([.022+.489*j, .023, .468, .856])
        ax.set_title(f'阈值 {cut:.0%}')
        ax.set(xlim=(-.93, 2.05), ylim=(2.06, -.45))
        ax.set_axis_off()
        ax.text(-.46, -.22, '预测 / 实际', va='center', ha='center', color=GREY)
        for k, label in enumerate(['高报价', '普通报价']):
            ax.text(k+.5, -.22, label, va='center', ha='center')
        for k, label in enumerate(['提醒', '未提醒']):
            ax.text(-.46, k+.5, label, va='center', ha='center')
        for (r, c), count in np.ndenumerate(table):
            tone = count/vmax
            ax.add_patch(plt.Rectangle((c, r), 1, 1, lw=.95, fc=colors(tone), ec='white'))
            text = 'white' if tone > .75 else INK
            ax.text(c+.5, r+.5, str(count), size=12, va='center', ha='center', color=text)
        ax.plot([-.9, 2], [0, 0], color=INK, lw=.65)
        ax.plot([0, 0], [-.40, 2], color=INK, lw=.65)
    export(fig, 'confusion', '高报价混淆矩阵')


def operating_curves(test, cuts, cms):
    fpr, tpr, _ = roc_curve(test.high, test.prob)
    precision, recall, _ = precision_recall_curve(test.high, test.prob)
    auc = roc_auc_score(test.high, test.prob)
    ap = average_precision_score(test.high, test.prob)
    fig = plate(3.10)
    panel(fig, .022, .928, 'a')
    panel(fig, .515, .928, 'b')
    ax = fig.add_axes([.103, .155, .35, .727])
    pr = fig.add_axes([.593, .155, .35, .727])
    ax.set_title(f'ROC  (AUC = {auc:.3f})')
    pr.set_title(f'PR  (AP = {ap:.3f})')
    ax.plot([0, 1], [0, 1], color=GREY, ls='--', lw=.65)
    ax.plot(fpr, tpr, color=BLUE, lw=1.05)
    ax.set(xlabel='假阳性率', ylabel='真阳性率')
    pr.axhline(test.high.mean(), color=GREY, ls='--', lw=.65)
    pr.step(recall, precision, color=BLUE, where='post', lw=1.05)
    pr.set(xlabel='召回率', ylabel='精确率')
    for chart in [ax, pr]:
        chart.set(xlim=(-.015, 1.02), ylim=(-.015, 1.02),
                  xticks=np.linspace(0, 1, 5), yticks=np.linspace(0, 1, 5))
        chart.grid(True)
        chart.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        chart.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    for j, (cut, cm) in enumerate(zip(cuts, cms)):
        tn, fp, fn, tp = cm.ravel()
        p, r = tp/(tp+fp), tp/(tp+fn)
        color, shape = [(INK, 's'), (ORANGE, 'o')][j]
        for chart, xy, dest in [(ax, (fp/(fp+tn), r), [(.67, .855), (.39, .62)][j]),
                                (pr, (r, p), [(.85, .225), (.82, .88)][j])]:
            chart.plot(*xy, marker=shape, color=color, mec='white', mew=.5, ms=5.6, zorder=3)
            chart.annotate(f'{cut:.0%}', xy=xy, xytext=dest, ha='center', va='center', weight='bold',
                           color=color, arrowprops=dict(arrowstyle='-', color=color, lw=.65))
    export(fig, 'precision_recall', '高报价 ROC 与 PR 曲线')


def threshold_curves(cuts):
    d = read('threshold_sensitivity')
    fig = plate(3.05)
    specs = [('precision', '精确率', '#6357a4', 'o'), ('recall', '召回率', '#00836c', 's'),
             ('f1', 'F1', '#cd5908', '^')]
    for j, (prefix, suffix, title) in enumerate([
        ('validation_', '', '验证集'), ('cv_', '_mean', '分组交叉验证（均值 ± SD）'),
    ]):
        panel(fig, .022+.49*j, .825, 'ab'[j])
        ax = fig.add_axes([.094+.49*j, .16, .373, .612])
        ax.set_title(title)
        ax.spines[['top', 'right']].set_visible(True)
        for cut in cuts:
            ax.axvline(cut, color=GREY, ls='--', lw=.65)
        for metric, label, color, marker in specs:
            values = d[prefix+metric+suffix]
            if j:
                sd = d['cv_'+metric+'_sd']
                ax.fill_between(d.cutoff, (values-sd).clip(0, 1), (values+sd).clip(0, 1),
                                color=color, alpha=.17, lw=0)
            ax.plot(d.cutoff, values, marker=marker, ms=3, lw=1, mec=color, mew=.7,
                    mfc='white', color=color, label=label)
        ax.set(xlabel='阈值', xlim=(.085, .915), ylim=(-.028, 1.035),
               xticks=[.15, .35, .50, .70, .90], yticks=np.linspace(0, 1, 5))
        ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    fig.legend(*ax.get_legend_handles_labels(), loc='center', bbox_to_anchor=(.50, .945), ncol=3)
    export(fig, 'thresholds', '高报价提醒阈值')


def classification():
    test = read('test_predictions')
    results = json.loads((TABLES / 'evaluation.json').read_text(encoding='utf-8'))
    cuts = [results['selection']['original_f1_cutoff'], MODEL['cutoff']]
    cms = [confusion_matrix(test.high, test.prob >= cut, labels=[0, 1]) for cut in cuts]
    confusion(cuts, cms)
    operating_curves(test, cuts, cms)
    threshold_curves(cuts)


def validation():
    """Show every fold, and report pooled out-of-fold performance separately."""
    d, repeats = read('cross_validation'), read('cv_repeats')
    fig = plate(3.05)
    for j, (metric, ylabel) in enumerate([('mae', 'MAE（元/月）'), ('auc', 'AUC')]):
        panel(fig, .022+.49*j, .85, 'ab'[j])
        ax = fig.add_axes([.10+.49*j, .16, .37, .7])
        rows = [part[metric].to_numpy() for _, part in d.groupby('seed')]
        ax.boxplot(rows, widths=.53, patch_artist=True, showfliers=False,
                   medianprops=dict(color=INK, linewidth=.9),
                   boxprops=dict(facecolor='#deecf5', edgecolor=BLUE, lw=.65),
                   whiskerprops=dict(color=BLUE, lw=.65), capprops=dict(color=BLUE, lw=.65))
        for i, values in enumerate(rows, 1):
            ax.scatter(i+np.linspace(-.215, .215, len(values)), values, s=11,
                       color=BLUE, edgecolor='white', lw=.35, zorder=3, label='单折' if i == 1 else None)
        ax.scatter(np.arange(1, len(rows)+1)+.33, repeats.sort_values('seed')[metric], s=15,
                   marker='D', color=ORANGE, edgecolor='white', lw=.35, zorder=4, label='合并折外预测')
        ax.set(xlabel='验证轮次', ylabel=ylabel, xlim=(.5, len(rows)+.6))
        ax.margins(y=.08)
        ax.grid(axis='y')
    fig.legend(*ax.get_legend_handles_labels(), loc='center', bbox_to_anchor=(.50, .94), ncol=2)
    export(fig, 'cross_validation', '分组交叉验证')

    # Bars show the fold mean plus or minus one sample standard deviation.
    models = read('model_comparison').sort_values('rmse_mean')
    colors = {'面积二次项': '#188e83', 'Lasso': '#de9434', 'Ridge': '#9581bb',
              '户型面积交互': '#d27592', '扩展线性回归': '#398ac0', '基础线性回归': '#9ca5ac'}
    fig = plate()
    specs = [('mae', 'MAE（元/月）', [400, 450, 500, 550]),
             ('rmse', 'RMSE（元/月）', [500, 550, 600, 650]),
             ('r2', 'R²', [0, .1, .2, .3, .4])]
    y = np.arange(len(models))
    for j, (metric, label, ticks) in enumerate(specs):
        left = .15 + j*.288
        ax = fig.add_axes([left, .115, .246, .752])
        ax.set_title(label)
        ax.set(yticks=y, ylim=(len(y)-.5, -.5), xticks=ticks)
        ax.set_yticklabels(models.model if not j else ['']*len(y))
        ax.spines['left'].set_visible(False)
        ax.tick_params(axis='y', length=0, pad=6)
        ax.grid(axis='x')
        center, sd = models[metric+'_mean'], models[metric+'_sd']
        ax.barh(y, 2*sd, left=center-sd, height=.38, color=models.model.map(colors), lw=0)
        ax.vlines(center, y-.19, y+.19, color=INK, lw=1.15)
        span = ticks[-1] - ticks[0]
        ax.set_xlim(min(ticks[0], (center-sd).min()) - .06*span,
                    max(ticks[-1], (center+sd).max()) + .06*span)
    export(fig, 'model_comparison', '月租模型对比')


def markets():
    d = read('group_errors').query("dimension == '板块'").sort_values('mae')
    test = read('test_predictions')
    fig = plate(3.26)
    panel(fig, .025, .93, 'a')
    panel(fig, .507, .93, 'b')
    mae = fig.add_axes([.161, .117, .304, .765])
    bias = fig.add_axes([.528, .117, .444, .765])
    mae.set_title('MAE（元/月）')
    bias.set_title('估计偏差（元/月）')
    for ax in [mae, bias]:
        ax.set_ylim(len(d)-.5, -.5)
        ax.set_yticks([])
        ax.grid(axis='x')
    mae.set(xlim=(0, 850), xticks=range(0, 801, 200))
    bias.set(xlim=(-1500, 1500), xticks=range(-1000, 1001, 500))
    bias.spines['left'].set_visible(False)
    bias.axvline(0, color=INK, lw=.7, ls='--')
    rng = np.random.default_rng(2026)
    for i, row in enumerate(d.itertuples()):
        mae.text(-.035, i, f'{row.level}  (n = {row.n})', transform=mae.get_yaxis_transform(),
                 ha='right', va='center', size=7)
        mae.barh(i, row.mae, height=.5, color='#377faa', edgecolor=INK, lw=.35)
        errors = test.loc[test.market == row.level, 'error'].to_numpy()
        bias.scatter(errors, i+rng.uniform(-.245, .245, len(errors)), s=6,
                     color=np.where(errors < 0, ORANGE, BLUE), alpha=.6, lw=0)
        bias.scatter(row.bias, i, color=INK, marker='D', s=18, edgecolor='white', lw=.5, zorder=3)
    export(fig, 'market_errors', '分板块月租误差')


def main():
    with plt.rc_context():
        paper_style()
        coefficients()
        collinearity()
        residuals()
        classification()
        validation()
        markets()


if __name__ == '__main__':
    main()
