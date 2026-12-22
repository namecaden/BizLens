# BizLens 问题梳理（v1.7 试用反馈）

> **用途**：记录 2026-12-13 在本机（Windows 11 + Python 3.12.10）从零安装并实测 5 家公司后发现的全部问题，供后续迭代修复。
> **本文档记录问题与建议；后续轮次（第六节）同时列出已修复项，代码修复见对应 commit**。
> **AI Declaration**: This document was generated with AI assistance.

## 测试环境与数据

| 项目 | 值 |
|---|---|
| 系统 | Windows 11（PowerShell 5.1，控制台代码页 GBK/936） |
| Python | 3.12.10（官方安装包，`py -3.12`） |
| 依赖 | `pip install -e ".[dev,ui]"`，其中 **akshare 锁 1.18.88** |
| 数据 | 600036 招商银行 / 600519 贵州茅台 / 603605 珀莱雅 / 002594 比亚迪 / 600900 长江电力 |
| 规模 | `financial_items=103929`、`market_quotes=10850`、`business_segments=1000`、`chart_presets=10` |
| 测试 | `pytest -q` → **127 passed**（锁定 akshare 1.18.88 后） |

## 优先级总览

| 编号 | 问题 | 类型 | 严重度 |
|---|---|---|---|
| [ENV-2](#env-2) | 子进程无法写 `%LOCALAPPDATA%` 导致 `sync` 财报全部失败 | 环境 + 可加固 | **高** |
| [ENV-3](#env-3) | akshare 新版把 `stock_zh_a_hist` 改名为 `stock_zh_a_hist_em` | 兼容性 | **高** |
| [UI-5](#ui-5) | 营收按季度画的是**累计值**，锯齿状无趋势 | 数据口径 | **高** |
| [UI-6](#ui-6) | 自由现金流同样是累计口径，锯齿状 | 数据口径 | **高** |
| [UI-7](#ui-7) | 图内「换模板 / 关闭」点了不生效 | Bug | **高** |
| [UI-8](#ui-8) | 切换页面残留上一页的图表 UI | Bug | **中** |
| [UI-1](#ui-1) | PE 图应只保留 PE(TTM) 一条 | 展示口径 | **中** |
| [UI-2](#ui-2) | PS 图同上 | 展示口径 | **中** |
| [UI-3](#ui-3) | 缺少 PB 估值图 | 功能缺失 | **中** |
| [UI-4](#ui-4) | 分位线/标准差选择应为多选框，可任意组合 | 交互 | **中** |
| [FEAT-1](#feat-1) | 任意序列组合 + 数据处理管线 | 新功能 | **中** |
| [ENV-4](#env-4) | GBK 控制台 emoji 崩溃（`UnicodeEncodeError`） | 兼容性 | 低 |
| [ENV-5](#env-5) | Python 3.14 不可用（无 cp314 wheel） | 文档/依赖 | 低 |
| [ENV-1](#env-1) | 工作区 ACL 缺 `WRITE_OWNER`（环境侧，非项目缺陷） | 环境 | 低 |

## 修复状态（2026-12-14，M5 已完成并推送）

| 编号 | 状态 | 修复方式 | 提交 |
|---|---|---|---|
| ENV-1 | ✅ 文档已补 | README 常见问题：受限目录建库失败 → 放用户可写目录 | `c42978b` |
| ENV-2 | ✅ 已修复 | `temp_store=MEMORY` + 临时目录可写探测/自动回退 + sync 预检明确报错 | `c42978b` |
| ENV-3 | ✅ 已修复 | `stock_zh_a_hist` / `stock_zh_a_hist_em` getattr 兼容层，双缺失仅记 note 不阻塞 | `c42978b` |
| ENV-4 | ✅ 已修复 | CLI 启动自动 reconfigure stdout/stderr 为 UTF-8 (errors=replace) | `c42978b` |
| ENV-5 | ✅ 已修复 | `requires-python = ">=3.10,<3.14"`，README 推荐 3.12 | `c42978b` |
| ENV-6 | ✅ 文档已补 | README 推荐 `uv pip install`（依赖解析快一个量级） | `c42978b` |
| UI-5/6 | ✅ 已修复 | 利润表/现金流量表流量科目与 FCF 季频默认 TTM；存量保持原值；显式 `transforms=[]` 可回原始口径 | `c5ee241` |
| UI-7 | ✅ 已修复 | 槽位 epoch widget-key 隔离，换模板/关闭即时生效 | `c42978b` |
| UI-8 | ✅ 已修复 | 切页按前缀清理上页 widget 状态，布局数据保留 | `c42978b` |
| UI-1/2 | ✅ 已修复 | PE/PS 默认单轴单序列 TTM 估值线；`show_price`/`show_static` 可选叠加恢复双轴 | `375acdf` |
| UI-3 | ✅ 已修复 | 新增 PB 估值模块 + 第 11 内置预设；PB=总市值/(归母净资产−其他权益工具)，与东财口径一致（招行实测 0.906 对齐） | `375acdf` `6f6972e` |
| UI-4 | ✅ 已修复 | 参考线改布尔字典任意多选（25/50/75 分位、均值、±1σ），旧字符串配置读时兼容 | `375acdf` |
| UI-9 | ✅ 已修复 | 引擎按 bar→area→line 分层绘制，折线不再被柱遮挡；图例顺序不变 | `375acdf` |
| FEAT-1 | ✅ 已修复 | 每序列变换链（ttm/single_q/yoy/qoq/ma/ewm/normalize/log/diff/cumsum/winsorize）+ 跨公司混搭 + 量纲差异归一化提示 | `c5ee241` `375acdf` |

测试：127 → **164 passed**。剩余事项：Windows 新机器按 README「Windows 试用指南」端到端回归（用户执行）。

---

## 一、安装与环境问题

### ENV-1
**问题**：工作区目录缺少 `WRITE_OWNER`，导致自动化环境里所有命令直接失败（`SetNamedSecurityInfoW failed (Win32 5)`）。
**说明**：这是宿主环境问题，不是 BizLens 缺陷；已通过补全目录权限解决。
**建议**：README 的「Windows 试用指南」可加一句：若在受限目录（如公司域控重定向目录）下建库失败，先把仓库放到用户可写目录（如 `D:\code\`）。

### ENV-2
**问题（高）**：`bizlens sync` 的 **financial 全部失败**，报：

```
(sqlite3.OperationalError) unable to open database file
[SQL: INSERT INTO financial_items ...]
```

**根因**：财报一次写入 2 万+ 行，SQLite 处理大语句时需要**临时文件**；而当前进程的系统临时目录不可写。
最小复现（不涉及本项目的业务逻辑）：

```python
# 进程 TEMP 指向不可写目录时
import os, tempfile
open(os.path.join(os.environ["TEMP"], "t.txt"), "w")   # PermissionError / 拒绝访问
tempfile.gettempdir()                                   # 回退到当前工作目录
```

**连锁症状**（同一根因，遇到时可一起判断）：
- `python -m venv` 的 `ensurepip` 失败（`chmod` 拒绝对临时目录下的目录操作）
- pip / uv 无法创建 `%LOCALAPPDATA%` 下的缓存（`Failed to initialize cache ... os error 5`）
- Python 官方安装器静默安装返回 **`0x80070005`（拒绝访问）**，且不写任何安装日志
- SQLite `unable to open database file`

**当前规避**（不改代码）：

```bat
set TMP=<可写目录>
set TEMP=<可写目录>
```

设置后同一份数据一次性写入 25432 行成功，验证有效。

**建议修复（代码侧，提高健壮性）**：
1. `bizlens/storage/db.py` 的连接事件里加 `PRAGMA temp_store=MEMORY`（小语句走内存，避免依赖系统 TEMP）；
2. 启动时探测 `tempfile.gettempdir()` 是否可写，不可写则回退到 `settings.data_dir`（并给 `SQLITE_TMPDIR`/`TMP` 兜底）；
3. `bizlens sync` 把这类错误从「每家公司一条失败」升级为**启动前预检 + 一条明确提示**，避免用户误以为东财接口抖动。

### ENV-3
**问题（高）**：akshare 1.20+ 把 `stock_zh_a_hist` 改名为 `stock_zh_a_hist_em`，项目仍调用旧名：

```
AttributeError: module 'akshare' has no attribute 'stock_zh_a_hist'
```

**影响**：量价抓取失败、`test_m4.py` 的 2 个用例 error（monkeypatch 目标不存在）。
**定位**：`bizlens/sources/akshare_source.py:206`；受影响用例 `tests/test_m4.py::test_quotes_supplements`、`tests/test_m4.py::test_quotes_supplement_failure_not_blocking`。
**当前规避**：锁 `akshare==1.18.88`（源码注释里声明「已验证」的版本），全部测试通过。
**建议修复**：

```python
_hist = getattr(ak, "stock_zh_a_hist", None) or ak.stock_zh_a_hist_em  # 新旧名兼容
```

并同步调整测试的 monkeypatch 目标；`pyproject.toml` 的 `akshare>=1.14` 建议加上已验证区间（如 `>=1.14,<1.19` 或直接给下限+兼容层）。

### ENV-4
**问题**：GBK 控制台下 `bizlens init` 直接崩溃：

```
UnicodeEncodeError: 'gbk' codec can't encode character '\u2705'
```

**定位**：`bizlens/cli/main.py` 中大量 `typer.echo("✅ …")`（如 `:45`、`:97`、`:100`、`:165`）。
**当前规避**：`set PYTHONUTF8=1`（或 `PYTHONIOENCODING=utf-8`）。
**建议**：入口处 `sys.stdout.reconfigure(encoding="utf-8", errors="replace")`，或改用不带 emoji 的 ASCII 前缀。

### ENV-5
**问题**：机器上只有 Python 3.14 时，`pip install -e ".[dev,ui]"` 长时间无输出（CPU 占满）、最终可能失败：部分依赖尚无 cp314 预编译轮子，pip 在版本回溯上打转。
**建议**：`pyproject.toml` 增加 `requires-python = ">=3.10,<3.14"`，或在 README 明确「推荐 3.12」；同时把「依赖安装慢」与「解析回溯」区分说明（用 `pip -v` 可看出是解析而非下载）。

### ENV-6
**问题**：`pip install` 观察到两种「看起来像卡死」的现象：① 下载进度条被关闭时长时间无输出；② 解析器回溯时 CPU 高但无日志。
**建议**：README/`bizlens` 文档里推荐 `uv`（本次最终用 `uv pip install` 完成安装，速度快一个量级）；或提供 `requirements.lock`。

---

## 二、图表与 UI 问题

### UI-1
**问题**：PE 估值图上有 **3 条线**：收盘价（左轴）、PE(TTM)、PE(静)（右轴）。用户只需要**一条 PE(TTM)**——PE(静) 与收盘价对估值判断是干扰。
**定位**：`bizlens/charts/modules.py:118-132`（取数+画三条线）、`:144-145`（双轴标题）。
**期望**：单轴、单序列 PE(TTM) + 参考线；如需对照，PE(静) 改为可选开关（默认关）。
**建议**：`config` 增加 `show_static` / `show_price` 布尔项，默认 false；标题与轴标题随之简化。

### UI-2
**问题**：PS 估值图同样带收盘价（`modules.py:165-179`），应只保留 PS(TTM)。
**期望/建议**：同 UI-1。

### UI-3
**问题**：**没有 PB 估值图**。内置模板只有「PE估值分析」「市销率估值分析」（`bizlens/charts/presets.py:77-78`），而银行/保险/券商恰恰应以 PB 为主锚（项目自己的「估值备忘录」也这么说）。
**期望**：新增 `pb_valuation` 模块 + 内置模板，口径同 PS：`PB(TTM) = 总市值 / 归母净资产`（数据已具备：`market_quotes.total_mv` + `balance.TOTAL_PARENT_EQUITY`），并复用同一套分位/σ 参考线。
**定位建议**：`bizlens/charts/modules.py` 新增模块，注册处见 `charts/__init__.py` / `charts/engine.py` 的模块表；预设加一行。

### UI-4
**问题**：估值参考线目前是**单选**（"分位带+均值±1σ" / "仅分位带" / "仅均值±1σ"），无法只要 25 分位或只要 75 分位，也无法自由组合 25/50/75 与 ±1σ。
**定位**：`bizlens/ui/page_workspace.py:283-298`（`selectbox`）；`bizlens/charts/modules.py:71-93`（`_valuation_bands` 只认 `quantile|sigma|both` 三值）。
**期望**：多选框形式，例如：

```
☑ 25 分位   ☑ 50 分位   ☑ 75 分位   ☐ 均值 +1σ   ☐ 均值 -1σ
```

**建议**：`config` 从 `bands: str` 迁移为 `bands: {"p25": true, "p50": true, "p75": true, "sigma_up": false, "sigma_dn": false}`，同时**兼容旧的字符串值**（模板/工作台已落库，需迁移或读时归一化）。

### UI-5
**问题（高）**：价格与营收放一起看不出趋势。总市值用当期值是对的，但**营业收入画的是财报累计值**（Q1、H1、Q3、年报逐级累加，年初归零），所以曲线是周期性锯齿，没有趋势含义。
**定位**：`bizlens/series/access.py:118-135` 的 `_resample` 对季频只做 `.last()`/`.ffill()`，没有 TTM 转换；财报科目原始口径为累计（东财宽表）。
**期望**：营收（以及所有利润表/现金流量表的**流量类**科目）在季度频率下使用 **TTM**：

```
TTM = 本期累计 + 上年年报 − 上年同期累计     # Q4 即年报
```

正好是项目里 `ps_ttm_series`（`charts/modules.py:31-67`）已经用过的公式，可直接抽成公共函数复用。
**建议**：
1. 在 `series/access.py` 增加 `to_ttm(s)` 变换 + `get_series(..., transform="ttm")`；
2. 财务科目默认 `transform="ttm"`（存量类科目如总资产、净资产保持原值）；
3. UI 的「频率=季」时自动提示口径（TTM / 单季 / 累计）。

### UI-6
**问题（高）**：自由现金流与营收同样的锯齿问题。`fcf` 指标是 `NETCASH_OPERATE − CONSTRUCT_LONG_ASSET`，两项都是**累计口径**，直接画就是年内递增、跨年归零的锯齿。
**定位**：`bizlens/metrics/builtin.py:68-71`。
**期望**：FCF 也走 TTM（或单季）口径，给出可读的现金流趋势；柱状图 + TTM 折线是常见组合。
**建议**：与 UI-5 共用同一套 `to_ttm` 变换，不要在每个指标里各写一遍。

### UI-7
**问题（高）**：图内「换模板」下拉与「× 关闭」按钮**点了不生效**——换不了、也关不掉。
**定位**：`bizlens/ui/page_workspace.py:320-332`（`selectbox`/`button` + `_load_preset_into_slot` + `st.rerun()`）；组件 key 形如 `ws_{i}_sel_{cat}`、`ws_{i}_bands`、`ws_{i}_switch_{i}`。
**最可能原因**：Streamlit 的 widget 状态**以 key 为准**。`_load_preset_into_slot` 换了 `slot["config"]` 之后，旧 key 里残留的值仍然覆盖新模板的默认值；关闭槽位时 key 也没有清理，重新加载会读到上一次的勾选。于是「保存的数据变了、界面没变」。
**建议**：
1. 给每个槽位加一个 `epoch`（每次加载模板/关闭时 +1），key 变成 `ws_{i}_{epoch}_...`，天然隔离旧状态；
2. 或在 `_load_preset_into_slot` / 关闭时显式 `st.session_state.pop(key, None)`；
3. 关闭按钮改为「清空配置 + 重置相关 key」，并补一个确认（避免误删工作台布局）。

### UI-8
**问题**：在「数据管理 / 分析工作台 / 报告导出 / 估值备忘录」之间切换时，页面内容不会完整替换，会**残留上一页的图表 UI**。
**定位**：`bizlens/ui/app.py:15-42`（`st.sidebar.radio` + 分支渲染）。
**最可能原因**：各页面复用同名 widget key / 图表元素 key（`st.plotly_chart(..., key=f"ws_fig_{i}")`），切页后旧元素未被替换或状态串页。
**建议**：
1. 页面级 key 前缀（`data_*` / `ws_*` / `report_*`），确保跨页不重名；
2. 图表容器显式清空（占位符 + 每次重建），或改用 `st.container` 隔离；
3. 切页时清理本页 session 状态（例如记录 `st.session_state.page`，变化时清空页面专属 key）。

---

## 三、功能增强

### FEAT-1
**需求**：可以**任意组合「某公司的某个数据 + 某些数据」**成图，并在图上叠加相应的数据处理。

**现状**：已有「自由叠图」（`bizlens/ui/page_workspace.py:150-186`），支持按类别勾选任意序列、每序列独立频率（日/周/月/季）、左右轴、线/柱/面积，以及整体归一化（起点=100）。缺的是**数据处理管线**和**跨公司混搭**。

**期望能力**：
1. **序列级变换**（每条序列独立选择）：
   - 口径：TTM / 单季 / 累计 / 同比(YoY) / 环比(QoQ)
   - 平滑：MA(n) / 指数平滑
   - 形态：归一化(起点=100) / 对数 / 差分 / 累计
   - 极值：分位裁剪（winsorize）
2. **多公司叠加**：同一张图里放不同公司的同一指标（对比用）；
3. **左右轴自动建议**：量纲差异大时提示归一化或改轴；
4. **配置可保存**：现有「保存为模板」应能保存上述变换（`config.series[*].transform`）。

**实现建议**：把变换做成纯函数注册表（`bizlens/series/transforms.py`：`ttm / yoy / qoq / ma / normalize / log / diff / cumsum`），`get_series` 增加 `transforms: list[str]` 参数并按顺序应用；UI 用 `multiselect` 选择变换链，配置随模板落库。这样 UI-5/UI-6 也一并解决。

---

## 四、已确认可用（不是问题）

- 安装：Python 3.12 + `uv pip install -e ".[dev,ui]"` 可行，**127 tests passed**
- 数据：5 家公司的财报/行情/主营构成全部同步成功（财报 10.4 万行、行情 1.08 万行）
- `bizlens init / add / status / sync / ui` 均正常
- UI 在 `http://localhost:8501` 可访问（`/_stcore/health` = ok），四页面路由存在

## 五、复现命令（Windows）

```bat
cd /d <repo>
python -m venv .venv
.venv\Scripts\uv.exe pip install -e ".[dev,ui]" --index-url https://pypi.tuna.tsinghua.edu.cn/simple
.venv\Scripts\python.exe -m pytest -q

.venv\Scripts\bizlens.exe init
.venv\Scripts\bizlens.exe add 600036 600519 603605 002594 600900
.venv\Scripts\bizlens.exe sync
.venv\Scripts\bizlens.exe ui
```

> 若遇到 ENV-2，先设置 `TMP` / `TEMP` 到可写目录再执行 `sync`。

---

## 六、2026-12-14 第二轮反馈（M5.3 / 财报原件 / 启动器之后）

> 本机实测版本：`830ff1b` + 本轮修复；数据：5 家关注公司，财报原件清单 178 条。
> 6.1 为本轮已修复项，6.2 为仍未解决的剩余问题。

### 6.1 本轮已修复

| 编号 | 问题 | 根因 | 修复 | 文件 |
|---|---|---|---|---|
| R-01 | 折线图被柱状图遮挡（「折线在柱状图之后显示」） | Plotly 按图层类型固定 z-order，柱层画在折线层之上，`fig.data` 的添加顺序控制不了遮挡；旧「按 bar→area→line 顺序 add_trace」无效 | 每条 trace 设置 `zorder`（bar=0、area=1、line=2）；`legendrank` 改用配置原始序号 | `bizlens/charts/engine.py` |
| R-02 | 工作台插入图表后报错退出（每次 rerun） | 每次 `SCRIPT_STARTED` 生成新会话消息时都会读写 `~/.streamlit/machine_id_v4`；受限账户下 `C:\Users\hj\.streamlit` 不可写 → 事件回调 `PermissionError` → 前端收不到新会话消息 | 启动参数加 `--browser.gatherUsageStats=false`，关闭匿名统计，不再写 `~/.streamlit` | `scripts/win_launch.py` |
| R-03 | 双击 `BizLens.bat` 后一直显示 `python.exe` 控制台窗口 | 启动器把子进程从 `pythonw` 换回控制台子系统的 `python.exe`，只设了 `DETACHED_PROCESS` | 子进程改用 `pythonw.exe`；创建标志改为 `CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP` | `scripts/win_launch.py` |
| R-04 | 「📑 财报原件」页无法查看 PDF（列表正常、下载成功，预览区空白/一直 Loading） | 预览用 `<iframe src="data:application/pdf;base64,...">` 塞在 Streamlit 组件（sandboxed iframe）里；Chrome 禁止沙箱 iframe 中的原生 PDF 查看器，`data:` URI 还有大小限制 | 改用官方 `st.pdf()`（streamlit-pdf，组件内 PDF.js 渲染），旧版 Streamlit 回退原方案；ui 依赖新增 `streamlit-pdf>=2.0` | `bizlens/ui/page_filings.py`、`pyproject.toml` |
| R-05 | 更新后新增的内置模板（`PB估值分析`）和改名后的「价格vs营收」不出现 | 内置预设只在 `bizlens init` / 首次建库时播种，旧库不会随代码升级 | 已执行 `bizlens init` 更新为 11 个预设（含 PB估值分析）。**根治见 OPEN-2** | 数据操作 |

**验证**：`pytest -q` → 221 passed, 1 failed（失败项见 OPEN-1）；无头 Chrome 渲染确认折线位于柱层之上、`st.pdf` 能正常显示招商银行 2026Q3 报告；重启 UI 后 `ui_launch.log` 无 `PermissionError`。

### 6.2 剩余问题（待修复）

> **状态更新（2026-12-16）**：OPEN-1~7 已在第三轮修复（见第七节）；OPEN-8 仍待用户手工回归。

| 编号 | 问题 | 定位 | 建议 | 严重度 |
|---|---|---|---|---|
| OPEN-1 | Windows 上 `tests/test_filings.py::test_ui_filings_download_flow` 失败：`local_path` 存成 `reports\600900\...`（反斜杠），断言期望 `reports/600900/...`；`.db` 跨系统迁移时缓存路径也会对不上 | `bizlens/ui/page_filings.py:36`（`str(dest.relative_to(...))`）、`tests/test_filings.py:310` | 落库统一用 POSIX 分隔符（`.as_posix()`），读取时兼容两种 / 读取时归一化 | 中 |
| OPEN-2 | 更新版本后内置预设不自动升级：`ensure_db()` 在库已存在时直接 return，只有 `init` 才调 `seed_builtin_presets()`（该函数本身幂等，会自动升级内置模板并清理废弃项） | `scripts/win_launch.py:68-81`、`bizlens/ui/common.py:37-46` | 启动器/首次连接库时幂等调用播种（不覆盖用户模板） | 中 |
| OPEN-3 | Streamlit 弃用警告刷屏：`use_container_width` 30 处（`width="stretch"/"content"` 替代）；`st.components.v1.html` 仅作旧版回退保留 | `bizlens/ui/*.py`、`bizlens/ui/page_filings.py:120-126` | 批量迁移到 `width=`；用 `st.pdf` / `st.iframe` 取代组件 v1 | 低 |
| OPEN-4 | `st.pdf` 实际需要 `streamlit-pdf>=2.0`（其要求 streamlit ≥1.51），但 `pyproject.toml` 仍写 `streamlit>=1.35`；旧版 streamlit 下会回退到仍不可用的 data-iframe 预览 | `pyproject.toml` ui extra、`bizlens/ui/page_filings.py:116-126` | 提高 streamlit 下限（如 ≥1.51），或 README 注明；考虑移除失效回退 | 低 |
| OPEN-5 | 财报原件只能逐份点「获取原件」下载，无批量下载/进度/失败重试；清单较长（178 条）无搜索 | `bizlens/ui/page_filings.py` | 批量下载、失败重试、按报告期搜索（现有类型/年份筛选已可） | 低 |
| OPEN-6 | 环境可移植性：DSH/受限账户下 Python 子进程不能写 `%LOCALAPPDATA%` / 用户目录（TMP、pip/uv 缓存、streamlit 机器 ID 都受影响）；本次用 `TMP/TEMP` 指工作区 + 关 usage stats 规避，换环境仍可能踩坑 | 环境（非代码缺陷） | 启动器或 README 增加临时目录可写性探测与回退；pip/uv 缓存目录用环境变量指定 | 低 |
| OPEN-7 | 启动器 watchdog：浏览器 60s 内没连上（首次双击浏览器启动慢/被杀）会回收刚启动的 Streamlit；本轮自动化验证时复现过「服务刚起就退出」 | `scripts/win_launch.py:163-181`、`:252-253` | 首次连接宽限与空闲回收分开计时（如启动后前 N 分钟不回收，或首次连接成功后再开始计时） | 低 |
| OPEN-8 | Windows 端到端回归仍由用户手工完成（README 里程碑未勾选项）；本轮只验证了上述路径 | — | 按 README「Windows 试用走查清单」再走一遍 | 低 |

**本轮环境备注**：本机运行时需 `TMP=TEMP=G:\dsh_workspace\.tmp`；akshare 在 .venv 中为 1.18.88（新旧接口兼容层已存在，未用 1.20.x 回归）；streamlit 1.68.0 + streamlit-pdf 2.1.0；内嵌 PDF 预览依赖 `streamlit-pdf` 已安装到本机 .venv。

---

## 七、2026-12-16 第三轮修复（OPEN-1~7，Linux 侧实施）

> 基线：`fd3be72`（Windows 第二轮修复 R-01~R-05）。本轮修复后全量测试 **228 passed**。
> Windows 机器更新方式：`git pull` + `.venv\Scripts\pip install -e ".[dev,ui]"`（依赖下限变更）。

| 编号 | 修复 | 文件 |
|---|---|---|
| OPEN-1 | 缓存路径统一 POSIX：写入 `.as_posix()`；`filing_mark_downloaded` 与读取 (`_filing_dict`) 均把 `\` 归一为 `/`，旧库 Windows 反斜杠记录跨系统迁移后仍可定位缓存 | `bizlens/ui/page_filings.py`、`bizlens/storage/repository.py` |
| OPEN-2 | 启动即幂等播种：启动器 `ensure_db` 库已存在也执行迁移+播种（内置模板自动升级/清理废弃项，用户模板不受影响）；UI 侧新增 `ensure_builtin_presets()`（每进程每库一次），随侧边栏状态灯触发——双击启动或打开 UI 即完成预设升级，无需手工 `init` | `scripts/win_launch.py`、`bizlens/ui/common.py` |
| OPEN-3 | 30 处 `use_container_width=True` 全部迁移为 `width="stretch"`，弃用警告清零（测试输出验证） | `bizlens/ui/*.py`（5 个页面/组件文件） |
| OPEN-4 | ui 依赖下限提升 `streamlit>=1.51`（`st.pdf` 所需）；移除失效的 data-iframe 回退，预览统一 `st.pdf`（streamlit-pdf） | `pyproject.toml`、`bizlens/ui/page_filings.py` |
| OPEN-5 | 财报原件页新增：① 标题/报告期**搜索框**（与类型/年份筛选叠加）② **批量获取原件**：多选 + 进度条 + 已缓存自动跳过 + 单份失败不中断（失败明细提示，重新勾选失败项即重试） | `bizlens/ui/page_filings.py` |
| OPEN-6 | 启动器为 Streamlit 子进程探测临时目录可写性：系统 TEMP 不可写自动回退 `data_dir/tmp`（TMP/TEMP/TMPDIR 注入子进程环境）；README 补 pip/uv 缓存目录环境变量指引 | `scripts/win_launch.py`、`README.md` |
| OPEN-7 | 守护计时分离：浏览器**从未连上**时给 `startup_grace`（默认 5 分钟）不回收（容忍首次双击浏览器启动慢/被杀）；**曾连接成功**后再全关才按 `idle_grace`（默认 60s）倒计时回收 | `scripts/win_launch.py` |

**验证**：
- 全量 228 passed（新增：路径归一读写、守护启动宽限/超时回收、旧库内置预设自动升级（启动器+UI 两路）、搜索、批量下载成功/失败/重试/跳过）
- 真实库 `ensure_db` 幂等：11 预设不变、用户数据无损、filings 元数据不受影响
- Linux 实机冒烟（第二轮已做）：连接探测/守护回收行为符合预期

**剩余**：OPEN-8 Windows 端到端回归（用户手工，按 README「Windows 试用走查清单」；重点验证本轮：双击启动自动升级预设、批量下载、搜索、PDF 预览、关页面 60s 回收/启动宽限）。

---

## 八、2026-12-16 体验优化 OPT-1：估值参考线两组勾选框（v1.11）

**诉求（用户）**：分位线/方差线各是一组，不应让用户在下拉里逐条点选；勾「分位线」即显示全部 3 条分位线，勾「方差线」即显示均值±1σ 全部 3 条；控件形态用勾选框而非下拉框。经确认采用**仅两个组级勾选框**的最简形态（不保留单条细调）。

**实施**：
- `bizlens/charts/modules.py`：新增 `BAND_GROUPS`（quantile=p25/p50/p75，sigma=mean/sigma_up/sigma_dn）与组标签常量；引擎绘制逻辑零改动
- `bizlens/ui/page_workspace.py`：估值槽位配置区 6 条线 multiselect → 两个 checkbox「☑ 分位线 (25/50/75分位)」「☑ 方差线 (均值 ±1σ)」+ 统计窗口下拉（保持不动）；勾选变化即时写 config 重绘
- **旧模板部分勾选向上归整**：组内任一条开 → 整组视为开并写回 config（不丢已有可见线）；旧字符串 `both/quantile/sigma` 经 `normalize_bands` 天然兼容
- **存储不变**：`bands` 仍为 6 键布尔字典，不新增字段；换模板/关闭槽位沿用 epoch 机制隔离旧勾选状态，新勾选框以模板 config 为权威

**验证**：全量 **229 passed**（重写 PE/PS 两组勾选交互测试；新增部分勾选归整、旧字符串兼容+换模板勾选同步测试）；弃用警告保持清零。

**剩余**：随 OPEN-8 一并 Windows 手工走查（估值图勾选分位线/方差线整组显隐、加载旧模板归整行为）。

---

## 九、2026-12-17 体验优化 OPT-2：设计语言 + 总览首页（v1.12）

**诉求（用户）**：参考 VoltAgent/awesome-design-md 优化网站设计页面；经讨论选定 **Ramp 浅色记账本风**（财务产品原生气质、浅色适合看报表、Streamlit 还原度最高），全量实施；结构重设计本轮仅纳入**总览首页 + 导航分组**（工作台布局切换/财报主从布局/数据页 tab 化暂缓）。

**实施**（四批次，独立提交）：
- **批次1 设计权威+主题**：根目录 `DESIGN.md`（Ramp 原文保留 analyzedBy/source/license 署名 + BizLens 适配附录：三层落地/token 映射/字体替代/金融语义色例外/IA 定义）；`.streamlit/config.toml`（light、炭黑 primary `#1a1919`、白纸/暖石/发丝线、全站字重 400、6px 按钮/8px 卡片、石色侧边栏、表头石色、低饱和 chartCategoricalColors）；`.gitignore` 的 `config.toml` 收窄为根目录（放行主题配置入库）；`bizlens ui` 以项目根为 cwd 启动（任意目录启动均加载主题，不写全局 `~/.streamlit`）
- **批次2 图表语言**：`bizlens/charts/theme.py` 注册 `bizlens` plotly template（白底/发丝网格 `#e5e7eb`/系统字体栈/石色 hover/左对齐标题），替换 engine/modules 5 处 `plotly_white`；**金融语义色原样保留**（分位绿橙红、σ红绿、红涨绿跌）
- **批次3 结构+CSS**：`bizlens/ui/navigation.py` 分组导航注册表 + `request_nav` 深链；app.py radio → 分组按钮行（总览/分析/数据/输出），选中态 primary 由 CSS 还原 Ramp ex-app-shell-row（白底+卡片边框+3px 柠檬绿指示条）；新增 `page_overview.py`（公司指标卡三列网格 + PE 全历史分位徽章 + 去分析深链预选 ws_code + 同步全部复用数据页管线 + 估值信号表分位升序 + 最近同步日志 + 空态引导）；`bizlens/ui/theme.py` CSS 注入层（柠檬绿严格配给：主 CTA/导航指示/状态灯；metric 石色卡；eyebrow/分组标题；选择器最小化版本容错）
- **批次4 测试+文档**：24 处 radio 导航测试迁移至 `goto_page` helper；新增 test_design（主题 tokens/选项合法性/template/语义色/CSS 冒烟）+ test_overview（落地页/空态/徽章/深链/同步/切页清理）；README/REQUIREMENTS（FR-22、8.1/8.1b/8.9、决策记录）同步

**验证**：
- 全量 **241 passed**（229 基线不回退）
- 真实库副本全 6 页面冒烟：5 家公司 15 指标卡，徽章分位与既有分析一致（招行 PE 36% 中位）
- `streamlit config show` 确认主题从项目 `.streamlit/config.toml` 加载；真实服务启动 health ok
- 静态高保真 HTML 示例（`/tmp/opencode/bizlens_ramp_mockup.html`）先行供用户预览观感

**已知边界**：`st.pdf`/sortables 组件 iframe 内不受 CSS 影响（PDF 预览保持白底）；CSS 层跨 Streamlit 版本可能漂移，核心观感靠 config+template 两层稳定 API 兜底。

**剩余**：随 OPEN-8 一并 Windows 手工走查（新增走查项 1/2：总览深链/同步全部、主题观感与字体回退）。

---

## 十、2026-12-18 Windows 实测：同步公司信息时 UI 退出（“崩溃”）

**现象**：v1.12 更新后在页面点「同步全部 / 一键同步全部」，akshare 进度条正常输出，数十秒后页面断连、Streamlit 进程消失（health down）；`data/ui_launch.log` 没有任何 Traceback，最后一行停在第二个进度条 0%。

**根因**：`scripts/win_launch.py` 的 watch 守护用 `netstat -ano -p tcp` 探测浏览器是否还连着；**Windows 上 `-p tcp` 只列 IPv4 连接**，而浏览器访问 `http://localhost:8501` 时 Chrome 优先连 `[::1]`（IPv6）。于是守护进程一直看到“0 个连接”：启动时 127.0.0.1 的健康探测把 `ever_connected` 置真，之后 60 秒（`ui_idle_grace`）没有可见连接 → `_stop_service(proc)` 把正在同步的 Streamlit 杀掉。同步越久越容易被误杀，表现为「一同步就崩溃」。

**修复**：`has_client_connections()` 改为 `netstat -ano`（同时输出 IPv4/IPv6，解析器本来就支持 `[::1]:port` 形式）。
**回归测试**：新增 `test_has_client_connections_probe_covers_ipv6`（断言命令为 `netstat -ano`，且 IPv6 ESTABLISHED 能识别）。实测仅 IPv6 连接到 8501 时 `has_client_connections(8501) == True`；重启 UI 后健康检查 ok；`tests/test_win_launch.py` **25 passed**。

**与 OPEN-7 的关系**：OPEN-7 修的是启动阶段宽限（5 分钟内不回收），这次是探测层漏掉 IPv6，二者叠加造成「运行中误杀」。Linux/macOS 路径读 `/proc/net/tcp` + `tcp6`，本来已覆盖 IPv6。

---

## 十一、2026-12-18 时间窗口交互重构（v1.13）

> **v1.14.0 更新**：本节「子图时间窗口」机制已被推翻移除（用户要求统一年限控制）——全局顶栏范围为唯一权威，见第十三节。顶部起/止日期（默认近8年）保留。

**诉求（用户）**：各子图的「统计窗口」是无用的，点了之后时间不会改变。逻辑应为：子图没有设定时使用最外层的时间配置；最外层不需要下拉框，可直接调整时间跨度，默认 8 年，所有图开启就是默认 8 年；子图调整后按子图的配置。

**实施**：
- **顶部**（`page_workspace._top_bar`）：移除「范围」下拉框（近1年/近5年/近8年/全部/自定义），改为「起 / 止」两个日期输入直接调整时间跨度；默认今天往前 8 年 ~ 今天；清理旧会话残留的 `ws_range`；起始晚于结束时按结束日处理。
- **子图时间窗口**（`_slot_time_control`，所有槽位通用：估值模块与自由叠图）：下拉选项「跟随顶部（默认）/ 近1年 / 近3年 / 近5年 / 近8年 / 全历史 / 自定义」；选「自定义」显示起止日期。配置写入 `config["time_window"]` + `time_start`/`time_end`，随模板与工作台布局保存；切回「跟随顶部」时清理这些字段。
- **生效逻辑**（`_resolve_slot_range`）：未设置 → 用顶部范围；设置了相对窗口/全历史/自定义 → 用子图配置。图表渲染、描述统计均使用子图生效范围；plotly key 随范围变化以重置前端缩放。
- **移除估值「统计窗口」**：删除 PE/PS/PB 模块的 `window` 下拉、`_VALUATION_LABELS` 与 `_valuation_bands` 的 window 裁剪；参考线统计改为基于本图实际显示的时间段。内置 PE/PS/PB 预设去掉 `window` 字段（启动幂等播种自动升级）。
- **测试**：`test_range` 重写为顶部日期输入/子图窗口继承与覆盖/自定义/切回清理/`_resolve_slot_range` 语义；`test_charts` 参考线跟随显示范围（旧 `window` 字段不再生效）；`test_ui` 子图窗口下拉。全量 **244 passed**。

**边界说明**：旧模板遗留的 `window`（统计窗口）/ `range` 字段被忽略（UI 传入显式范围优先）；报告导出页仍保留自己的范围下拉（本轮未改）。

---

## 十二、2026-12-18 黑色 cmd 窗口持续闪现

**现象**：UI 运行期间有一个进程一直在跑，并且黑色控制台窗口大约每 2 秒闪一下。

**根因**：启动器的 watch 守护（`scripts/win_launch.py: watch_until_idle → has_client_connections`）每 2 秒调用一次 `netstat -ano` 探测浏览器连接；启动器进程是 `pythonw`（GUI 子系统，无控制台），而 `netstat.exe` 是控制台程序，`subprocess.run` 未传 `creationflags` → Windows 为每次探测新建一个可见控制台窗口（conhost），表现为 cmd 黑框不停闪现。

**修复**：`netstat` 子进程加 `creationflags=0x08000000`（`CREATE_NO_WINDOW`）。探测逻辑不变（仍每 2 秒检查、仍走 IPv6 修复后的 `netstat -ano`）。回归测试 `test_has_client_connections_probe_covers_ipv6` 增加 `creationflags` 断言。
**验证**：实测新启动的 `netstat` 仍有执行，但 `MainWindowHandle=0`、无 conhost 子进程；UI 健康检查 ok；`tests/test_win_launch.py` 25 passed。

**说明**：常驻的 pythonw 进程是启动器的守护进程（页面关闭 60 秒后自动退出），属设计行为；闪窗来自它每 2 秒拉起的 netstat，现已隐藏。

---

## 十、2026-12-21 体验优化 OPT-3：总览重构信号主表（v1.12.1）

**诉求（用户）**：总览公司卡 metric 标签/分位徽章在窄列被截断出省略号（`股息率TTM(%…`、`PE 全历史分…`）；
且卡片网格不扩展——公司增多后卡片墙杂乱。讨论定稿：**总览 = 信号主表**（KPI strip + 可排序/搜索主表 + 行内深链），卡片全移除。

**根因**：`st.metric` label 内置单行 nowrap+ellipsis；卡占页宽 1/3 再切 3 列 → 每 metric ~90px，中文长标签必截断；
徽章长文案同病；卡内 PB 分位 caption 与信号表重复。病根是信息密度而非 CSS。

**实施**：
- `page_overview.py` 重写：KPI strip 四张全宽短标签 metric（关注公司/低位信号/高位信号/同步失败(7天)，help tooltip 承载口径）；
  搜索框 `ov_search`（代码/名称子串）；主表列 公司/PE(TTM)/PE分位/信号(文字)/PB/PB分位/股息率TTM/行情至/操作，
  默认 PE 分位升序、`column_config` 数值格式化、表头可重排；「操作」= `LinkColumn` href `?goto={code}`；
  搜索无结果兜底 info；空态/同步全部/同步日志保留
- `app.py`：db_ready 后消费 `st.query_params["goto"]`（校验关注清单）→ 预选 `ws_code` + `_switch_to` 工作台 + rerun；先清参数防重复触发
- `theme.py`：删除 `.bl-badge*` 无用 CSS
- 测试：`test_overview.py` 重写 7 例（落地+KPI 标签/空态/KPI 值+排序+链接列/搜索过滤+无匹配/ query-param 深链+非法代码/同步管线/切页清理）

**验证**：全量 245 passed（244 基线不回退）；真实库副本冒烟（KPI/主表排序/搜索/深链消费清参数）。

**剩余**：随 OPEN-8 Windows 手工走查（走查项 1 已更新为主表形态）。

---

## 十一、2026-12-21 体验优化 OPT-4：总览纯表格 + 财报预览增强（v1.12.2）

**诉求（用户）**：① 总览不需要卡片视图，只要表格；② 财报 PDF 默认显示放大、右上角支持扩展全屏；
③ 报表原件显示页下方直接有财务三表原始文件页，方便快速查看。

**实施**：
- 总览：KPI strip 四卡移除；低位/高位计数并入状态行 caption，近 7 天同步失败仅非零时追加提示；
  页面 = 状态行 + 搜索 + 信号主表 + 同步日志（纯表格）
- 财报原件：`st.pdf` 默认高度 800→1000（key=fr_pdf）；操作行右上「⛶ 全屏」→ `fr_full` 会话态，
  全屏模式仅渲染 退出按钮 + caption + height=1500 大 PDF + 隐藏侧边栏/顶栏 CSS（渐进增强）；
  筛选/报告选择沿用 session 值（`_apply_filters` 复用），「✕ 退出全屏」还原列表视图；
  切页清理 fr_ 前缀自动覆盖 fr_full
- 三表速览：新增 `Repository.financial_items_for_period(code, period)`；PDF 下方三 tab
  （资产负债表/利润表/现金流量表）列 中文科目(item_label)/原始代码/金额(元)，height=420；
  该报告期无数据 → 引导 `bizlens sync`
- 测试：总览断言改纯表格（metric=0 + 状态行计数）；新增全屏进出（CSS/退出/还原）与三表 tab
  （标签/科目中文/金额/无数据引导）2 例

**验证**：全量 247 passed（245 基线不回退）；真实库副本冒烟。

**剩余**：随 OPEN-8 Windows 手工走查（走查项 1/4 已更新）。

---

## 十二、2026-12-21 图表可读性修复 OPT-5：多色相色板 + 堆叠柱 hover 降噪（v1.12.3）

**诉求（用户）**：① 绘图全是黑色的线和框图，叠图同色无分辨力；② 多柱状图鼠标悬停弹出大量标签数据，悬浮框盖住图表无法查看。

**根因**：
① `COLORWAY` 旧 6 色（#1a1919/#7a746c/#a89f91/#5b6770/#8a8580/#4a5560）全为中性炭黑/灰/石灰系，
色相差为零——DESIGN.md 附录 4 写的是「低饱和**多色相**」，实现成了「低饱和零色相」；
且 6 色不够主营构成 top8+其他 9 段，同图循环复用；堆叠柱段间无分隔线。
② 堆叠柱模块 `hovermode="x unified"` 把同一期**全部柱段**的标签+数值堆进一个悬浮框（最多 9 段），框体巨大遮挡图表。

**实施**：
- `charts/theme.py`：COLORWAY 换 10 色真多色相低饱和色板——炭黑主序列（Ramp token 不变）+
  黛蓝 #4e6e9e/陶土 #b07048/松石 #4a8a84/黛紫 #8f6b9e/橄榄 #7a8c4a/赭金 #b09a5a/玫瑰灰 #b07a8a +
  青灰/暖灰中性兜底；覆盖 9 段不复用
- `charts/engine.py` + `charts/modules.py`：全部 Bar trace 加白色发丝描边（marker.line 白 0.5px），堆叠段间/分组柱间可分辨
- hover 降噪：主营构成/科目结构（堆叠柱）改 `hovermode="closest"` 只显悬停段（主营构成加 %{y:.1f}% 格式）；
  自由叠图柱序列 >4、多公司对比序列 >6 时自动退化 closest；少序列折线叠图保留 unified 对照价值
- 金融语义色（分位绿/橙/红、σ 红/绿）不受影响（显式指定，不走 colorway）
- DESIGN.md 附录 4 色板定义同步更新
- 测试：新增 4 例（色板多色相/≥9 色/无重复/炭黑首位、柱白描边、堆叠柱 closest+customdata 保留、hover 护栏按序列数）

**验证**：全量 251 passed（247 基线不回退）；真实库副本冒烟——营收现金流趋势 3 线/多公司对比 5 司/主营构成 6 段
色相各不相同（chroma 51~104），主营构成与科目结构 hovermode=closest，折线叠图保持 unified；
HTML 样本导出 /tmp/opencode/bl_colors/；局域网服务重启（PID 336663）回环/172.168.1.100 均 200。

**剩余**：随 OPEN-8 Windows 手工走查（新增走查项：叠图色相分辨、堆叠柱悬停单段显示）。

---

## 十三、2026-12-22 工作台纵向重构（v1.14.0）

> **v1.14.1 更新**：本节「图1 三行子图同时显示」与「第 4 槽预留空位」已被用户反馈推翻——图1 改浏览器式选项卡单指标切换、预留空槽改底部横向「＋ 添加图表」按键，见第十四节。

**诉求（用户）**：① 不要四方格排列，从上到下顺序排列；② 统一使用一个年限范围和屏蔽年限控制；③ 打开默认显示三图：PE/PS/PB 走势（均值差分和分位线用勾选框选择，默认均值差分）、市值（每周五采样）+ 公司业务营收（按季度 TTM）、现金流负债情况（按财报季度可点选切换，相同项目同类型合并方便观察）。

**决策变更**（推翻旧决策，REQUIREMENTS §10 已同步修订）：
- 「同屏最多 4 张 2×2 工作台」→ **纵向全宽排列**（仍最多 4 张，第 4 槽留空可自由添加）
- 「子图可覆盖时间窗口」（v1.13）→ **移除**，全局顶栏范围为唯一权威；旧模板/布局残留 `time_window`/`time_start`/`time_end` 渲染时忽略、恢复布局时清理
- 「每图独立屏蔽、随模板保存」（FR-17 旧语义）→ **全局数据屏蔽**（会话态 `ws_exclude`，切页保留），统一作用于所有图的绘图与参考线统计；不落单图配置、不随模板保存
- 「均值差分」= 现有方差线组（均值±1σ）；估值三线走势默认勾选 sigma（单指标 PE/PS/PB 图仍默认 both）

**实施**：
- `charts/modules.py` 新增两模块：
  - `valuation_trio`：PE(TTM)/PS(TTM)/PB(归母) 三行共享 X 轴子图（量纲不同不归一化叠画），各自独立参考线；`_clip_range` 空序列守卫（无 balance 数据时 PB 序列为空 RangeIndex，与 Timestamp 比较会抛 TypeError）
  - `cashflow_debt`：左现金流（三大净额**单季口径** `to_single_q` + 期末现金）/ 右负债（期末余额）横向柱；**槽位化合并**公司无关——每槽给候选科目按序取首个有数据项，汇总项（NOTE_ACCOUNTS_PAYABLE/TOTAL_OTHER_PAYABLE）与明细互斥防双重计算；银行/非银自适应（客户存款/向央行借款/拆入资金/同业存放/卖出回购/应付存单）；`config["period"]` 季度点选，hover 显示合并成员中文科目
- `storage/repository.py` 新增 `financial_periods(code)`（去重报告期降序，季度下拉选项）
- `charts/presets.py`：内置预设 11→14（估值三线走势/市值与营收/现金流与负债），幂等播种自动升级旧库
- `ui/page_workspace.py`：纵向渲染；`_default_slots` 打开默认三图；`_global_exclude_panel` 全局屏蔽管理；删除 `_slot_time_control`/`_resolve_slot_range`/`_exclude_panel`；季度下拉 key 随公司/范围变化重建（防旧选中值不在新选项）；plotly key 追加屏蔽段数
- `ui/app.py`：`ws_exclude` 加入切页保留 key
- `series/grouping.py`：补银行科目中文标签（吸收存款/向央行借款/拆入资金/同业存放/卖出回购/应付同业存单等）+ TOTAL_OTHER_PAYABLE/OTHER_LIAB/END_CASH
- 测试：新增 `tests/test_workspace_v2.py` 7 例（三线默认σ/分位切换 18 条参考线/合并+单季口径+季度切换/汇总明细互斥/默认三图布局/三线勾选框/季度下拉）；旧测试改造（子图窗口→全局范围唯一权威、单图屏蔽→全局屏蔽、预设数硬断言 11→`len(BUILTIN_PRESETS)`）

**验证**：全量 **258 passed**（251 基线不回退 + 净增 7）；真实库 5 公司（600900/600036/600519/002594/603605）×3 默认图冒烟全通过；数值核对——长电 2026Q3 单季经营净额 162.15 亿 =（403.43−241.28）亿累计差、有息负债 2832.24 亿与 DB 五科目求和一致；招行自动出现「客户存款」组（11.36 万亿）且同业负债入有息负债。

**剩余**：随 OPEN-8 Windows 手工走查（新增走查项：默认三图纵向呈现、全局屏蔽联动、现金流季度切换）。

---

## 十四、2026-12-22 工作台动态槽位 + 估值选项卡（v1.14.1）

**诉求（用户，对 v1.14.0 的两点修正）**：① 不需要预留空槽（原第 4 槽），只留一个**横向的带 + 的 UI 按键**，点击后创建新图；② 图① PE/PS/PB **不是同时显示**——图内用类似浏览器顶端页面的**选项卡**选择显示。

**实施**：
- **动态槽位**（`page_workspace`）：`ws_slots` 由定长 4（含 None 预留）改为变长列表；`render` 遍历实际槽位，底部全宽「＋ 添加图表」按键（`ws_add_chart`）点击 append 一个待创建槽（None → 选模板/自由叠图选择器，可「× 取消」）；「× 关闭」改为 `_remove_slot` 从列表 pop（不再置 None 占位），后续槽位索引前移统一提升 epoch + 清理编辑态防 widget 状态串位；上限 `_MAX_SLOTS` 4→6（纵向滚动不受同屏约束），达上限按键隐藏并提示
- **布局保存/恢复**：保存过滤待创建空槽；恢复过滤旧布局 None 预留 + 截断到上限 + 清理子图窗口/单图屏蔽残留
- **估值选项卡**：删 `valuation_trio` 三行子图模块，新增 UI 层 `valuation_tabs`——`st.tabs(["PE(TTM)","PS(TTM)","PB(归母)"])` 内分发既有单指标模块 `pe_valuation`/`ps_valuation`/`pb_valuation`；参考线两组勾选框在选项卡上方三 tab 共用（默认方差线）；内置预设「估值三线走势」更名「估值走势」（`seed_builtin_presets` 自动清理旧内置）
- **空序列守卫**：`_clip_range` 回归并用于 `ps_valuation`/`pb_valuation`（无法计算时返回空 RangeIndex 序列，与 Timestamp 比较抛 TypeError——选项卡让 sparse 数据也触达 PS/PB 路径，原单指标内联裁剪无守卫）
- 测试：`test_workspace_v2` 删 2 例三线子图、新增 5 例（预设升级清理/选项卡渲染/勾选默认σ/添加-关闭流/取消/上限）；`test_charts` 遍历预设跳过 UI 层 `valuation_tabs`

**验证**：全量 **261 passed**（258 基线不回退 + 净增 3）；真实库 5 公司 × PE/PS/PB 三 tab 冒烟全通过（各 1 估值线 + 3 条σ参考线），旧内置「估值三线走势」确认清理、「估值走势」播种正确。

**剩余**：随 OPEN-8 Windows 手工走查（走查项更新：默认三图无空槽、底部＋添加、图1 选项卡切换）。

---

## 十五、2026-12-22 总览市场温度计 + 高低估 σ 口径（v1.15.0）

**诉求（用户）**：① 概览界面接入整个 A 股市场的市盈率数据，带一个选项可选定是否去除银行数据；② 同时加上平均线和标准差的线；③ 之前的高低估数据也要改——使用的是**标准差不是方差**。

**数据源调研（仅 akshare 约束）**：
- 乐咕 `stock_a_ttm_lyr`：2005 起长历史，但匿名权限仅**月频**，等权平均/中位数口径，**无剔除银行**（等权下银行 45/5000+ 家影响 <1%）；页面 JS 与 API 探测确认无剔除银行 marketId
- 巨潮 `stock_industry_pe_ratio_cninfo`：行业市盈率含**总市值/净利润/纳入计算公司数**，二级行业聚合可得真·剔除银行（排除 J66 货币金融服务）；**历史约 2023-06 起**（实测 2023-05 空、2023-06 有），日频每天 1 请求；静态 PE 口径
- 中证全指 000985（`stock_zh_index_value_csindex`）：仅最近 20 天，不够
- **用户拍板**：巨潮聚合 + 加权 PE 主口径 + ±1σ 阈值 + 分位列移除

**实施**：
- `storage/models.py` + 迁移 **0006**：`market_pe` 表（date 主键，pe_all/pe_ex_bank 双口径同行 + n_all/n_ex_bank），旧库自动升级
- `sources/akshare_source.py`：`aggregate_market_pe` 纯函数（二级行 Σ总市值÷Σ净利润，剔 J66；一级行不参与防双重计算；空表/零分母 → None）+ `market_pe(date)`（空响应 ValueError 视为非交易日跳过）+ `trade_dates()`（新浪交易日历，实例缓存）；`DataSource` 协议扩展
- `pipeline.py`：`sync_market_pe`——首次**月末交易日采样**回填（2023-06 起，约 43 请求）+ 当月逐日；此后每日增量（last_date 之后）；日志 code=MARKET/data_type=market_pe；失败记日志后抛出
- `storage/repository.py`：`market_pe_upsert`（无 code 维度按日期 upsert）/`market_pe_rows`/`market_pe_last_date`；summary 计数加 market_pe
- `charts/modules.py`：`market_pe_figure`（主线 + 均值灰点线/±1σ 红绿点划线，单点 σ=0 只画均值，空序列 ValueError）；**`_BAND_GROUP_LABELS["sigma"]`「方差线」→「标准差线 (均值 ±1σ)」**（工作台勾选框标签随动）
- `ui/page_overview.py`：状态行下新增「🌡️ 全 A 市场市盈率」段（剔除银行 toggle `ov_ex_bank` + 更新/同步市场数据按钮 + 图 + 口径 caption）；**信号改 σ 口径**：`_valuation_snapshot` 返回 (当前值, σ偏离)，`_signal_word` < −1σ 低位 / > +1σ 高位；主表 PE分位/PB分位 → **PEσ偏离/PBσ偏离**，默认 σ偏离升序；状态行低/高位计数同改 σ；「同步全部」走 `_run_sync(with_market=True)`
- `ui/page_data.py`：`_run_sync` 加 `with_market` 开关，一键同步全部附带市场 PE（同步选中不附带）
- 术语：`page_workspace` 注释/文档字符串「方差线」→「标准差线」；测试内注释与用户预设名同步更名
- 测试：新增 `tests/test_market_pe.py` **18 例**（聚合双口径/空表零分母/无银行 NaN、仓储 upsert 去重、月末采样 BVA/首次回填/增量/最新零查询/失败日志、图表参考线/单点/空表、UI 图+开关/空态同步/剔银行全缺警告、σ 边界 BVA/术语/切页复位）；`test_overview` 适配 σ 列与 with_market；AppTest PlotlyChart `.value` 不反序列化 figure → 从 `proto.spec` JSON 断言

**验证**：全量 **279 passed**（261 基线不回退 + 净增 18）；真实库副本回填 **57 行**（2023-06-30~2026-12-21，当日巨潮未更新正确跳过），2026-12-18 含银行 **18.21**/剔银行 **23.04** 与接口直查一致；总览图 57 点 + 3 参考线（均值 17.65 / +1σ 19.86 / −1σ 15.44），剔银行开关切换正常；5 公司 σ 信号主表排序正确（珀莱雅 −1.51σ 低位，其余中位）；工作台勾选框标签「标准差线 (均值 ±1σ)」确认。

**剩余**：随 OPEN-8 Windows 手工走查（新增走查项：总览市场温度计/剔除银行开关/市场数据同步、σ 信号列、标准差线标签）。
