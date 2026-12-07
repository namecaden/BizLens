# BizLens 项目需求规划

- **版本**: v1.0（定稿）
- **日期**: 2026-12-07
- **项目**: [namecaden/BizLens](https://github.com/namecaden/BizLens)
- **维护模式**: 单人开发与维护，一切设计以低维护成本为先
- **状态**: 需求已确认，按 M1 → M4 里程碑实施

---

## 1. 项目定位

**BizLens（业务透镜）**：面向 A 股上市公司的财报与业务分析工具。

核心链路：**抓取公开数据 → 本地 SQLite 增量存储 → 指标/业务分析 → 交互式图表**。

- 两种使用方式：**CLI（无 UI）** 与 **Streamlit UI**，共享同一核心层
- 跨平台：Linux 开发，Windows 使用 UI
- 单用户、本地部署、纯 Python 技术栈
- 数据库单文件可携带：换机器一键重建，或直接复制 `.db` 文件继续使用

## 2. 功能需求（FR）

| 编号 | 需求 | 说明 | 阶段 |
|------|------|------|------|
| FR-01 | 网络数据抓取 | 基于 **akshare** 抓取 A 股财报（资产负债表/利润表/现金流量表）、行情估值（股价/PE/PB）、主营构成数据；数据源做成适配器层，初版仅 akshare 一个实现，不自研爬虫 | M1 |
| FR-02 | 本地数据库存储 | **SQLite 单文件**（WAL 模式），零配置、零运维、跨平台；数据量小（跟踪几十家公司，几十 MB 级），终身够用，**不做其他数据库类型适配** | M1 |
| FR-03 | 增量更新 | 以 `(股票代码, 报告期, 报表类型, 科目)` 为唯一键 upsert：新报告期追加、已有数据修正覆盖；`fetch_log` 记录每次同步的时间/状态，支持去重 | M1 |
| FR-04 | **数据库可移植（换机迁移）** | 详见第 3 节专项说明：① 新机器 `bizlens init` 一键建库；② 单独复制 `.db` 文件后软件可直接打开使用；③ 软件自动检测库内 schema 版本并迁移升级；④ 数据目录可配置，库文件自包含（关注清单、同步日志都在库内，随文件一起迁移） | M1 |
| FR-05 | 财务分析 | 成长性（营收/利润增速）、盈利能力（毛利率/净利率/ROE）、偿债能力、现金流质量、杜邦分解、估值（PE/PB 及分位）；**计算模块全部重新构造，不复用旧代码** | M2 |
| FR-06 | 业务分析 | **包含主营构成/分业务营收拆分**（akshare 主营构成接口），与财务指标联动展示 | M2 |
| FR-07 | 图表小模块 | 每个图表 = 独立小模块，统一接口 `数据 → plotly Figure`；注册表管理，新增图表只需注册；**UI 勾选启用哪些图表，实时渲染交互式 HTML**；❌ 不做静态 PNG 导出；**图表模块全部重新构造** | M2 |
| FR-08 | CLI 模式 | `bizlens init / add / remove / list / sync / analyze / chart / ui` 子命令（typer），可脚本化、可定时任务 | M1–M2 |
| FR-09 | Streamlit UI | 页面：① **数据管理**（建库状态、公司清单增删、一键同步、同步历史）② **分析页**（公司/报告期选择、图表勾选实时渲染、指标展示）③ 报告导出（M3） | M3 |
| FR-10 | 分析报告导出 | **Markdown 格式**，单公司分析报告（指标 + 图表引用 + 主营构成）；不在第一阶段完成 | M3 |
| FR-11 | 一键部署与同步 | CLI：`bizlens init` 建库并迁移到最新 schema → `bizlens add 600900 ...` 管理关注清单 → `bizlens sync` 增量更新清单内全部公司；UI 数据管理页提供同等能力 | M1 |

### 初版图表清单（FR-07，均可勾选）

1. 营收 / 现金流趋势
2. 利润 / 现金质量
3. 市场表现（股价走势）
4. PE 估值分析
5. 主营构成占比
6. 多公司对比

## 3. FR-04 专项：数据库可移植性设计

> 「解耦」的含义是**数据与机器解耦**，不是更换数据库类型。数据库锁定 SQLite。

### 3.1 两个迁移场景

**场景 A：换机器，重新建库拉数据**
```bash
git clone https://github.com/namecaden/BizLens.git && cd BizLens
pip install -e .
bizlens init                 # 一键建库 + 迁移到最新 schema
bizlens add 600900 000651    # 重建关注清单（或从旧库导入）
bizlens sync                 # 重新抓取落库
```

**场景 B：只拷贝数据库文件**
```bash
# 旧机器: 复制 data/bizlens.db（单文件，自包含）
# 新机器: 放到数据目录（默认 data/，可在 config.toml 或环境变量指定）
bizlens ui                   # 软件直接打开使用；关注清单/历史数据全在库内
```

### 3.2 设计约束

| 约束 | 实现手段 |
|------|----------|
| 库文件自包含 | 股票信息、关注清单（watchlist）、财报、行情、同步日志全部入库；不依赖库外状态文件 |
| schema 版本随库走 | Alembic 迁移脚本随代码分发；软件启动/init 时自动检测库版本并 `upgrade head`，旧库拷到新代码上自动升级 |
| 数据目录可配置 | `config.toml` 的 `data_dir` + 环境变量覆盖；代码内一律 `pathlib`，无平台硬编码路径 |
| 业务与存储分离 | 仓储层（Repository）隔离：业务层只认接口，不出现 SQL；便于测试与未来演进（但**不做多数据库方言适配**） |
| 并发安全 | SQLite WAL 模式：UI 读 + 抓取写可同时进行 |
| 库文件不入 git | `data/` 在 `.gitignore` 中；机器间通过手动拷贝传递，代码/文档走 git |

## 4. 非功能需求（NFR）

| 编号 | 需求 |
|------|------|
| NFR-01 | 跨平台：Linux 开发、Windows 运行 UI；依赖全部跨平台；路径处理用 `pathlib` |
| NFR-02 | 易部署：`pip install -e .` 即可运行；Windows 免安装打包（PyInstaller）为远期可选项，不在 M1–M4 |
| NFR-03 | 配置驱动：`config.toml` 管理数据目录、akshare 限速、UI 端口等；提供 `config.example.toml` 入库 |
| NFR-04 | 可测试：pytest；分析层不依赖网络与真实 DB（内存 SQLite）；抓取层可 mock |
| NFR-05 | 抓取健壮性：限速、重试、超时；akshare 接口变动时只需修改适配器层；数据仅供个人研究 |
| NFR-06 | 日志：分级日志（抓取/存储/分析/UI），便于排查数据问题 |
| NFR-07 | 低维护成本：单人维护，优先选择成熟稳定依赖，拒绝过度设计 |

## 5. 技术栈（定稿）

| 领域 | 选型 | 备注 |
|------|------|------|
| 语言 | Python 3.10+ | |
| 数据源 | akshare | 唯一数据源，适配器封装 |
| 数据处理 | pandas | |
| 存储 | SQLite（WAL）+ SQLAlchemy 2.x + Alembic | SQLAlchemy 用于仓储抽象与迁移管理，**仅 SQLite 方言** |
| 图表 | plotly | 纯交互式 HTML，无 kaleido/PNG |
| CLI | typer | |
| UI | Streamlit | `bizlens ui` 启动，浏览器访问 |
| 测试 | pytest | |

## 6. 架构与目录

依赖单向向下；UI/CLI 只是薄壳；存储与业务彻底分离。

```
BizLens/
├── bizlens/
│   ├── core/          # 领域模型 + 指标计算 + 主营构成分析（纯逻辑，零 DB/UI/网络依赖）
│   ├── sources/       # akshare 适配器（接口统一，留扩展位）
│   ├── storage/       # 仓储层 + ORM 模型 + Alembic 迁移 + watchlist/fetch_log
│   ├── charts/        # 图表小模块 + 注册表（纯 plotly）
│   ├── cli/           # typer 入口
│   ├── ui/            # Streamlit 页面
│   └── config.py      # 配置加载（config.toml + 环境变量）
├── tests/
├── docs/              # 本文档等
├── data/              # SQLite 库文件（gitignore，机器间手动拷贝）
├── output/            # HTML 图表 / MD 报告输出（gitignore）
├── config.example.toml
├── requirements.txt / pyproject.toml
└── README.md
```

### 数据模型草案（窄表，适应报表科目差异）

| 表 | 内容 | 唯一键 |
|----|------|--------|
| `stocks` | 股票基本信息（代码/名称/行业） | `code` |
| `watchlist` | 关注清单（CLI/UI 共享） | `code` |
| `financial_items` | 财报到科目粒度 | `(code, period, statement_type, item_name)` |
| `market_quotes` | 日线行情与估值 | `(code, trade_date)` |
| `business_segments` | 主营构成（分业务/分产品营收占比） | `(code, period, segment_name, classify_type)` |
| `fetch_log` | 同步记录（时间/数据源/状态/条数） | 自增 id |

## 7. 里程碑

| 阶段 | 交付物 | 验收标准 |
|------|--------|----------|
| **M1 数据底座** | 项目骨架、ORM+迁移、仓储层、akshare 适配器、`init/add/remove/list/sync`、增量 upsert、WAL | 全新环境三条命令落库：`bizlens init && bizlens add 600900 && bizlens sync`；重复 sync 只追加/修正；**拷贝 .db 到另一目录可直接打开使用** |
| **M2 分析+图表（CLI 完整）** | core 指标计算（含主营构成）、图表模块注册表、`analyze/chart` 命令 | `bizlens chart 600900` 输出勾选清单对应的交互 HTML；分析层单测不依赖网络 |
| **M3 UI + 报告** | Streamlit 数据管理页 + 分析页（图表勾选实时渲染）、**MD 报告导出** | Windows 上 `bizlens ui` 完成 建库→同步→勾选看图→导出 MD 全流程 |
| **M4 打磨** | 测试补齐、README/使用文档、Windows 运行说明 | `pytest` 全绿；一人可维护：文档齐全 |

## 8. 决策记录（已确认）

| 问题 | 结论 |
|------|------|
| 市场范围 | 仅 A 股 |
| 数据源 | akshare，不自研爬虫（单人维护成本优先） |
| 数据库 | SQLite 终身使用，不做其他类型适配；「解耦」= 换机可移植（FR-04） |
| UI | Streamlit |
| 图表 | 小模块 + 勾选 + 实时交互 HTML，不做静态 PNG |
| 业务分析 | 包含主营构成/分业务拆分 |
| 报告导出 | Markdown，M3 交付 |
| 旧资产 | 不复用；图表生成与数据计算模块全部重新构造（旧代码仅存于 git 历史 `37f03ce`） |
| 多机开发 | 代码/文档走 git（GitHub HTTPS + PAT）；数据库文件手动拷贝，不入 git |

---

> **AI Declaration**: This document was generated with AI assistance.