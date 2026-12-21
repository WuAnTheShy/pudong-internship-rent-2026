# 上海浦东实习租房报价分析与高租金房源识别

每月拿出 2000 元付房租，在浦东实习，自己租一居和找室友平摊两居，各有多少选择？在这批 2026 年 6 月的挂牌里，926 条一居中只有 3 条月租不超过 2000 元。336 条两居中有 205 条月租不超过 4000 元，两人平摊后，每人都能控制在 2000 元以内。这里按整套挂牌价算账，水电另计。

[阅读项目报告（PDF）](report/项目报告.pdf) · [下载离线报告与预算工具（HTML）](report/研究报告与预算工具.html)

把 HTML 文件下载到本地，用浏览器打开，点“查看房源与预算”。可以按板块、户型和预算查当时的挂牌，也可以输入一套房的条件估算月租，再按自己和室友约定的比例计算每月支出、押金和首月要准备的钱。

## 房源从哪里来

数据取自 yuancaoyaoHW 公开整理的安居客挂牌。1262 条记录均为浦东一室一厅或两室一厅整租，月报价在 1750 至 4500 元之间。一居挂牌的月租中位数为 3500 元，两居为 4000 元。采集时已经按户型、区域和价格筛选，这些数字只描述这批房源。广告没有记录最后的签约价、几人入住或每人付了多少钱。[原始 CSV（固定版本）](https://github.com/yuancaoyaoHW/China-rent-skills/blob/9e2fd77d7e7e9636bd423e843b0e8b1da85ffcb1/anjuke_candidates_clean.csv) · [数据来源、校验值与字段说明](data/来源与字段.md)

## 月租能估多准

我们用面积、户型、板块、楼层和房源标签估算整套月租。花木只有 2 条、王港只有 1 条，保留在查询表中。其余九个板块共有 1259 条挂牌，用于训练、选模型和测试。划分数据时，同一小区或同一地址的挂牌放在同一组，这样可以检验模型遇到新小区时的表现。

- **估算月租。** 留出的 266 条测试挂牌来自 67 个小区或地址组。这些组都没有参与训练或选模型。模型估价与挂牌月租平均相差约 **475 元/月**（平均绝对误差 MAE 为 474.74 元/月，R² 为 0.339）。个别房源的误差可能大得多。
- **识别高报价。** 训练集月租的第 75 百分位是 4000 元，因此把整套月租达到 4000 元的挂牌记为高报价。分类模型的测试 AUC 为 0.824。在验证集选定的概率阈值 0.15 下，测试中 106 条高报价全部被识别，同时也有 128 条低于 4000 元的挂牌被误报。已经看到挂牌金额时，直接用它算预算最合适。

## 数据、代码和结果

| 想查看的内容 | 文件 |
| --- | --- |
| 原始挂牌、清洗后的数据 | [原始文件与上游说明](data/raw) · [清洗后的逐条挂牌](data/processed/listings.csv) |
| 清洗、分组与模型训练 | [清洗代码](code/prepare.py) · [训练代码](code/train.py) |
| 模型选择、系数与阈值 | [验证集结果](models/selection.json) · [最终模型](models/model.json) |
| 估价与预算计算 | [Python 估价入口](code/common.py) · [网页预算计算](code/application.js) |
| 测试误差、图表和报告 | [逐条测试结果](report/tables/test_predictions.csv) · [评价指标](report/tables/evaluation.json) · [图表](report/figures) · [报告生成代码](code/build_report.py) |

## 在本机复现

在项目根目录打开 PowerShell。以下命令使用 Python 3.12。生成 PDF 还需要 Edge 或 Chromium 以及中文字体。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe code/train.py
.\.venv\Scripts\python.exe code/build_report.py
.\.venv\Scripts\python.exe code/verify.py
```

原始 CSV 已包含在项目中，训练前会核对 SHA-256。需要指定浏览器时，在报告生成命令后加上 `--browser "浏览器完整路径"`。只生成 HTML 可加 `--html-only`。另外，装有 Playwright 时，可设置 `PUDONG_BROWSER` 为浏览器路径，运行 `node code/browser_check.cjs` 验证网页操作。

只想试一次估价，用系统 Python 就可以运行下面的例子。川沙一套 65 平方米的中层两居，广告标注朝南、电梯和轨交，模型估计整套月租约 3659 元。

```powershell
py -3 code/common.py --market 川沙 --rooms 2 --area 65 --floor 中层 --south 1 --elevator 1 --metro 1
```

本项目使用 OpenAI Codex 辅助编程、核验和文字整理。
