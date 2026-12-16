# BizLens

> 业务透镜 · A 股上市公司财报与业务分析工具

抓取公开数据 → 本地 SQLite 增量存储 → 指标/业务分析 → 交互式图表。
**CLI 管数据，UI 做分析**（UI 已交付：四图工作台 · 自由叠图 · 模板库 · 报告导出 · 估值备忘录）。

📄 **[项目需求规划 v1.7](docs/REQUIREMENTS.md)**（含 UI 设计稿 · 自由叠图 · 四图工作台 · 模板库 · 数据屏蔽 · PS 估值 · 估值备忘录 · 科目合并方案 · 股息率/量价 · 数据 export）

## 快速开始

```bash
# 环境: Python 3.10 ~ 3.13 (推荐 3.12; 3.14 部分依赖尚无预编译轮子)
python3 -m venv .venv
.venv/bin/pip install -e ".[dev,ui]"     # Windows: .venv\Scripts\pip

# 三条命令落库
.venv/bin/bizlens init                   # 一键建库 (data/bizlens.db) + 11 个内置图表预设 + 内置科目合并方案
.venv/bin/bizlens add 600900 000651      # 添加关注公司
.venv/bin/bizlens sync                   # 增量抓取: 财报/行情估值/主营构成/财报原件清单

# 启动分析 UI (自动打开浏览器 http://localhost:8501)
.venv/bin/bizlens ui
```

## Windows 试用指南（新机器从零开始）

> 适用：全新 Windows 10/11 + Chrome。全程命令行用 **cmd 或 PowerShell** 均可，无需改执行策略。

```bat
:: 1. 安装 Python 3.12 (python.org 下载, 安装时勾选 "Add python.exe to PATH")
::    支持 3.10~3.13; 勿用 3.14 (部分依赖尚无 cp314 预编译轮子, pip 会长时间解析回溯)
python --version

:: 2. 获取代码 (二选一)
git clone https://github.com/namecaden/BizLens.git
::    或 GitHub 页面 Download ZIP 解压
cd BizLens

:: 3. 虚拟环境 + 安装 (含 UI 与拖拽组件依赖)
python -m venv .venv
.venv\Scripts\pip install -e ".[dev,ui]"
::    网络慢可加镜像: -i https://pypi.tuna.tsinghua.edu.cn/simple
::    推荐 uv (快一个量级): pip install uv 后改用
::      .venv\Scripts\uv pip install -e ".[dev,ui]"

:: 4. 建库 + 数据 (二选一)
::    A. 全新拉数据 (约几分钟, 取决于公司数量)
.venv\Scripts\bizlens init
.venv\Scripts\bizlens add 600900 600036 600519 002594
.venv\Scripts\bizlens sync
::    B. 沿用旧机器数据: 把旧机器 bizlens export 生成的快照
::       拷到本仓库 data\bizlens.db (data 目录不存在就新建), 然后直接跳到第 5 步

:: 5. 启动 (二选一, 均自动打开浏览器)
.venv\Scripts\bizlens ui
::    或双击仓库根目录的 BizLens.bat (无黑窗; 首次会自动建库)
::    想要桌面图标: 双击 CreateDesktopShortcut.bat 生成桌面快捷方式
```

**双击启动（`BizLens.bat`）的重复打开逻辑**：
- **服务已在运行**（哪怕浏览器页面已关掉）→ 只重新打开浏览器页面，不会启动第二个实例
- **连点双击** → 互斥锁保证只启动一个服务，浏览器只开一个标签页
- **网页全部关闭但服务还在** → 启动器守护进程在宽限期（默认 60 秒）后自动结束服务，
  不留无控制台的后台残留；宽限期内重开页面则继续服务。
  **首次连接宽限**：浏览器还没连上过（启动慢/被杀）时，前 5 分钟不回收，避免误杀刚起的服务。
  可在 `config.toml` 的 `[ui] idle_grace` 调整空闲秒数，设 `0` 关闭自动回收（服务常驻）
- **版本升级后内置模板自动就位**：双击启动/打开 UI 即幂等播种（新增/更名的内置预设自动升级、废弃项清理，用户模板不受影响），无需手工 `bizlens init`
- 启动日志：`data\ui_launch.log`；启动失败会弹系统对话框提示
- 命令行 `bizlens ui` 方式不受影响（前台运行，Ctrl+C 退出）

**试用走查清单**（建议按序体验）：
1. 数据管理页：库状态卡片 / 添加公司 / 一键同步 / 同步历史
2. 财报原件页：选公司 → 年报/半年报/季报清单 → 点「获取原件」内嵌预览 PDF（自动缓存，离线可看）
3. 分析工作台：加载内置模板（11 个）→ 顶部切换公司看四图联动 → 自由叠图勾选「股息率TTM」「成交量」等新序列
4. 科目合并：加载「资产负债结构」→ [编辑分组] → 拖拽科目入组 → 保存方案 → 换公司套用
5. 数据屏蔽：给图表添加/移除屏蔽时间段
6. 估值备忘录：公司类型速查 / 关注清单 PE/PS/PB/股息率速览
7. 报告导出：生成 MD 报告 + 交互图表 HTML 下载
8. 命令行：`bizlens status` 检视、`bizlens export --csv` 导出快照

**常见问题**：
- **浏览器没自动打开**：手动访问 http://localhost:8501
- **端口被占用**：`config.toml` 里 `[ui] port = 8502`（参考 `config.example.toml`）
- **同步偶发失败**（东财接口抖动）：重跑 `bizlens sync` 即可，增量更新不重复；股息率/量价补充失败不阻塞主数据，原因见同步历史
- **sync 财报全部失败 `unable to open database file`**：系统临时目录（`%TEMP%`）不可写所致。新版已自动回退到数据目录兜底；若仍失败，先 `set TEMP=D:\tmp` 与 `set TMP=D:\tmp`（可写目录）再重试
- **受限目录建库失败**（公司域控重定向目录等，报拒绝访问/Win32 5）：把仓库放到用户可写目录（如 `D:\code\`）再执行
- **受限账户 pip/uv 缓存不可写**：用环境变量把缓存指到可写目录，如 `set PIP_CACHE_DIR=D:\code\.pipcache`、`set UV_CACHE_DIR=D:\code\.uvcache`；运行时临时目录同理 `set TMP=D:\code\.tmp` 与 `set TEMP=D:\code\.tmp`（双击启动器已自动探测并回退到 `data\tmp`，命令行方式需手动设置）
- **pip 安装慢/超时**：加清华镜像（见上）；若 CPU 高但长时间无日志，是依赖解析回溯而非下载（`pip -v` 可区分），推荐改用 `uv pip install`
- **GBK 控制台 emoji 报错**：新版 CLI 已自动切 UTF-8 输出；旧版可 `set PYTHONUTF8=1`
- **所有命令在仓库根目录执行**（数据目录默认相对路径 `data/`）

## UI 使用（分析工作台）

1. **数据管理页**：库状态卡片 / 关注清单增删 / 一键同步 / CSV·Excel·JSON 导入（来源标记 manual）/ 同步历史
2. **分析工作台**：2×2 最多 4 张图同屏；顶部切换公司/范围（近1年/近5年/近8年/全部/自定义，默认近8年）→ 四图实时联动重渲染（一键换公司）
   - 空槽位选内置模板（11 个）或「自由叠图」
   - 自由叠图：按类别勾选任意序列（行情/财务科目/计算指标/主营构成/合并科目），每序列独立设频率（日/周周五/月/季）、左右轴、线柱样式；支持归一化（起点=100）；勾选即渲染
   - 满意的组合「保存为模板」→ 任何公司一键套用；整个工作台布局可命名保存/恢复（随 .db 迁移）
   - 每张图附描述统计（最大/最小/均值/当前/历史分位）
   - **数据屏蔽**：每图独立添加/移除屏蔽时间段，配置随模板保存
   - PE/PS/PB 估值图默认单轴单序列 TTM 估值线（可勾选叠加收盘价/PE静），参考线为**两组勾选框**：☑ 分位线（25/50/75分位）/ ☑ 方差线（均值±1σ），勾一组即整组显示（旧模板部分勾选自动归整为整组），统计窗口全历史/近5年/近3年；PS/PB 自算 point-in-time（无未来函数），PB 为银行/保险/券商主锚
   - **股息率与量价（v1.7）**：行情序列新增 股息率TTM(%)（分红明细自算，含中期+年度多次分红）/ 开高低 / 成交量 / 成交额 / 换手率，中文标签显示；计算指标新增「ROE(归母年化)」
   - **金融行业提示（v1.7）**：选中银行/保险/券商时自动提示估值锚（银行→PB+股息率，避免误用 PE/PS）
   - **科目合并（拖拽分组）**：「资产负债结构」图点[编辑分组] → 图旁拖拽面板把繁多科目（现金/负债等）拖入组桶合并，组名自定义、点组名看成员；保存为公司无关方案，换公司直接套用（虚拟聚合，原始数据不变，缺失科目按 0 提示）；拖拽组件异常可勾选点选模式兜底
3. **财报原件页（v1.9）**：关注公司的财报公告清单（巨潮资讯官方披露，年报/半年报/一季报/三季报，自动过滤摘要/英文版）；类型/年份筛选 + 标题/报告期搜索；选中报告一键「获取原件」→ 内嵌 PDF 预览（st.pdf）+ 下载到本地；**批量获取**：多选 + 进度条 + 已缓存跳过 + 失败明细可重试；原件缓存于 `data/reports/{code}/`，之后离线可看；也可跳转巨潮原文页在线查看。清单随 `bizlens sync` 增量抓取（首次近 8 年）
4. **报告导出页**：单公司 Markdown 分析报告 + 关联交互图表 HTML，一键下载
5. **估值备忘录页**：公司类型 → 估值方式速查（银行看 PB / 比亚迪看 PS / 茅台看 PE…）、通用估值方法手册（PE/PS/PB/PEG/EV-EBITDA/股息率/DCF/历史分位法）、实战注意事项、关注清单 PE/PS/PB/股息率TTM 实时速览

## CLI 命令

| 命令 | 功能 |
|------|------|
| `bizlens init` | 一键建库 + 迁移到最新 schema |
| `bizlens status` | 检视数据库：版本、数据量、覆盖区间、最近同步记录 |
| `bizlens add / remove / list` | 关注清单管理 |
| `bizlens fetch 600900 [--type financial\|quotes\|segments\|filings]` | 抓取指定公司/类型（filings=财报原件公告清单） |
| `bizlens sync [--code 600900]` | 增量更新（默认清单全部，重复运行只追加/修正） |
| `bizlens export [--dest 路径] [--csv]` | 数据快照导出（换机迁移；WAL 下无需停 UI；可选附三表 CSV） |
| `bizlens ui` | 启动 Streamlit UI，自动打开浏览器（数据管理 / 四图工作台 / 财报原件 / 报告导出 / 估值备忘录） |

## 换机器 / 多机开发

- **代码与文档**走 git；**数据库文件不入 git**（`data/` 已 gitignore）
- 场景 A（重建）：新机器 clone → `pip install -e ".[dev,ui]"` → `init` → `add` → `sync`
- 场景 B（拷库，推荐）：旧机器 `bizlens export` 生成一致快照（`data/export/bizlens_日期.db`）→ 拷到新机器 `data/bizlens.db` 即用；
  schema 版本随库走，软件启动自动检测并迁移升级
- 数据目录可配置：`config.toml` 的 `data_dir` 或环境变量 `BIZLENS_DATA_DIR`
  （参考 `config.example.toml`）
- **财报原件 PDF** 缓存于 `data/reports/`，不入 .db（避免库膨胀）：连同 `data/` 目录整体拷贝即离线可看；
  只拷 .db 也不影响——公告元数据随库迁移，点「获取原件」按官方直链自动重新下载

## 开发

```bash
.venv/bin/python -m pytest -q            # 单元测试 (不依赖网络)
```

架构分层：`core`（描述统计）/ `metrics`（指标注册表+自定义）/ `series`（统一取数+重采样）/
`sources`（akshare 适配器）/ `storage`（仓储+迁移）/ `charts`（模板引擎+预设）/
`importer`（文件导入）/ `report`（MD 报告）/ `filings`（财报原件解析/下载缓存）/ `cli` / `ui`（Streamlit 五页面）。详见需求文档第 7 节。

## 里程碑

- [x] M1 数据底座（骨架/存储/抓取/CLI/增量更新/库可移植）
- [x] M2 分析+图表内核（指标计算、描述统计、自定义指标、get_series 统一取数、图表/模板引擎、8 个内置预设）
- [x] M3 Streamlit UI（四图工作台、自由叠图、模板库、数据导入）+ MD 报告导出
- [x] M4 打磨（股息率TTM/量价补齐、ROE归母年化、金融提示、数据 export、自动开浏览器、Windows 试用指南；127 测试全绿）
- [x] M5 试用反馈修复（Windows 环境加固、换模板/关闭即时生效、切页状态清理、流量科目默认 TTM、PE/PS 单轴化、PB 估值模板、参考线任意多选、折线不被柱遮挡、序列变换链+跨公司混搭；163 测试全绿）
- [x] v1.8 图表时间范围统一（顶栏全局范围唯一权威：近1年/近5年/近8年/全部/自定义，默认近8年，实时刷新；174 测试全绿）
- [x] v1.9 财报原件模块（巨潮公告清单随 sync 增量抓取、内嵌 PDF 预览、本地缓存离线可看、迁移 0005；200 测试全绿）
- [x] v1.10 Windows 第二轮反馈修复（折线柱遮挡 zorder、启动器无控制台+关统计写入、st.pdf 预览；第三轮 OPEN-1~7：路径 POSIX 归一、启动即幂等播种预设、弃用参数清零、streamlit≥1.51、财报搜索+批量下载、临时目录回退、守护启动宽限；228 测试全绿）
- [x] v1.11 估值参考线两组勾选框（分位线/方差线整组开关，取代逐条下拉多选；旧部分勾选向上归整；229 测试全绿）
- [ ] Windows 新机器端到端试用走查（按 README「Windows 试用指南」）

## 历史

旧版代码保留在 git 历史 `37f03ce`（重构前最后版本），如需回溯：`git checkout 37f03ce -- .`

---

> **AI Declaration**: This document was generated with AI assistance.