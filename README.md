# 电商用户行为分析与 RFM / 留存可视化看板

《大数据应用综合实习 II》课程实践项目。围绕**电商用户行为分析**这一业务场景，完成从真实公开数据集获取、清洗、指标建模到交互式可视化看板的完整闭环，单点突破方向为 **「业务深 + 技术落地」**，同时兼顾「数据量大 + 处理有效」。

## 一、项目简介

- **业务问题**：电商平台如何从海量用户行为日志中识别高价值客户、定位转化流失环节、评估用户留存与复购，从而支撑精细化运营决策？
- **数据来源**：Kaggle 公开数据集 [eCommerce behavior data from multi category store](https://www.kaggle.com/datasets/mkechinov/ecommerce-behavior-data-from-multi-category-store)（作者 Michael Kechinov / REES46 Marketing Platform，CC BY 4.0），取其中 `2019-Oct.csv`（真实电商 2019 年 10 月全月行为日志，约 4,240 万行）按固定步长系统抽样 **50 万条**。
- **核心技术**：Python + Pandas + NumPy + Plotly + Streamlit，纯 Python 栈，无数据库、无前端构建、无 Docker 依赖。
- **可复现性**：抽样后的 50 万条数据已随项目附带（`data/user_behavior.csv`），按固定步长从原始数据确定性抽取；任何人运行得到的指标与报告完全一致，杜绝"报告与代码不一致"。

## 二、功能清单

| 模块 | 内容 |
|---|---|
| ① 整体概览 | 顶部 3 张**自动生成的业务洞察卡**（高价值客户贡献、转化流失最大环节、留存与复购，随筛选联动）；GMV、订单数、UV、客单价、购买转化率、人均行为数 6 项 KPI；每日 GMV 与活跃用户双轴趋势 |
| ② 转化漏斗 | 用户级漏斗（浏览 → 加购 → 购买；按数据实际存在的环节动态展示），含环节转化率与业务观察 |
| ③ RFM 用户分群 | R/F/M 分位数打 1~5 分，映射**客户价值八分群**，附分群策略建议与用户明细 |
| ④ 留存分析 | 次日 / 7 日 / 30 日活跃留存率（按成熟队列计算）+ 月度购买留存热力矩阵 |
| ⑤ 品类与时段 | 品类 GMV / 客单价 / 转化率对比、24 小时行为与转化、复购率分析；**品牌与热销商品 GMV Top 10 排行**（品牌条形图 + 商品明细表） |
| ⑥ 数据说明与导出 | 数据清洗质量报告；**指标口径与计算方法说明**（数据来源、清洗规则、KPI/漏斗/RFM/留存/复购口径，供报告核对）；8 项分析结果一键导出 CSV，以及**一键导出 Excel 多 Sheet 汇总报告**（10 个 Sheet） |

**交互筛选**：侧边栏支持按**商品品类**与**时间范围**交互筛选，所有指标实时联动重算；提供「重置筛选」一键恢复全量，兼容只选单日（仅统计该日），筛选生效时顶部显示联动提示，空结果时给出友好提示。

**界面设计**：统一浅色主题与配色，顶部渐变 Banner、页脚数据来源说明，KPI 指标卡与洞察卡采用卡片化样式，所有图表字体、背景与配色风格一致。

## 三、部署与运行（老师快速检查）

### 方式 A：Windows 双击一键启动（最简单）
1. 安装 Python 3.9+（勾选 Add Python to PATH）。
2. 双击项目根目录的 `run.bat`。
3. 脚本会自动安装依赖并启动看板，浏览器自动打开 `http://localhost:8501`。
4. 按 `Ctrl+C` 停止服务。

### 方式 B：命令行启动
```bash
cd ecommerce-behavior-analysis
pip install -r requirements.txt
streamlit run app.py
```
浏览器访问 `http://localhost:8501`。

> **首次运行说明**：抽样后的真实数据 `data/user_behavior.csv`（50 万条，约 40MB）已随项目附带，启动时自动完成清洗，**无需联网、无需手工下载数据**，全程约数秒。如需从原始公开数据集重现抽样过程，可运行 `data/download_real_data.py`（需联网）。

> **排障提示**：
> - `run.bat` 采用纯英文文本（避免 Windows cmd 中文乱码），且依赖安装与启动都使用同一个 `python` 命令，因此即使电脑装了多个 Python 也不会出现"装到 A、运行在 B"的问题。
> - 若报 `No module named streamlit` / `No module named plotly`，说明首次安装依赖时未联网成功，请联网后重新双击 `run.bat`（会自动补装）。
> - 若双击后窗口一闪而过，请改用方式 B 在命令行运行以查看具体报错。
> - 项目已附带 `.streamlit/config.toml` 并在启动命令中关闭使用统计采集，因此**首次启动不会弹出 Email 输入框**；若仍看到 Email 提示，直接按回车留空即可继续。

### 如需单独重算清洗 / 重现抽样
```bash
python analysis/clean.py            # 清洗并输出质量报告
python data/download_real_data.py   # 可选：联网从 Kaggle 原始数据集重新抽样 50 万条
```
清洗后数据保存在 `data/user_behavior_cleaned.csv`，可直接抽查。

### 运行验证
本项目已通过 Streamlit 官方 `AppTest` 端到端测试：基于真实抽样数据，6 个标签页、11 个指标卡、7 张数据表、8 个 CSV 下载按钮全部正常渲染，0 异常；并覆盖默认、单品类筛选、重置筛选、单日筛选、空筛选、Excel 导出等 6 类交互场景，均 0 异常。

## 四、目录结构

```
ecommerce-behavior-analysis/
├── app.py                        # Streamlit 看板入口（含筛选与图表）
├── run.bat                       # Windows 一键启动
├── requirements.txt              # 依赖清单
├── README.md                     # 本文档
├── data/
│   ├── __init__.py
│   ├── download_real_data.py     # 从 Kaggle 原始数据集下载并系统抽样 50 万条
│   ├── generate_data.py          # 备用：固定种子模拟数据生成（原始数据缺失时兜底）
│   ├── user_behavior.csv         # 随项目附带的真实数据集抽样（50 万条）
│   └── user_behavior_cleaned.csv # 运行时自动生成的清洗后数据
└── analysis/
    ├── __init__.py
    ├── clean.py                  # 清洗规则与质量报告
    └── metrics.py                # KPI / 漏斗 / RFM / 留存 / 品类 / 时段 / 复购 / 品牌与商品 Top10
```

## 五、数据清洗规则

真实公开数据集本身带有典型数据质量问题（如 `category_code` / `brand` 缺失、`remove_from_cart` 事件、重复记录等）。清洗流程如下（具体条数见看板「⑥ 数据说明与导出」的质量报告，与运行结果一致）：

| 问题类型 | 处理方式 |
|---|---|
| 非法 / 缺失时间 | `pd.to_datetime` 解析，失败则剔除 |
| 越界时间 | 自适应数据主区间，剔除首尾异常时间 |
| 非分析范围行为 | 抽样阶段仅保留 `view` / `cart` / `purchase`，剔除 `remove_from_cart` |
| 异常价格 | 过滤 `price <= 0` 或 `> 50000` |
| 缺失品类 / 品牌 | 采用填充策略（填「未分类」/「未知品牌」），保留数据量而非丢弃 |
| 完全重复记录 | `drop_duplicates()` |
| 派生字段 | 生成 `date` / `hour` / `month`，供趋势与时段分析 |

清洗后数据保存在 `data/user_behavior_cleaned.csv`，可直接抽查。

## 六、分析方法与核心结论（可复现）

数据规模：清洗后 **499,164 条**（原始 500,000 条，剔除 836 条异常价格，保留率 99.83%），覆盖 2019-10-01 ~ 2019-10-30，36.1 万用户、6.3 万商品；真实数据中 `category_code` 缺失 158,591 条，已填充为「未分类」而非丢弃。

- **整体概览**：GMV 约 ¥2,685,478，订单 8,710 笔，客单价 ¥308.32，事件级购买转化率 1.82%——符合真实电商"浏览多、购买少"的长尾特征。
- **转化漏斗**：浏览 349,556 → 加购 10,558（3.02%）→ 购买 8,379（2.40%）；浏览→加购是流失最大环节，是优化重点。
- **RFM 八分群**：「重要价值客户」占购买用户约 23% 却贡献 36.03% 消费金额，「重要发展客户」贡献 20.21%，符合帕累托二八特征；沉默高价值人群应重点召回。
- **留存分析**：次日留存 2.84%、7 日留存 1.48%（单月数据下 30 日留存观察窗口不足，显示 0）；月度购买留存热力矩阵展示各首购队列的复购衰减。
- **复购**：购买用户中复购率 3.34%，人均购买 1.04 次，最高 9 次。

> 以上数值来自 2019-Oct 按固定步长（every_n=80）系统抽样的 50 万条，可复现；若在侧边栏更改筛选条件，指标会随筛选范围联动变化。

## 七、AI 辅助使用说明

按课程要求如实说明 AI 辅助情况：

| 项目 | 说明 |
|---|---|
| 使用的 AI 工具 | WorkBuddy（内置大模型） |
| 辅助环节 | 选题构思、方案设计、代码编写、调试排错、README 与报告框架撰写 |
| 具体用途 | ① 结合课程评分导向收敛选题与系统方案；② 生成数据下载/抽样/清洗/指标/看板各模块代码；③ 借助 `AppTest` 定位并修复导入路径与编码问题；④ 整理部署说明与业务结论 |
| 占比程度 | 代码骨架与环境配置辅助程度较高（约 60%~70%）；业务指标定义、分群规则、结果解读与最终核验由本人理解、验证与整合 |
| 核心工作 | 本人已逐模块理解数据抽样与字段映射逻辑、清洗规则、RFM 分位数打分与留存队列口径，并独立运行验证全部指标与看板，确保能清晰解释其原理与业务含义 |

## 八、数据来源与引用

- **数据集**：Michael Kechinov. (2020). *eCommerce behavior data from multi category store*. Kaggle. https://www.kaggle.com/datasets/mkechinov/ecommerce-behavior-data-from-multi-category-store
- **数据提供方**：REES46 Marketing Platform（Open CDP 项目）
- **许可协议**：CC BY 4.0（允许自由使用与改编，须注明来源）
- **使用范围**：取 `2019-Oct.csv`（2019 年 10 月真实用户行为日志）按固定步长系统抽样 50 万条，并将字段映射为项目统一 schema 后用于教学实践。

> 原始字段映射：`event_time → event_time`，`event_type → event_type`（仅保留 view/cart/purchase，剔除 remove_from_cart），`product_id → product_id`，`category_code 首段 → category`，`brand → brand`，`price → price`，`user_id → user_id`。

## 九、技术栈

Python 3.9+ · Pandas · NumPy · Plotly · Streamlit · requests · openpyxl
