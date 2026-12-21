# H 股支持可行性调查报告

> **状态：调查完成，暂缓实施（DEFERRED）**
> 本文档仅为架构可行性调查记录，**不构成已确认需求**。引入前提见 §8。
> 调查日期：2026-12-21 · akshare 1.18.88 · 代码基线 v1.12.2（`8182749`，247 tests passed）

---

## 1. 背景与结论

**用户问题**：如果想要追踪 H 股的相关公司数据，现有架构是否可行？需要有什么调整？

**结论**：**架构可行**。分层设计（`DataSource` Protocol + 单文件适配器 + 窄表存储 + 纯函数变换层）
天然支持市场扩展，存储层几乎不用动；工作量集中在**适配器层**与**计算口径层**。
另有两项功能（财报 PDF 原件、主营构成）在现行「仅 akshare」边界内**无法覆盖**，需用户决策（§6）。

**现行需求边界冲突**：REQUIREMENTS §10 决策记录「市场范围 = 仅 A 股」。
H 股扩展若实施，须先修订该决策与 FR-01；「仅 akshare、不自研爬虫」边界可以守住（§5 所有可用能力均为 akshare 接口）。

## 2. 调查方法

1. **代码审查**：`sources/base.py`、`sources/akshare_source.py`、`storage/models.py`、
   `series/transforms.py`、`series/grouping.py`、`cli/main.py`、`filings.py` 关键约束逐一核实；
   全库 grep 确认无代码格式硬校验、无 currency 字段。
2. **接口实测**：在开发机真实调用 akshare H 股接口（腾讯 00700 为样本），验证数据形态与新鲜度。
   实测结果见 §5；未实测仅确认存在的接口已明确标注。

## 3. 架构兼容性评估（逐层）

| 层 | 现状 | H 股兼容性 |
|---|---|---|
| 数据源抽象 | `DataSource` Protocol（`bizlens/sources/base.py`），`get_source()` 工厂（`cli/main.py`，测试可替换） | ✅ 协议市场无关（code in → rows out）。新增 `AkshareHkSource` + 按代码路由即可，管线/UI 不感知 |
| 存储 schema | 窄表 `financial_items(period/statement_type/item_name/value)`；`Stock.code String(10)` 主键 | ✅ 5 位港股代码（`00700`）放得下；窄表天然适配港股长表数据；A 股 6 位 / H 股 5 位不冲突。**缺 currency/market 字段**（§4.4） |
| 代码校验 | 全库无 6 位格式硬校验（grep 确认） | ✅ 无拦截障碍；但 `market_prefix()` 会把 `00700` 误判为 SZ（§4.3） |
| 序列计算 | `series/transforms.py` 纯函数注册表，`QUARTERLY_ONLY = {ttm, single_q, yoy, qoq}` | ⚠️ **最深的坑**：TTM/单季硬编码 A 股口径（§4.1） |
| 科目映射 | `grouping.py` `ITEM_LABELS`（东财英文字段→中文）、`TOTAL_*/*_YOY` 防双重计算过滤、`item_mappings` 预设 | ⚠️ 全部基于 A 股 EM 字段体系，港股需独立字典（§4.2） |
| 三表速览 | `Repository.financial_items_for_period` + `item_label` 未收录字段回退显示原名 | ✅ 港股科目本身是中文名，速览天然可读 |
| 财报原件 | `filings.py` 巨潮 cninfo（`market="沪深京"`）+ PDF 直链推导 | ❌ akshare 无港股公告接口（§6.1） |
| UI/CLI | 代码输入/展示基本市场无关 | ✅ 小改：市场/币种徽标、主营构成页与 PDF 页对 H 股降级 |

## 4. 必须调整的清单（按深度排序）

### 4.1 计算口径层（`bizlens/series/transforms.py`）——最深的坑

- `to_ttm` 硬编码 **12 月年报**（`p.month == 12`、`Timestamp(p.year-1, 12, 31)`）+ **季度累计**假设；
  `to_single_q` 假设 Q1 在 3 月且各期为累计值；`yoy/qoq` 依赖日历季度网格（`resample("QE")` + `shift(4)`）。
- 港股现实：
  1. 主板法定披露只有**中报 + 年报**（无强制季报）；
  2. 存在**非自然年结**公司（阿里/联想 3 月年结；`stock_hk_company_profile_em` 含「年结日」字段可识别）；
  3. 腾讯等自愿披露季报的公司，其 Q1/Q3 是**单季值而非累计**——直接套现有公式会算错。
- **方案二选一**（待决策，§6.2）：
  - ① H 股降级为「原始累计 + 同比（中报对中报/年报对年报）」，禁用 TTM/单季——改动小、口径诚实；
  - ② 按 `DATE_TYPE_CODE` + 年结日做财政年感知 TTM——改动大，`yoy` 季度网格也要重写。

### 4.2 科目映射层（`grouping.py` / `item_mappings` / 内置预设）

- 港股财报科目是 `STD_ITEM_CODE`（数字码）+ `STD_ITEM_NAME`（中文港式准则名：
  `营业额/经营溢利/应占联营公司溢利` 等），与 A 股 EM 英文码（`OPERATE_INCOME/OPERATE_PROFIT`）完全不同体系。
- 需新增港股科目字典；`TOTAL_*/*_YOY` 过滤规则需按港股字段重审。
- 若要让 11 个内置预设跨市场复用，需加一层**规范科目映射**（两边都映到 `revenue/net_profit` 等规范名）；
  否则 H 股预设独立成套。

### 4.3 市场识别与代码规范化

- `market_prefix()`（`akshare_source.py`）按首位数字判 SH/SZ/BJ，`00700` 会误判为 SZ——必须保证仅对 A 股调用。
- 新增市场识别：按位数路由（5 位→HK、6 位→A）或显式 `market` 字段（推荐后者，一次迁移）。
- 输入规范化：`700` 自动补零为 `00700`（港股 5 位含前导零）。
- A+H 双重上市（如招行 600036/03968）作为两条独立记录共存，主键无冲突。

### 4.4 币种——schema 唯一需要的实质变更

- 港股行情是 **HKD**；财报币种因公司而异：**腾讯财报是 RMB**、汇丰 USD、多数 HKD。
- 现有库无 currency 字段，跨公司对比图会误导。
- 建议：`stocks` 加 `market`/`currency` 列（一次 alembic 迁移）；UI 标注币种；
  估值与财报币种不一致时显式提示。汇率换算不在本期范围。

### 4.5 适配器 + 管线 + UI/CLI（常规工作量）

- 新增 `AkshareHkSource` 实现同一 `DataSource` Protocol；`get_source()` 改为路由工厂。
- 港股财报是**长表**（见 §5），现有 `melt_financial()`（宽表→窄表）不适用，需新写转换（反而更简单：直接字段改名）。
- `page_data` 添加框、总览表、工作台加市场/币种徽标；主营构成页与 PDF 页对 H 股降级显示。
- 分红：`dv_ttm_series` 滚动 365 天算法可复用，但每股口径/币种需实测验证后接入。

## 5. akshare H 股接口实测结果（1.18.88，2026-12-21，样本 00700 腾讯）

| 能力 | 接口 | 实测结果 |
|---|---|---|
| 财报三表 | `stock_financial_hk_report_em(stock, symbol, indicator)` | ✅ **已实测**。长表格式：`REPORT_DATE/DATE_TYPE_CODE/FISCAL_YEAR/STD_ITEM_CODE/STD_ITEM_NAME/AMOUNT`。资产负债表(年度) 1124 行；利润表(报告期) 2268 行，报告期含 2025-03-31/06-30/09-30/12-31 等（腾讯自愿季报）。科目中文名。**无币种列** |
| 估值 | `stock_hk_valuation_baidu` | ✅ **已实测**（总市值/近一年）：365 行，数据到 **2026-12-20**，新鲜。⚠️ 单位与币种需逐指标实测确认（探测值 30998.8 与腾讯实际市值量级存在疑问，实施前必须核对） |
| 估值（弃用） | `stock_hk_indicator_eniu` | ❌ **已实测**：PE 4009 行但**数据停在 2022-07-13**，陈旧不可用 |
| 量价 | `stock_hk_hist` | ⚠️ 探测时连接重置（`RemoteDisconnected`，东财偶发），现有 `_call()` 重试机制可兜；**未成功取数，实施时需复测**。币种 HKD |
| 分红 | `stock_hk_fhpx_detail_ths` / `stock_hk_dividend_payout_em` | 仅确认存在，**未实测**；每股口径/币种/已实施过滤需验证 |
| 公司信息 | `stock_hk_company_profile_em` | ✅ **已实测**：含公司名称/英文名称/注册地/**所属行业**/**年结日**/员工人数等 |
| 主营构成 | — | ❌ **无结构化接口**（`stock_zygc_em` 仅 A 股；已 grep dir(ak) 确认无港股对应）。业务构成页对 H 股只能降级（公司简介文本或隐藏） |
| 财报 PDF 公告 | — | ❌ **akshare 无港股公告接口**（cninfo 仅「沪深京」；dir(ak) 中 disclosure/notice 类均为 A 股）。港股原件在披露易（HKEXnews），无现成封装 |

## 6. 功能缺口与待决策点（实施前必须由用户确认）

### 6.1 H 股 PDF 原件（FR-21/22 对应能力）

akshare 覆盖不了。二选一：
- **A（推荐）**：接受「H 股只有三表速览、无 PDF 原文」，守住「仅 akshare」边界；
- **B**：破例引入披露易抓取——违反现行 FR-01「不自研爬虫」决策，且爬虫维护成本高。

### 6.2 TTM 口径

- **①（推荐先做）**：H 股降级为累计 + 同比，禁用 TTM/单季；
- **②**：财政年感知 TTM（改动大，见 §4.1）。

### 6.3 A+H 溢价对比（可选，建议另立需求）

H 股追踪的常见衍生需求（同公司 A/H 股价比），但需要汇率数据源，**不进本期**。

## 7. 建议实施路径（若确认引入）

| 批次 | 内容 | 验收 |
|---|---|---|
| 批次 1 | 市场路由 + 代码规范化 + `AkshareHkSource`（财报/估值/量价/分红/信息）+ market/currency 迁移 | 全量测试不回退（当时基线）；腾讯 00700 真实落库 |
| 批次 2 | 港股科目字典 + 口径降级/适配 + 预设兼容 | 口径手工核对（中报同比/年报 TTM 边界）；非自然年结公司（阿里 09988）边界验证 |
| 批次 3 | UI 市场/币种徽标 + 降级页 + REQUIREMENTS/DESIGN 修订 + 真实库冒烟 | 全量测试 + Windows 走查 |

每批次独立提交推送，遵循现行开发流程（全量测试基线不回退）。

## 8. 引入前提（触发条件）

**用户明确指示：先不做。等现有功能完善并且测试完全后再引入。** 具体化为：

1. 现有 A 股功能完善，无未决缺陷；
2. **OPEN-8 Windows 端到端手工走查通过**（v1.12.2 走查项含总览主表/全屏/三表速览）；
3. 全量测试基线稳定（当前 247 passed），无回退；
4. 用户确认 §6 决策点（PDF 缺口方案、TTM 口径方案）；
5. 修订 REQUIREMENTS §10「市场范围 = 仅 A 股」决策与 FR-01 后方可动工。

## 9. 风险清单

| 风险 | 等级 | 缓解 |
|---|---|---|
| 百度估值单位/币种不明（探测值量级存疑） | 高 | 实施前逐指标与真实市值核对；必要时改用 `stock_hk_valuation_comparison_em` 交叉验证 |
| eniu 估值数据陈旧（停 2022） | 高 | 弃用，不接入 |
| `stock_hk_hist` 偶发断连 | 中 | 复用现有重试 + best-effort 补充策略（失败不阻塞主数据） |
| 腾讯季报为单季值，套 A 股累计公式会算错 | 高 | §4.1 口径方案先行；按 `DATE_TYPE_CODE` 区分 |
| 非自然年结公司 TTM/同比错位 | 高 | 年结日字段识别；降级方案①天然规避 |
| 财报币种混杂（RMB/HKD/USD） | 中 | currency 字段 + UI 标注；不做隐式换算 |
| 披露易无 akshare 封装 | 高 | §6.1 决策：推荐降级，守边界 |
| 港股科目体系与 A 股预设不兼容 | 中 | 独立字典起步，规范映射层视需求后置 |

---

> **AI Declaration**: This document was generated with AI assistance.