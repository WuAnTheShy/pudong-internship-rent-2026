# 上海浦东实习租房报价分析与高租金房源识别

[下载离线系统](https://raw.githubusercontent.com/WuAnTheShy/pudong-internship-rent-2026/main/系统演示.html) · [阅读项目报告](report/项目报告.pdf) · [LaTeX 源码](report/latex/项目报告.tex)

每人每月能拿出 2,000 元付房租，在浦东实习三个月，独住还是与同学分摊？在 2026 年 6 月的挂牌样本里，一居有 3 条符合独住预算，若两人各付一半，两居有 205 条符合预算。若 2,000 元还要覆盖 200 元附加费，两居符合条件的挂牌就只剩 72 条。

## 运行系统

在 GitHub 打开 [系统演示.html](系统演示.html)，点击 **Download raw file**，再用 Edge 或 Chrome 打开保存的文件。也可以下载仓库 ZIP，解压后打开根目录的同名文件。数据、图形和模型已内嵌，可断网使用。

1. 在“预算选房”填写每人月预算和每人每月附加费，按板块、户型和小区筛选。附加费默认为 0 元，填入 200 元即可复现开头的情景。打开挂牌时会带入这笔费用，论文案例默认使用 200 元。取消“只看预算内”可查询所有 1,262 条挂牌，每页最多 12 条。
2. 在“估价与支出”选择“论文案例”。川沙 65 ㎡ 两居的整套估价约 3,693 元，达到 4,000 元的预测概率为 25.4%。若房东实际报 4,000 元，模型没有提醒，但报价已达高报价标准。此时应按挂牌价计算。两人平摊、每人每月另付 200 元、押一付一，首月每人需备 4,200 元。
3. 在“数据分析”切换一居和两居，比较面积与月租的散点分布。下方能按清洗标记回查原始行号、实际板块和分组。
4. 在“模型检验”比较两档概率门槛，查看真实的误报、漏报样本。点击五轮五折比较表可查看每次的均方根误差变化。门槛模拟只在此页生效。

**报价与估价的区别**　挂牌价是原广告中的整套月租，论文案例用假设报价。模型根据房源条件预测月租，估价可能偏高或偏低。系统同时列出同板块、同户型且面积相差不超过 5 ㎡ 的挂牌范围，供核价参考。修改房源条件后，旧报价不再用于预算，系统改按新估价测算。可手填新报价，或点“恢复原房源和报价”。仅修改租期、分摊比例、附加费或押金不会改变整套租金。个人月支出等于整套月租乘个人承担比例，再加每月附加费。系统直接用这笔支出与首页的月预算比较。点击“查看同板块可选挂牌”会把调整后的附加费带回选房页。

**复核清洗记录**　在“数据分析”选择核查项目，再将“前 5 条”切换为“显示全部”。“全部有标记的挂牌”合并显示 506 条记录，每条仅列一次。“全部挂牌”包含 1,262 条原始挂牌。

曹路一条面积为 18 ㎡ 的记录计入留出测试，但低于开发集的 20 ㎡ 下限，系统仅允许按挂牌价核算支出。挂牌数据不能确认当前在租状态、最终成交价或房东是否接受短租。

### 复核论文第七节的预算表

在项目根目录运行 `python code/budget_scenarios.py`，仅需 Python 标准库。[预算情景表](report/tables/budget_scenarios.csv) 按 1,800、2,000、2,200 和 2,500 元四档个人月预算，分别列出每人每月附加费为 0 和 200 元时的结果。按一人独住一居、两人平摊两居计算，整套月租上限等于（个人预算减个人附加费）乘以人数。押金单独计入首月现金需求。

表中 `affordable` 包含恰好用完预算的 `at_limit` 条挂牌，`affordable_pct` 的分母为该户型全部挂牌数。以两人均摊、每人预算 2,000 元为例，205 条中有 51 条整套恰报 4,000 元。每人预留 200 元附加费后，整套租金上限降至 3,600 元，仍有 72 条可选。

## 房源从哪里来

数据取自 yuancaoyaoHW 公开整理的安居客挂牌。1262 条记录均为浦东一室一厅或两室一厅整租，月报价在 1750 至 4500 元之间。一居挂牌的月租中位数为 3500 元，两居为 4000 元。采集时已经按户型、区域和价格筛选，这些数字只描述这批房源。广告没有记录最后的签约价、几人入住或每人付了多少钱。[原始 CSV（固定版本）](https://github.com/yuancaoyaoHW/China-rent-skills/blob/9e2fd77d7e7e9636bd423e843b0e8b1da85ffcb1/anjuke_candidates_clean.csv) · [数据来源、校验值与字段说明](data/来源与字段.md)

## 月租能估多准

我们用面积、户型、板块、楼层和房源标签估算整套月租。花木只有 2 条、王港只有 1 条，保留在查询表中。其余九个板块共有 1259 条挂牌，用于训练、选模型和测试。划分数据时，同一小区或同一地址的挂牌放在同一组，这样可以检验模型遇到新小区时的表现。

现用月租模型为**含面积二次项的多元线性回归**。按课程第 11 章的做法，令 A =（面积 − 50）/ 10，在第 9 章多元线性回归中同时放入 A 和 A²，用普通最小二乘法估计。普通逻辑回归沿用原来的 16 个解释变量和 35% 提醒门槛。

| 月租方案 | 25 次验证的平均 RMSE | 留出 MAE | 留出 RMSE | 留出 R² |
| --- | ---: | ---: | ---: | ---: |
| [原扩展线性回归](models/linear_baseline.json) | 589.65 | 474.74 | 558.38 | 0.339 |
| [面积二次项模型](models/model.json) | 534.93 | 432.58 | 526.70 | 0.411 |

误差单位为元/月。五轮五折分组交叉验证共进行 25 次比较，其中 24 次加入面积二次项后 RMSE 下降，故选用它估价。在同一批 67 个留出组的 266 条挂牌上，平均绝对误差下降 42.17 元（按未舍入数值计算），约 8.9%。这些数据在此前的模型复核中已经看过，还需要用新月份检验。

控制其他特征时，面积部分的估计为 261.61 A − 51.12 A²。40 到 50 平方米的预测增量约 313 元，60 到 70 平方米约 108 元。曲线在约 75.6 平方米后回落，可能与样本报价上限有关。网页会提示使用实际报价，命令行返回 `above_turning_point`。

## 为什么改用普通逻辑回归

本版用**完整变量普通逻辑回归**估算整套月租达到 4000 元的概率。4000 元来自训练集月租的第 75 百分位。模型同时考虑面积、户型、实际板块、楼层及电梯、轨交、含南向标签。网页和命令行都读取同一组无正则化的系数，概率达到 **35%** 就提醒。已有实际报价时，直接按报价判断个人支出。

旧版按验证集 Brier 分数最低选用 L2 强度 10。复核后，考虑到验证误差改善有限、普通模型便于解释且不需要选惩罚强度，改用普通逻辑回归。L2 强度 0.1、1 和 10 均保留为对照实验。训练程序固定主模型，只在对照组内按验证 Brier 选择 L2 强度。

| 同一组解释变量 | 验证 Brier ↓ | 测试 Brier ↓ | 测试 AUC | 精确率 | 召回率 | F1 | 误报 / 漏报 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 普通逻辑回归（现用） | 0.2428 | 0.1838 | 0.8237 | 70.9% | 73.6% | 0.722 | 32 / 28 |
| L2 强度 10（对照） | 0.2413 | 0.1845 | 0.8239 | 70.3% | 73.6% | 0.719 | 33 / 28 |

表中两种模型均按 35% 门槛计算测试分类指标。Brier 衡量预测概率与 0/1 标签之间的平均平方误差。普通模型减去 L2 对照的验证 Brier 差值为 0.00157。固定模型，对 67 个验证组配对重抽样 10000 次，差值的 95% 百分位区间为 −0.0021 至 0.0051。区间包含零，且未计入重新拟合或选择强度带来的不确定性。两种模型在测试集只相差一次误报，无法据此断言哪种模型在其他月份更好。

## 普通逻辑回归的提醒门槛

在 229 条验证挂牌上，从 10% 到 90% 每隔 5 个百分点比较一次。按验证 F1 最高选择会得到 15%。为兼顾误报和漏报，现用方案取各门槛下精确率与召回率中较低的一项，选这一项最高的门槛。同分时先比较 F1，再选更接近 50% 的门槛。重新计算后仍选出 35%，验证精确率为 51.4%，召回率为 56.6%。[各候选门槛的验证指标](models/selection.json)

| 同一普通模型 | 测试精确率 | 测试召回率 | F1 | 命中 | 误报 | 漏报 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| F1 优先 15% | 46.8% | 98.1% | 0.634 | 104 | 118 | 2 |
| 现用 35% | 70.9% | 73.6% | 0.722 | 78 | 32 | 28 |

在 266 条测试挂牌中，35% 门槛下共提醒 110 次，其中 78 条确实达到 4000 元。与 15% 相比，少了 **86 条误报**，多漏掉 **26 条高报价**。两档门槛下的概率排序相同，测试 AUC 都是 0.8237。以上两行均用普通逻辑回归重新计算。项目调整时已经查看过这批测试结果，后续需要固定模型和提醒规则，用新月份的挂牌再检验。[逐条预测与提醒结果](report/tables/test_predictions.csv)

## 数据、代码和结果

| 想查看的内容 | 文件 |
| --- | --- |
| 原始挂牌、清洗后的数据 | [原始文件与上游说明](data/raw) · [清洗后的逐条挂牌](data/processed/listings.csv) |
| 清洗、分组与模型训练 | [清洗代码](code/prepare.py) · [训练代码](code/train.py) |
| 模型选择、系数与阈值 | [验证集结果](models/selection.json) · [最终模型](models/model.json) · [基础与 L2 对照模型](models/comparisons.json) |
| 估价与预算计算 | [Python 估价入口](code/common.py) · [网页预算计算](code/application.js) |
| 测试误差、图表和报告 | [逐条测试结果](report/tables/test_predictions.csv) · [评价指标](report/tables/evaluation.json) · [图表](report/figures) · [网页生成代码](code/build_demo.py) · [论文源码](report/latex/项目报告.tex) · [正式论文](report/项目报告.pdf) |

## 在本机复现

主模型写入 `models/model.json`，原扩展线性基准单独保存。报告表格中 `pred` 与 `pred_linear` 是同一条挂牌的二次项估价与原线性估价。`code/build_report.py` 只更新论文图表，保留现有的正式论文。

在项目根目录打开 PowerShell。以下命令使用 Python 3.12。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe code/train.py
.\.venv\Scripts\python.exe code/build_report.py
.\.venv\Scripts\python.exe code/run_analysis.py
.\.venv\Scripts\python.exe code/build_demo.py
.\.venv\Scripts\python.exe code/verify.py
```

只更新离线系统时，使用已有的模型与结果表运行 `python code/build_demo.py` 即可，生成脚本只需 Python 标准库。原始 CSV 已包含在项目中，训练前会核对 SHA-256。装有 Playwright 时，可设置 `PUDONG_BROWSER` 为浏览器路径，运行 `node code/verify_demo.cjs` 验证网页操作。

只想试一次估价，用系统 Python 就可以运行下面的例子。川沙一套 65 平方米的中层两居，广告标注朝南、电梯和轨交，模型估计整套月租约 3693 元，高报价概率约为 25.4%，未触发 35% 提醒门槛。

```powershell
py -3 code/common.py --market 川沙 --rooms 2 --area 65 --floor 中层 --south 1 --elevator 1 --metro 1
```

## 建模诊断与分组验证

[建模图表](report/figures/modeling) · [SVG 矢量图](report/figures/modeling/svg) · [全部结果表](report/tables) · [复现脚本](code/run_analysis.py)

安装上面的 Python 依赖后，在项目根目录用同一环境运行以下命令。输入为仓库已有的清洗数据、模型与预测表。脚本只生成补充表格和图形。分析结果更新后，运行 `python code/build_demo.py` 重新生成离线系统。只需重绘图表时，运行 `python code/model_figures.py`。绘图需要中文字体，例如 Microsoft YaHei 或 Noto Sans CJK SC。

```sh
python code/run_analysis.py
python code/verify_analysis.py
```

如需重新编译正式论文，先核对 `report/latex/项目报告.tex` 中的文字和表格与当前结果是否一致。安装 Tectonic 和所需中文字体后，在项目根目录运行以下命令，直接输出到 `report/项目报告.pdf`。

```powershell
Push-Location report/latex
try { tectonic --outdir .. 项目报告.tex } finally { Pop-Location }
```

| 内容 | 数据和检验 | 图形 |
| --- | --- | --- |
| 线性回归诊断 | [系数](report/tables/regression_summary.csv) · [整体检验、BP、JB](report/tables/ols_diagnostics.json) · [VIF](report/tables/vif.csv) · [逐条影响](report/tables/ols_influence.csv) | [VIF](report/figures/modeling/vif.png) · [Q–Q](report/figures/modeling/qq.png) · [Cook 距离](report/figures/modeling/cook_distance.png) |
| 分组交叉验证 | [汇总](report/tables/cv_summary.csv) · [逐折](report/tables/cross_validation.csv) · [逐轮](report/tables/cv_repeats.csv) · [逐条折外预测](report/tables/cv_predictions.csv) | [箱线图](report/figures/modeling/cross_validation.png) |
| 逻辑回归 | [联合与似然比检验](report/tables/logistic_diagnostics.json) · [优势比](report/tables/logistic_summary.csv) · [平均边际效应](report/tables/logistic_margins.csv) | [系数森林图](report/figures/modeling/coefficients.png) · [混淆矩阵](report/figures/modeling/confusion.png) · [PR 曲线](report/figures/modeling/precision_recall.png) |
| 回归模型对比 | [汇总](report/tables/model_comparison.csv) · [逐折及参数](report/tables/model_folds.csv) · [正则化系数](report/tables/regularized_coefficients.csv) · [面积二次项检验](report/tables/quadratic_test.json) | [六种模型](report/figures/modeling/model_comparison.png) |
| 敏感性和误差 | [筛选方案](report/tables/sensitivity.csv) · [逐折结果](report/tables/sensitivity_folds.csv) · [17 档门槛](report/tables/threshold_sensitivity.csv) · [分组误差](report/tables/group_errors.csv) | [门槛变化](report/figures/modeling/thresholds.png) · [分板块误差](report/figures/modeling/market_errors.png) |

**结果口径**

- 推断使用开发集 993 条挂牌，标准误按 267 个小区或地址组聚类。整体显著性以 Wald F 检验为主。BP、JB 和似然比检验的常规 p 值未调整组内相关。OLS 残差为实际减估计，预测偏差为估计减实际。
- 优势比衡量高报价发生优势的倍数。平均边际效应以百分点计，面积按每 10 ㎡ 的局部斜率计算，类别按相对参照组的平均概率差计算。区间使用聚类稳健协方差和 Delta 方法。结果反映条件关联，未作多重检验校正。
- 交叉验证保留现有 4000 元定义和 35% 提醒门槛。五轮分别使用随机种子 2026 至 2030。每轮把 267 个小区或地址组重新分成五份，轮流用四份训练、一份验证。每轮比较 5 次，模型对比表对 25 次结果等权平均。每轮合并全部折外预测再算指标，五轮平均 MAE 为 438.8 元/月，AUC 为 0.653。各轮共享数据，标准差描述划分波动。现有决策已参考过验证和测试表现，这些结果不能替代新月份验证。
- Ridge 与 Lasso 在每个外层训练折内部再按组分五折，逐折标准化，按平均 RMSE 选惩罚强度。系数表另用完整开发集分组调参并拟合，换回原编码尺度。加入面积二次项后，25 次比较中有 24 次 RMSE 下降，平均降低 54.7 元/月。它已用于网页和命令行估价，超出样本面积范围时不宜外推。
- 样本敏感性分析只改变各折的拟合记录，验证行保持一致。沿用原有面积与相似挂牌标记，相似留一按原始行号取第一条。去掉 4500 元挂牌只能说明上限处样本的影响，不能还原更高价房源。分组误差和分类表现图取自原测试集 266 条挂牌，按实际报价分层的偏差仅描述相应价档。
