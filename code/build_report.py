"""Build the self-contained interactive report and its A4 print edition."""
import argparse
import base64
import html
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

import numpy as np
import pandas as pd
from common import AREAS, BANDS, ROOT, budget, estimate
from figures import draw

REPORT = ROOT/'report'
CODE = ROOT/'code'
SOURCE = 'https://github.com/yuancaoyaoHW/China-rent-skills/blob/9e2fd77d7e7e9636bd423e843b0e8b1da85ffcb1/anjuke_candidates_clean.csv'
UPSTREAM = 'https://github.com/yuancaoyaoHW/China-rent-skills#样本数据说明'
TITLE = '上海浦东实习租房报价分析与高租金房源识别'
SUBTITLE = '基于一居、两居整租数据'


def table(headers, rows):
    def row(values, tag):
        return '<tr>'+''.join(f'<{tag}>{html.escape(str(v))}</{tag}>' for v in values)+'</tr>'
    return '<div class="scroll"><table><thead>'+row(headers,'th')+'</thead><tbody>'+''.join(row(r,'td') for r in rows)+'</tbody></table></div>'


def picture(name, text):
    encoded = base64.b64encode((REPORT/'figures'/(name+'.png')).read_bytes()).decode()
    return f'<figure><img alt="{text}" src="data:image/png;base64,{encoded}"><figcaption>{text}</figcaption></figure>'


def section(i, title, body):
    return f'<article class="sheet"><header>统计分析与建模　／　上海浦东整租研究</header><h2>{title}</h2>{body}<footer>2026 年 6 月挂牌快照　 ·　整套月租（人民币元）　 ·　{i} / 7</footer></article>'


def options(items):
    return ''.join(f'<option>{html.escape(x)}</option>' for x in items)


def controls(model, d):
    min_a,max_a=model['area_range']
    markets=options(AREAS)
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
    <h3>按房源条件估算月租</h3><p>覆盖九个主要挂牌板块。勾选房源页面明确展示的标签。</p>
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


def build():
    d=pd.read_csv(ROOT/'data/processed/listings.csv')
    s=json.loads((REPORT/'tables/evaluation.json').read_text(encoding='utf-8'))
    m=json.loads((ROOT/'models/model.json').read_text(encoding='utf-8'))
    test=pd.read_csv(REPORT/'tables/test_predictions.csv')
    draw(d,test)
    reg=s['regression'][m['ols']['name']]
    cls=s['classification'][m['logit']['name']]
    tn,fp=cls['cm'][0]; fn,tp=cls['cm'][1]
    q=s['sample']; v=s['selection']
    pages=[]
    pages.append(f'''<article class="sheet"><header>统计分析与建模　／　2026 年期末项目</header>
    <h1>{TITLE}</h1><p class="lead">{SUBTITLE}</p>
    <h3>研究问题</h3><p class="lead">在浦东找实习住处时，知道板块、户型和面积，能把整套月租估得多准？我们用同一批挂牌估算租金，并判断哪些房源的月报价可能达到 4000 元。</p>
    <div class="metric"><div><strong>{len(d):,}</strong>整租挂牌记录</div><div><strong>{int(d.rent.median()):,} 元</strong>样本整套月租中位数</div><div><strong>{reg['mae']:.0f} 元</strong>测试房源平均估价误差</div></div>
    <h3>主要发现</h3><p>一居挂牌月租中位数为 3500 元，两居为 4000 元。以月租 4000 元的两居室为例，两人若平摊租金，每人每月需准备 2000 元，水电等费用另算。</p>
    <p>我们留出 266 条挂牌检验模型在其他小区的表现。模型估价与挂牌月租平均相差 {reg['mae']:.0f} 元。按 {m['cutoff']:.0%} 的概率门槛提醒时，{tp+fn} 条高报价中找出了 {tp} 条，漏掉 {fn} 条；另外有 {fp} 条普通报价也触发了提醒。</p>
    <h3>数据范围</h3><p>据数据整理者说明，这批安居客挂牌采集于 2026 年 6 月，整套报价在 1750—4500 元/月之间。挂牌只记录了房东或中介的要价。最终签约金额、租客身份和居住时长都无法从中确定。</p>
    <p>挂牌数据由 yuancaoyaoHW 整理，见 China-rent-skills 的 <a href="{SOURCE}">固定版本 CSV</a>，采集时间见<a href="{UPSTREAM}">原仓库说明</a>。</p>
    <p class="screen"><a class="button" href="#workbench">查看房源与预算</a></p><footer>研究摘要　 ·　1 / 7</footer></article>''')
    bymarket=d.groupby('market').rent.agg(['size','median']).sort_values('size',ascending=False)
    market_rows=[[k,int(a['size']),int(a['median'])] for k,a in bymarket.iterrows()]
    market_table=table(['实际板块','条数','月租中位数','实际板块','条数','月租中位数'],
                       [market_rows[i]+(market_rows[i+6] if i+6<len(market_rows) else ['—']*3) for i in range(6)])
    pages.append(section(2,'挂牌分布与样本选择',picture('market','图 1　左图按各户型分别计算比例，右图展示九个主要板块的中位数与四分位区间，隐藏离群点仅用于显示。')+
        f'''<p>一居共 926 条，面积中位数 48.1㎡。两居共 336 条，面积中位数 60㎡。全样本中有 {int((d.rent==4500).sum())} 条恰好报到 4500 元，这是样本中的最高价。采集时对一居和两居设置了不同的搜索价档，两个户型的面积和地段也有差异，因此不能把 500 元的差额全部归因于多一间卧室。</p>'''+market_table+
        '<p>采集时搜索了 9 个板块，按房源地址归类后，实际覆盖了 11 个。花木 2 条、王港 1 条保留供描述和查询。回归和分类聚焦其余九个主要板块，避免用一两条记录估计一个板块的价格差。</p>'))
    splits=table(['集合','挂牌数','小区或地址组数','高报价占比'],
                 [[k,x['n'],x['groups'],f"{x['high']:.1%}"] for k,x in s['splits'].items()])
    pages.append(section(3,'清洗、分组与标签定义',f'''<p>逐条核对原始广告后，1262 条记录都位于浦东，标注为整租。房源链接各不相同，户型、面积和月租都能与原文对应。<b>{q['core']} 条进入建模，3 条仅作描述。</b>清洗表保留原始行号，可回查每条记录。</p>'''+
        table(['问题','核查结果与处理'],[
          ['小区名混入宣传文字',f"{q['name_fixed']} 条统一去掉“7日内实拍验真”前缀。按规范化小区名或相同地址连接成组。"],
          ['搜索板块和实际板块',f"{q['market_mismatch']} 条不一致。采用挂牌的实际板块训练，保留搜索入口，方便回查。"],
          ['楼层及标签',f"{q['floor_unknown']} 条未明确高、中、低楼层，独立标记“未标”。2 条总楼层缺失，总楼层只用于核对记录。电梯及轨交变量表示广告是否标注。"],
          ['相似挂牌',f"{q['similar']} 条与其他广告属于同组，且户型、面积、月租和楼层记录相同。缺少室号，无法确认是否为同一套房，因此保留各条挂牌，并将同组房源放入同一数据集。"],
          ['防止价格信息泄漏','剔除报价衍生量、来源筛选网址、广告原文、平台评分与人工优先级。']])+splits+
        f'''<p>以小区或地址为单位随机分组，同一组的挂牌放在一起。先留出 20% 的组做最终测试，再从剩余组中取 25% 用于比较模型。训练集月租第 75 百分位为 <b>{m['threshold']:,.0f} 元</b>，达到此价即标记为高报价。许多房源恰好报到这个价，所以训练集中有 {s['splits']['训练']['high']:.1%} 达到高报价标准。</p>'''))
    rv=v['regression_validation']
    rt=s['regression']
    rows=[[k, '—' if k not in rv else f"{rv[k]['rmse']:.1f}",f"{x['mae']:.1f}",f"{x['rmse']:.1f}",f"{x['r2']:.3f}"] for k,x in rt.items()]
    worst=s['worst']
    pages.append(section(4,'整套月租估计与误差', '''<p>我们用普通最小二乘法估计整套月租。基础模型只用面积和户型，扩展模型加入板块、设施标签和楼层，交互模型再允许面积对一居和两居的影响有所不同。比较验证集的均方根误差（RMSE）后，选用误差最低的扩展模型，用训练集和验证集合计 993 条挂牌重新拟合。</p>'''+
        table(['方案','验证 RMSE','测试 MAE','测试 RMSE','测试 R²'],rows)+picture('errors','图 2　虚线分别表示估计等于挂牌价和估计误差为零。高价端仍有明显低估。')+
        f'''<p>平均绝对误差（MAE）把每套房估高或估低的金额取绝对值，再求平均。与按户型直接取月租中位数相比，扩展模型的平均绝对误差降低了 {1-reg['mae']/rt['开发集分户型中位数']['mae']:.1%}。测试集中一居 MAE 为 {s['by_rooms']['1']['mae']:.0f} 元，两居为 {s['by_rooms']['2']['mae']:.0f} 元。交互模型在测试集略优，最终方案仍依验证结果确定。</p>
        <p>最大绝对误差出现在{worst['market']}的{worst['community']}，挂牌 {worst['rent']} 元，模型估计 {worst['pred']:.0f} 元。装修、实际维护和附加收费等字段不足，单条挂牌应结合实际合同条件核实。</p>'''))
    cv=v['classification_validation']
    crows=[[k,f"{x['brier']:.4f}",f"{x['auc']:.3f}"] for k,x in cv.items()]
    comparison=s['cutoff_comparison']
    cutrows=[[name,f"{x['cutoff']:.0%}",f"{x['precision']:.1%}",f"{x['recall']:.1%}",f"{x['f1']:.3f}",
              x['cm'][0][1],x['cm'][1][0]] for name,x in comparison.items()]
    validation=next(x for x in v['cutoff_validation'] if x['cutoff']==m['cutoff'])
    pages.append(section(5,'高报价识别与误报成本',f'''<p>用逻辑回归估计整套月租达到 {m['threshold']:,.0f} 元的概率。除了普通逻辑回归，还比较了三种 L2 正则化强度。验证时用 Brier 分数衡量预测概率与实际结果的差距，分数越低越好。</p>'''+
        table(['方案','验证 Brier（越低越好）','验证 AUC'],crows)+picture('classification','图 3　独立测试的排序与概率校准。校准以 0.2 宽度分箱，样本少的分箱波动较大。')+
        f'''<p>在 229 条验证挂牌上，从 10% 到 90% 每隔 5 个百分点试一个提醒门槛。原方案选 F1 最高者。为减少误报，现改选精确率和召回率中较低一项最高的门槛，同分时优先选 F1 较高者。选得 {m['cutoff']:.0%}，验证精确率 {validation['precision']:.1%}、召回率 {validation['recall']:.1%}。</p>'''+
        table(['同批测试','门槛','精确率','召回率','F1','误报','漏报'],cutrows)+
        f'''<p>两种门槛使用同一组概率，测试 AUC 均为 {cls['auc']:.3f}。新门槛下，{tp+fp} 次提醒中有 {tp} 条确实为高报价。测试 Brier 为 {cls['brier']:.3f}，普通扩展逻辑回归为 {s['classification']['扩展普通逻辑回归']['brier']:.3f}。这次调整源于原方案的误报，表中复用了同一批测试挂牌，实际效果仍需用新月份数据检验。</p>'''))
    co=dict(zip(m['ols']['fields'],zip(m['ols']['coef'],m['ols']['ci'])))
    cr=[[k,f'{co[k][0]:+.0f}',f'[{co[k][1][0]:+.0f}, {co[k][1][1]:+.0f}]'] for k in ['面积每10㎡','两室','板块_川沙','电梯标签','轨交标签','楼层_未标']]
    ci=s['bootstrap']
    logit_slopes=dict(zip(m['logit']['fields'],m['logit']['coef']))
    odds_ratio=np.exp(logit_slopes['两室'])
    pages.append(section(6,'哪些属性与报价相关', '''<p>扩展模型用“面积减 50 再除以 10”表示面积，用一居、金桥和中层作为参照。每一行的差额均以其他模型条件相同为前提。95% 区间按小区／地址组计算聚类稳健标准误。</p>'''+
        table(['回归项','估计差额（元/月）','95% 区间（元/月）'],cr)+
        f'''<p>控制户型、挂牌板块、楼层和标签后，整套面积每增加 10㎡，模型平均估计增加 {co['面积每10㎡'][0]:.0f} 元。面积相同且其余输入相同的两居相对一居约高 {co['两室'][0]:.0f} 元。固定其他属性时，川沙相对金桥约低 {abs(co['板块_川沙'][0]):.0f} 元。</p>
        <p>表中，标注有电梯的房源估价反而较低。预算筛选会改变进入样本的房源组合，标签缺失还可能反映发布习惯。因此该差额适合描述此批挂牌中的关联，不能推导安装电梯后的租金变化。轨交标签的区间跨过零，数据也没有可靠的步行距离或到单位的通勤时长。</p>
        <p>逻辑回归中，两居相对一居的高报价优势比约为 {odds_ratio:.2f}。保持其余输入相同，高报价概率 p 对应的优势 p/(1−p) 按此倍数变化。概率本身的增幅取决于起始概率。这里报告的是正则化拟合后的条件关联。</p>
        <h3>不确定性</h3><p>固定模型，对 67 个测试组有放回抽样 500 次。MAE 的 95% 百分位区间为 {ci['mae'][0]:.0f}—{ci['mae'][1]:.0f} 元，AUC 为 {ci['auc'][0]:.3f}—{ci['auc'][1]:.3f}。此范围反映测试小区构成的变化。单套房的可能误差、模型选择及未来市场变化需要另行评估。</p>
        <p>验证集扩展回归 R² 仅 {rv['扩展线性回归']['r2']:.3f}，与测试表现存在差距。本次只做了一次分组划分。要判断结果是否稳定，可以换几组小区重复验证，再用另一个月份的挂牌检验预测效果。</p>'''))
    case=estimate(m,dict(area_m2=65,rooms=2,market='川沙',floor_band='中层',south=1,metro=1,elevator=1))
    offers=table(['个人月租预算','独居一居（整套不超预算）','两人均摊两居（整套不超双倍预算）'],
        [[f'{a} 元',f"{sum((d.rooms==1)&(d.rent<=a))} / 926",f"{sum((d.rooms==2)&(d.rent<=2*a))} / 336"] for a in [1800,2000,2200,2500]])
    pages.append(section(7,'实习预算与应用边界',f'''<p>如果个人月租预算是 2000 元，一个人租一居，926 条挂牌里有 3 条符合预算。若与室友平摊两居，整套预算就是 4000 元，336 条里有 205 条符合。下表按挂牌价计算，水电等费用另计。</p>'''+offers+
        f'''<h3>川沙两居室的三个月预算</h3><p>川沙、两室一厅、65㎡、中层，挂牌同时标注电梯、轨交及含南朝向。模型估计整套约 {case['estimated_monthly_rent']:.0f} 元/月，达到 4000 元的概率为 {case['probability']:.1%}。开发集中同板块同户型有 {case['fit_support']['n']} 条。</p>
        <p>若最后看到的挂牌价为 4000 元/月，就按这个数做预算。假设两人各承担一半，每人每月另付 200 元，按月支付并各交一个月个人租金作可退押金。则每人每月支出 2200 元，三个月共支出 6600 元，首月连同押金需准备 4200 元。押金另列，首月租金不重复计入。</p>
        <h3>这批房源能说明什么</h3><p>数据来自单平台和特定价格搜索档，上限处挂牌集中。结果适用于这一批一居、两居挂牌的预算比较。找房时，还要确认房子是否仍在出租、房东是否接受短租，以及合同中有哪些额外费用。要把这个估价方法用到其他月份，还需要收集不同价位的新挂牌，重新检验误差。</p>
        <h3>复现与资料</h3><p>数据、模型和代码均可从 <a href="https://github.com/WuAnTheShy/pudong-internship-rent-2026">GitHub 项目仓库</a> 下载。README 说明如何重新训练模型。下载交互报告后，可以按挂牌价筛选房源，也可以输入面积和户型估价，再算自己该付多少房租。</p>
        <p class="muted">资料：yuancaoyaoHW，China-rent-skills，固定文件提交 9e2fd77。方法参照课程《回归分析》《广义线性回归》和《数据预处理》。OpenAI Codex 辅助编程、核验与撰写。统计量由本地数据计算。</p>'''))
    compact=d.sort_values(['rent','source_row'])[['market','rooms','area_m2','rent','community']].values.tolist()
    payload=json.dumps(dict(rows=compact,model=m),ensure_ascii=False).replace('<',r'\u003c')
    css=(CODE/'style.css').read_text(encoding='utf-8')
    js=(CODE/'application.js').read_text(encoding='utf-8')
    body=''.join(pages)+controls(m,d)
    output=REPORT/'研究报告与预算工具.html'
    output.write_text(f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{TITLE}</title><style>{css}</style></head><body><main>{body}</main><script type="application/json" id="payload">{payload}</script><script>{js}</script></body></html>',encoding='utf-8')
    return output


def print_pdf(source, browser=None):
    options=[browser,shutil.which('msedge'),shutil.which('google-chrome'),shutil.which('chromium'),
             str(Path(os.environ.get('PROGRAMFILES(X86)','C:/Program Files (x86)'))/'Microsoft/Edge/Application/msedge.exe')]
    browser=next((b for b in options if b and Path(b).is_file()),None)
    if not browser:
        raise RuntimeError('请用 --browser 指定 Chromium 或 Edge，或在 HTML 中选择打印为 PDF。')
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        output=Path(tmp)/'report.pdf'
        command=[browser,'--headless=new','--disable-gpu','--disable-extensions','--disable-background-networking',
                 '--no-first-run','--no-pdf-header-footer','--user-data-dir='+str(Path(tmp)/'profile'),
                 '--print-to-pdf='+str(output),source.as_uri()]
        subprocess.run(command,check=True,timeout=90,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        # On Windows the launcher can exit while the browser is still writing.
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                pdf = output.read_bytes()
            except (FileNotFoundError, PermissionError):
                pdf = b''
            if pdf.rstrip().endswith(b'%%EOF'):
                (REPORT/'项目报告.pdf').write_bytes(pdf)
                return
            time.sleep(0.2)
        raise RuntimeError('浏览器未能在规定时间内写完 PDF。')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--html-only',action='store_true')
    parser.add_argument('--browser')
    args=parser.parse_args()
    file=build()
    if not args.html_only:
        print_pdf(file,args.browser)
    print(file)

