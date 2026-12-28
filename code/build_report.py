"""Build the self-contained interactive report and its A4 print edition."""
from __future__ import annotations

import argparse
import base64
from collections.abc import Iterable, Mapping, Sequence
import html
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from typing import Any

import numpy as np
import pandas as pd

from common import AREAS, BANDS, ROOT, estimate
from figures import draw
from prepare import iqr_bounds

REPORT = ROOT / 'report'
CODE = ROOT / 'code'
SOURCE = 'https://github.com/yuancaoyaoHW/China-rent-skills/blob/9e2fd77d7e7e9636bd423e843b0e8b1da85ffcb1/anjuke_candidates_clean.csv'
UPSTREAM = 'https://github.com/yuancaoyaoHW/China-rent-skills#样本数据说明'
TITLE = '上海浦东实习租房报价分析与高租金房源识别'
SUBTITLE = '基于一居、两居整租数据'


def _require_file(path: Path) -> Path:
    if not path.is_file():
        raise FileNotFoundError(f'缺少必要输入文件：{path}，请先运行 code/train.py。')
    return path


def table(headers: Sequence[Any], rows: Iterable[Sequence[Any]]) -> str:
    """Render an HTML table with escaped cells inside a horizontal scroll wrapper."""
    def row(values: Sequence[Any], tag: str) -> str:
        return '<tr>' + ''.join(f'<{tag}>{html.escape(str(v))}</{tag}>' for v in values) + '</tr>'
    return (
        '<div class="scroll"><table><thead>'
        + row(headers, 'th')
        + '</thead><tbody>'
        + ''.join(row(r, 'td') for r in rows)
        + '</tbody></table></div>'
    )


def picture(name: str, text: str) -> str:
    """Embed a PNG figure from ``report/figures`` as a base64 data URI."""
    img_path = _require_file(REPORT / 'figures' / f'{name}.png')
    encoded = base64.b64encode(img_path.read_bytes()).decode('ascii')
    safe_text = html.escape(text)
    return f'<figure><img alt="{safe_text}" src="data:image/png;base64,{encoded}"><figcaption>{safe_text}</figcaption></figure>'


def section(i: int, title: str, body: str) -> str:
    """Wrap one A4 sheet section with consistent header and page footer."""
    return (
        f'<article class="sheet" id="study-{i}">'
        '<header>统计分析与建模　／　上海浦东整租研究</header>'
        f'<h2>{html.escape(title)}</h2>{body}'
        f'<footer>2026 年 6 月挂牌快照　 ·　整套月租（人民币元）　 ·　{i} / 8</footer>'
        '</article>'
    )


def options(items: Iterable[str]) -> str:
    """Render HTML ``<option>`` tags with escaped text."""
    return ''.join(f'<option>{html.escape(x)}</option>' for x in items)


def controls(model: Mapping[str, Any], d: pd.DataFrame) -> str:
    min_a, max_a = model['area_range']
    return f'''<section class="interactive" id="workbench"><h2>实习租房预算</h2>
    <h3>查询挂牌</h3><div class="controls" id="listFilter">
    <label>实际挂牌板块<select id="place"><option value="">全部</option>{options(sorted(d.market.unique()))}</select></label>
    <label>整套户型<select id="layout"><option value="">全部</option><option value="1">一室一厅</option><option value="2">两室一厅</option></select></label>
    <label>整套月租上限（元）<input type="number" min="0" id="cap" value="4000"></label></div>
    <p id="filterResult" role="status"></p><div class="scroll"><table><thead><tr><th>小区</th><th>板块</th><th>户型</th><th>面积（㎡）</th><th>整套元/月</th></tr></thead><tbody id="sampleBody"></tbody></table></div>
    <nav class="pagination" id="listPages" aria-label="挂牌列表分页" hidden>
      <button type="button" id="prevPage">上一页</button>
      <label>第 <select id="listPage" aria-label="选择页码"></select> 页，共 <span id="pageCount"></span> 页</label>
      <button type="button" id="nextPage">下一页</button>
    </nav>
    <h3>按房源条件估算月租</h3><p>整套租金用含面积二次项的多元回归估算，高报价概率用普通逻辑回归计算。覆盖九个主要板块，请勾选广告明确标注的条件。</p>
    <form id="estimator"><div class="controls">
    <label>挂牌板块<select id="areaMarket">{options(['川沙']+[x for x in AREAS if x!='川沙'])}</select></label>
    <label>卧室数<select id="bedrooms"><option>2</option><option>1</option></select></label>
    <label>整套面积（㎡）<input id="size" type="number" min="{min_a}" max="{max_a}" step="any" value="65" required></label>
    <label>楼层段<select id="floor">{options(BANDS)}</select></label>
    <label>有电梯标签<input type="checkbox" id="elevator" checked></label><label>有轨交标签<input type="checkbox" id="metro" checked></label>
    <label>挂牌注明朝向含南<input type="checkbox" id="south" checked></label></div>
    <button>估算月租并计算预算</button></form><output id="estimate" aria-live="polite">选择房源条件后可估价。</output>
    <h3>算算自己要付多少钱</h3><p>可直接输入挂牌价。两人均摊填 50%，独居填 100%。假设按月付租，首月支付个人附加费与可退押金。</p>
    <form id="budgetForm" onsubmit="return false"><div class="controls">
    <label>整套月租（元）<input type="number" id="costRent" min="1" max="1000000" value="4000" required></label>
    <label>个人承担（%）<input type="number" id="fraction" min="0.1" max="100" step="any" value="50" required></label>
    <label>居住月数<input type="number" id="months" min="1" max="120" value="3" required></label>
    <label>个人附加费（元/月）<input type="number" id="extra" min="0" value="200" required></label>
    <label>押金（月）<input type="number" id="deposit" min="0" step="any" value="1" required></label></div></form>
    <output id="expense" aria-live="polite"></output><p class="muted">三个月的预算按你填写的条件计算。租期、押金和服务费请以合同为准。</p></section>'''


def build() -> Path:
    """Build figures and assemble the self-contained interactive HTML report."""
    listings_path = _require_file(ROOT / 'data/processed/listings.csv')
    eval_path = _require_file(REPORT / 'tables/evaluation.json')
    model_path = _require_file(ROOT / 'models/model.json')
    test_path = _require_file(REPORT / 'tables/test_predictions.csv')
    css_path = _require_file(CODE / 'style.css')
    js_path = _require_file(CODE / 'application.js')

    d = pd.read_csv(listings_path)
    s = json.loads(eval_path.read_text(encoding='utf-8'))
    m = json.loads(model_path.read_text(encoding='utf-8'))
    test = pd.read_csv(test_path)
    draw(d, test)
    reg=s['regression'][m['ols']['name']]
    cls=s['classification'][m['logit']['name']]
    tn, fp = cls['cm'][0]
    fn, tp = cls['cm'][1]
    q = s['sample']
    v = s['selection']
    pages=[]
    pages.append(f'''<article class="sheet"><header>统计分析与建模　／　2026 年期末项目</header>
    <h1>{TITLE}</h1><p class="lead">{SUBTITLE}</p>
    <h3>研究问题</h3><p class="lead">在浦东实习三个月，每人每月有 2000 元房租预算，怎样根据房源条件判断个人负担？我们估算整套月租，识别可能达到 4000 元的挂牌，再按个人承担比例计算支出。</p>
    <div class="metric"><div><strong>{len(d):,}</strong>整租挂牌记录</div><div><strong>{int(d.rent.median()):,} 元</strong>样本整套月租中位数</div><div><strong>{reg['mae']:.0f} 元</strong>测试房源平均估价误差</div></div>
    <h3>主要发现</h3><p>一居挂牌月租中位数为 3500 元，两居为 4000 元。以月租 4000 元的两居室为例，两人若平摊租金，每人每月需准备 2000 元，水电等费用另算。</p>
    <p>在 266 条来自其他小区或地址组的测试挂牌上，含面积二次项的多元回归估价与月租平均相差 {reg['mae']:.0f} 元。普通逻辑回归按 {m['cutoff']:.0%} 的概率门槛提醒时，{tp+fn} 条高报价中找出了 {tp} 条，漏掉 {fn} 条；另外有 {fp} 条普通报价也触发了提醒。</p>
    <h3>数据范围</h3><p>据数据整理者说明，这批安居客挂牌采集于 2026 年 6 月，整套报价在 1750—4500 元/月之间。挂牌只记录了房东或中介的要价。最终签约金额、租客身份和居住时长都无法从中确定。</p>
    <p>挂牌数据由 yuancaoyaoHW 整理，见 China-rent-skills 的 <a href="{SOURCE}">固定版本 CSV</a>，采集时间见<a href="{UPSTREAM}">原仓库说明</a>。</p>
    <p>项目仓库　<a href="https://github.com/WuAnTheShy/pudong-internship-rent-2026">github.com/WuAnTheShy/pudong-internship-rent-2026</a></p>
    <nav class="screen study-links" aria-label="报告目录"><a href="#study-2">清洗与分组</a><a href="#study-3">数据分布</a><a href="#study-4">月租估计</a><a href="#study-5">分类与优化</a><a href="#study-6">系数解读</a><a class="button" href="#workbench">查看房源与预算</a></nav><footer>研究摘要　 ·　1 / 8</footer></article>''')
    bymarket=d.groupby('market').rent.agg(['size','median']).sort_values('size',ascending=False)
    market_rows=[[k,int(a['size']),int(a['median'])] for k,a in bymarket.iterrows()]
    market_table=table(['实际板块','条数','月租中位数','实际板块','条数','月租中位数'],
                       [market_rows[i]+(market_rows[i+6] if i+6<len(market_rows) else ['—']*3) for i in range(6)])
    area_lo,area_hi=iqr_bounds(d.area_m2)
    rent_lo,rent_hi=iqr_bounds(d.rent)
    splits=table(['集合','挂牌数','小区或地址组数','高报价占比'],
                 [[k,x['n'],x['groups'],f"{x['high']:.1%}"] for k,x in s['splits'].items()])
    pages.append(section(2,'清洗、分组与标签定义',f'''<p>原始 CSV 有 17 列。逐条核对挂牌原文后，1262 条均为浦东整租，链接各异。花木 2 条、王港 1 条只供查询和描述。<b>其余九个板块共 {q['core']} 条进入建模。</b></p>'''+
        table(['问题','核查结果与处理'],[
          ['小区名混入宣传文字',f"{q['name_fixed']} 条统一去掉“7日内实拍验真”前缀。按规范化小区名或相同地址连接成组。"],
          ['搜索板块和实际板块',f"{q['market_mismatch']} 条不一致。采用挂牌的实际板块训练，保留搜索入口，方便回查。"],
          ['楼层及标签',f"{q['floor_unknown']} 条未明确高、中、低楼层，独立标记“未标”。2 条总楼层缺失，总楼层只用于核对记录。电梯及轨交变量表示广告是否标注。"],
          ['相似挂牌',f"{q['similar']} 条与其他广告属于同组，且户型、面积、月租和楼层记录相同。缺少室号，无法确认是否为同一套房，因此保留各条挂牌，并将同组房源放入同一数据集。"],
          ['异常值核对',f'按全样本 1.5 倍四分位距检查。面积界限为 {area_lo:g} 至 {area_hi:g} 平方米，{int(d.area_flag.sum())} 条超过上界。核对原文后保留并标记。月租界限为 {rent_lo:g} 至 {rent_hi:g} 元，越界 {int(d.rent_flag.sum())} 条。'],
          ['模型输入','面积按每 10 平方米计，板块、楼层和户型按类别编码，设施按广告标签记 0 或 1。剔除租金衍生信息、搜索网址和平台评分。']])+splits+
        f'''<p>以小区或地址为单位随机分组，同一组的挂牌放在一起。先留出 20% 的组做最终测试，再从剩余组中取 25% 用于比较模型。训练集月租第 75 百分位为 <b>{m['threshold']:,.0f} 元</b>，达到此价即标记为高报价。许多房源恰好报到这个价，所以训练集中有 {s['splits']['训练']['high']:.1%} 达到高报价标准。</p>'''))
    pages.append(section(3,'挂牌分布与面积关联',
        picture('market','图 1a　左图为各户型内部的月租分布。右图展示主要板块的中位数和四分位区间。')+
        f'''<p>一居、两居月租中位数分别为 3500、4000 元。九个主要板块中，御桥为 3200 元，北蔡、张江和唐镇均为 4000 元。样本中有 {int((d.rent==4500).sum())} 条达到价格上限 4500 元。</p>'''+
        market_table+picture('area','图 1b　每点为一条挂牌，r 为面积与月租的皮尔逊相关系数。')+
        f'''<p>全样本相关系数为 {d.area_m2.corr(d.rent):.3f}。一居呈正相关，两居的线性关系很弱。两种户型的搜索价档、地段和面积分布都有差异。建模时同时控制户型与板块，并检验面积与户型的交互项。</p>'''))
    rv=v['regression_validation']
    rt=s['regression']
    rows=[[k, '—' if k not in rv else f"{rv[k]['rmse']:.1f}",f"{x['mae']:.1f}",f"{x['rmse']:.1f}",f"{x['r2']:.3f}"] for k,x in rt.items()]
    worst=s['worst']
    pages.append(section(4,'整套月租估计与误差', '''<p>我们用普通最小二乘法估计整套月租。基础模型只用面积和户型，扩展模型加入板块、设施标签和楼层，在扩展模型中加入面积平方项后，开发集分组验证的 25 折中有 24 折的 RMSE 下降。按第 11 章多项式回归方法，选用面积二次项模型，用 993 条开发集挂牌重新拟合。</p>'''+
        table(['方案','验证 RMSE','测试 MAE','测试 RMSE','测试 R²'],rows)+picture('errors','图 2　虚线分别表示估计等于挂牌价和估计误差为零。高价端仍有明显低估。')+
        f'''<p>平均绝对误差（MAE）把每套房估高或估低的金额取绝对值，再求平均。与按户型直接取月租中位数相比，二次项模型的平均绝对误差降低了 {1-reg['mae']/rt['开发集分户型中位数']['mae']:.1%}。测试集中一居 MAE 为 {s['by_rooms']['1']['mae']:.0f} 元，两居为 {s['by_rooms']['2']['mae']:.0f} 元。相对原扩展线性回归，MAE 降低了 {rt["扩展线性回归"]["mae"]-reg["mae"]:.1f} 元。</p>
        <p>最大绝对误差出现在{worst['market']}的{worst['community']}，挂牌 {worst['rent']} 元，模型估计 {worst['pred']:.0f} 元。装修、实际维护和附加收费等字段不足，单条挂牌应结合实际合同条件核实。</p>'''))
    cv=v['classification_validation']
    pair=v['paired_validation_brier']
    l2=v['l2_comparator']
    main=v['classification']
    crows=[[k+(' · 现用' if k==main else ''),f"{x['brier']:.4f}",f"{x['auc']:.3f}",f"{s['classification'][k]['brier']:.4f}",f"{s['classification'][k]['auc']:.3f}"] for k,x in cv.items()]
    comparison=s['cutoff_comparison']
    cutrows=[['F1 优先' if name=='原方案' else '现用门槛',f"{x['cutoff']:.0%}",f"{x['precision']:.1%}",f"{x['recall']:.1%}",f"{x['f1']:.3f}",
              x['cm'][0][1],x['cm'][1][0]] for name,x in comparison.items()]
    validation=next(x for x in v['cutoff_validation'] if x['cutoff']==m['cutoff'])
    pages.append(section(5,'高报价识别与误报成本',f'''<p>用<b>普通逻辑回归</b>预测月租达到 {m['threshold']:,.0f} 元的概率。基础版只用户型和面积，完整版再加入板块、楼层和设施标签。L2 对照使用相同的完整变量。Brier 分数越低，概率预测误差越小。</p>'''+
        table(['逻辑回归方案','验证 Brier','验证 AUC','测试 Brier','测试 AUC'],crows)+
        f'''<p>L2 最优强度为 10，验证 Brier 降低 {pair['main_minus_l2']:.4f}。考虑到改善有限，且普通模型便于直接解释系数，本次复核后选用完整变量普通逻辑回归。L2 仅作对照。</p>'''+
        picture('classification','图 3　普通逻辑回归的测试 ROC 和概率校准。两种门槛对应同一条 ROC 曲线。')+
        f'''<p>在 229 条验证挂牌上比较 17 个门槛。以 F1 最高为准得到 15%。改为最大化精确率与召回率中的较小值，得到 {m['cutoff']:.0%}，验证精确率 {validation['precision']:.1%}、召回率 {validation['recall']:.1%}。</p>'''+
        table(['同批测试','门槛','精确率','召回率','F1','误报','漏报'],cutrows)+
        f'''<p>按 {m['cutoff']:.0%} 提醒，{tp+fp} 次中有 {tp} 次命中。比 15% 少 {comparison['原方案']['cm'][0][1]-fp} 次误报，多漏 {fn-comparison['原方案']['cm'][1][0]} 条。模型和门槛经过复核，已看过这批测试结果，仍需用新月份房源验证。</p>'''))
    co=dict(zip(m['ols']['fields'],zip(m['ols']['coef'],m['ols']['ci'])))
    cr=[[{'面积每10㎡':'面积一次项 A','面积二次项':'面积二次项 A²'}.get(k,k),f'{co[k][0]:+.0f}',f'[{co[k][1][0]:+.0f}, {co[k][1][1]:+.0f}]'] for k in ['面积每10㎡','面积二次项','两室','板块_川沙','电梯标签','轨交标签','楼层_未标']]
    ci=s['bootstrap']
    logit_slopes=dict(zip(m['logit']['fields'],m['logit']['coef']))
    odds_ratio=np.exp(logit_slopes['两室'])
    pages.append(section(6,'哪些属性与报价相关', '''<p>设 A =（面积 − 50）/ 10，月租模型同时使用 A 和 A²。参照组为一居、金桥和中层。95% 区间按小区／地址组计算聚类稳健标准误。</p>'''+
        table(['回归项','回归系数（元/月）','95% 区间（元/月）'],cr)+
        f'''<p>其他条件相同，面积从 40 增至 50㎡，估价增加约 313 元；从 60 增至 70㎡，增加约 108 元。曲线在约 {m['turning_area_m2']:.1f}㎡ 后回落，可能与报价上限有关，不能据此推断大户型市场租金更低。面积相同且其余输入相同的两居相对一居约高 {co['两室'][0]:.0f} 元。固定其他属性时，川沙相对金桥约低 {abs(co['板块_川沙'][0]):.0f} 元。</p>
        <p>表中，标注有电梯的房源估价反而较低。预算筛选会改变进入样本的房源组合，标签缺失还可能反映发布习惯。因此该差额适合描述此批挂牌中的关联，不能推导安装电梯后的租金变化。轨交标签的区间跨过零，数据也没有可靠的步行距离或到单位的通勤时长。</p>
        <p>逻辑回归中，两居相对一居的高报价优势比约为 {odds_ratio:.2f}。保持其余输入相同，高报价概率 p 对应的优势 p/(1−p) 按此倍数变化。概率本身的增幅取决于起始概率。这里用未加惩罚项的普通逻辑回归估计条件关联。</p>
        <h3>不确定性</h3><p>固定模型，对 67 个测试组有放回抽样 500 次。MAE 的 95% 百分位区间为 {ci['mae'][0]:.0f}—{ci['mae'][1]:.0f} 元，AUC 为 {ci['auc'][0]:.3f}—{ci['auc'][1]:.3f}。此范围反映测试小区构成的变化。单套房的可能误差、模型选择及未来市场变化需要另行评估。</p>
        <p>开发集五轮五折按组验证，每轮合并折外预测后，平均 MAE 为 438.8 元，平均 AUC 为 0.653。现有测试结果已用于项目复核，仍需跨月验证。</p>'''))
    case=estimate(m,dict(area_m2=65,rooms=2,market='川沙',floor_band='中层',south=1,metro=1,elevator=1))
    offers=table(['个人月租预算','独住一居（整套不超预算）','两人均摊两居（整套不超双倍预算）'],
        [[f'{a} 元',f"{sum((d.rooms==1)&(d.rent<=a))} / 926",f"{sum((d.rooms==2)&(d.rent<=2*a))} / 336"] for a in [1800,2000,2200,2500]])
    pages.append(section(7,'实习预算与应用边界',f'''<p>个人月租上限 2000 元时，独住一居有 3 条符合预算，两人平摊两居有 205 条符合。其中 {int(((d.rooms==2)&(d.rent==4000)).sum())} 条整套恰好报 4000 元，既属于高报价，又符合个人预算。下表按挂牌价计算，水电另计。</p>'''+offers+
        f'''<h3>川沙两居室的三个月预算</h3><p>川沙、两室一厅、65㎡、中层，挂牌同时标注电梯、轨交及含南朝向。模型估计整套约 {case['estimated_monthly_rent']:.0f} 元/月，达到 4000 元的概率为 {case['probability']:.1%}。开发集中同板块同户型有 {case['fit_support']['n']} 条。</p>
        <p>若最后看到的挂牌价为 4000 元/月，就按这个数做预算。假设两人各承担一半，每人每月另付 200 元，按月支付并各交一个月个人租金作可退押金。则每人每月支出 2200 元，三个月共支出 6600 元，首月连同押金需准备 4200 元。押金另列，首月租金不重复计入。</p>
        <h3>这批房源能说明什么</h3><p>数据来自单平台和特定价格搜索档，上限处挂牌集中。结果适用于这一批一居、两居挂牌的预算比较。找房时，还要确认房子是否仍在出租、房东是否接受短租，以及合同中有哪些额外费用。要把这个估价方法用到其他月份，还需要收集不同价位的新挂牌，重新检验误差。</p>
        <h3>复现与资料</h3><p>数据、模型和代码均可从 <a href="https://github.com/WuAnTheShy/pudong-internship-rent-2026">GitHub 项目仓库</a> 下载。README 说明如何重新训练模型。下载交互报告后，可以按挂牌价筛选房源，也可以输入面积和户型估价，再算自己该付多少房租。</p>
        <p class="muted">资料：yuancaoyaoHW，China-rent-skills，固定文件提交 9e2fd77。方法参照课程《回归分析》《其他回归模型》《广义线性回归》和《数据预处理》。OpenAI Codex 辅助编程、核验与撰写。统计量由本地数据计算。</p>'''))
    low,high=pair['conditional_interval']
    other=s['classification'][l2]
    def compare_row(label,metrics):
        return [label,f"{metrics['precision']:.1%}",f"{metrics['recall']:.1%}",f"{metrics['f1']:.3f}",metrics['cm'][0][1],metrics['cm'][1][0]]
    pages.append(section(8,'普通逻辑回归与 L2 对照实验',f'''
        <h3>在相同条件下比较</h3>
        <p>两个模型使用相同的挂牌、变量和分组。普通逻辑回归用极大似然法估计参数。L2 先用训练数据标准化自变量，再对较大的系数施加惩罚。强度取 0.1、1 和 10，按验证 Brier 选出 10 作为对照。</p>
        <h3>概率预测相差多少</h3>
        <p>在 229 条验证挂牌上，普通模型的 Brier 为 {cv[main]['brier']:.4f}，L2 为 {cv[l2]['brier']:.4f}。两者相减为 {pair['main_minus_l2']:.4f}。固定两组预测，以小区或地址为单位，对 {pair['groups']} 个验证组做 {pair['draws']:,} 次配对重抽样，差值的 95% 百分位区间为 {low:.4f} 至 {high:.4f}。</p>
        <p>区间跨过零，验证样本构成变化时，两者的先后顺序可能改变。这个区间只描述已拟合模型在这批验证组上的差异，未计入重新训练或选择强度的不确定性。</p>
        <h3>固定 {m['cutoff']:.0%} 门槛比较两种模型</h3>'''+
        table(['测试集','精确率','召回率','F1','误报','漏报'],[compare_row('普通逻辑回归',cls),compare_row('L2 强度 10',other)])+
        f'''<p>两种模型均识别出 {tp} 条高报价，普通模型少误报 {other['cm'][0][1]-fp} 条。这一差距很小。旧版按验证 Brier 最低选用 L2，本次改为优先解释完整变量的普通模型。后续可在新月份先固定模型与门槛，再评估误报和漏报。</p>
        <h3>如何复核</h3>
        <p>测试预测表中，prob 是普通逻辑回归的概率，prob_l2 是 L2 对照概率。前者决定网页提醒。逐条比较两列与 35% 的大小，再与实际标签 high 核对，即可复算上表。</p>
        <p class="muted">方法参考　<a href="https://www.itl.nist.gov/div898/handbook/prc/section1/prc16.htm">NIST 统计手册 7.1.6 节</a>（异常值标记）与 <a href="https://scikit-learn.org/stable/modules/classification_threshold.html">scikit-learn 分类阈值指南</a>（预测概率与提醒门槛）。</p>'''))
    compact = d.sort_values(['rent', 'source_row'])[['market', 'rooms', 'area_m2', 'rent', 'community']].values.tolist()
    payload = json.dumps(dict(rows=compact, model=m), ensure_ascii=False).replace('<', r'\u003c')
    css = css_path.read_text(encoding='utf-8')
    js = js_path.read_text(encoding='utf-8')
    body = ''.join(pages) + controls(m, d)
    output = REPORT / '研究报告与预算工具.html'
    output.write_text(
        f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{html.escape(TITLE)}</title><style>{css}</style></head>'
        f'<body><main>{body}</main><script type="application/json" id="payload">{payload}</script>'
        f'<script>{js}</script></body></html>',
        encoding='utf-8',
    )
    return output


def print_pdf(source: Path, browser: str | None = None) -> Path:
    """Print the generated HTML report to A4 PDF using headless Edge or Chromium."""
    candidates = [
        browser,
        shutil.which('msedge'),
        shutil.which('google-chrome'),
        shutil.which('chromium'),
        str(Path(os.environ.get('PROGRAMFILES(X86)', 'C:/Program Files (x86)')) / 'Microsoft/Edge/Application/msedge.exe'),
        str(Path(os.environ.get('PROGRAMFILES', 'C:/Program Files')) / 'Microsoft/Edge/Application/msedge.exe'),
        str(Path(os.environ.get('PROGRAMFILES', 'C:/Program Files')) / 'Google/Chrome/Application/chrome.exe'),
    ]
    resolved_browser = next((b for b in candidates if b and Path(b).is_file()), None)
    if not resolved_browser:
        raise RuntimeError('请用 --browser 指定 Chromium 或 Edge，或在 HTML 中选择打印为 PDF。')
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        output = Path(tmp) / 'report.pdf'
        command = [
            resolved_browser, '--headless=new', '--disable-gpu', '--disable-extensions',
            '--disable-background-networking', '--no-first-run', '--no-pdf-header-footer',
            '--user-data-dir=' + str(Path(tmp) / 'profile'),
            '--print-to-pdf=' + str(output),
            source.resolve().as_uri(),
        ]
        try:
            subprocess.run(command, check=True, timeout=90, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise RuntimeError(f'无头浏览器导出 PDF 失败：{exc}') from exc
        # On Windows the launcher can exit while the browser is still writing.
        deadline = time.monotonic() + 30
        target = REPORT / '项目报告.pdf'
        while time.monotonic() < deadline:
            try:
                pdf = output.read_bytes()
            except (FileNotFoundError, PermissionError):
                pdf = b''
            if pdf.rstrip().endswith(b'%%EOF'):
                target.write_bytes(pdf)
                return target
            time.sleep(0.2)
        raise RuntimeError('浏览器未能在规定时间内写完 PDF。')


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='生成交互式 HTML 报告及 A4 PDF 打印版')
    parser.add_argument('--html-only', action='store_true', help='仅生成 HTML，不调用浏览器打印 PDF')
    parser.add_argument('--browser', help='指定 Edge/Chrome/Chromium 可执行文件路径')
    args = parser.parse_args(argv)
    file = build()
    if not args.html_only:
        print_pdf(file, args.browser)
    print(file)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

