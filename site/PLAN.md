# 网站方案 · Quarto + JS（可直接开工）

> 本文件取代 `site/README.md` 里“Quarto 还是 Vite 待定”的说明：已定为 Quarto + JS。
> 2026-11-29 定稿，给 VS Code 里的 Claude Code 照着做。仓库：`Daisy91222/Night-Shift-Philly`。
> 依据：仓库里 03–06c notebook 的实际结果和 `data/processed/` 的实际字段（11-29 核对）；课程要求“GitHub Pages 网站，用文字、图片和交互可视化讲清过程和结果，推荐 vibe coding”；`site/README.md` 记的评分表写法“Multi-page Quarto site”。

---

## 0. 先读这里

### 0.1 已定的事

| 项 | 决定 |
| --- | --- |
| 技术 | **Quarto 多页网站做骨架 + 页面里手写 JS**。地图：MapLibre GL JS；交互图表：Quarto 自带的 OJS + Observable Plot；Story 滚动：Scrollama |
| 页面 | Story → Method & Data（下拉：Data / Methods）→ Explore → Results → Limitations |
| Explore | 6 个视图：①基线服务范围 ②最后一公里 ③夜间出行特征 ④增加服务 ⑤减少服务 ⑥削减后再分配 |
| 视图 ① | 对比两条 OWL 线（B1 OWL 58 个站、L1 OWL 55 个站）和全部 65 条夜间线路（4,784 个站），白天作参照 |
| 语言 | 网站全英文 |
| Panel | 不做，Explore 取代仪表盘；`dashboard/app.py` 保留不动 |
| 第 7–9 步 | 不做，Results 末尾 “Future work” 一段带过 |
| 展示 | 12-04：Story + Method 2 分钟，Explore 4 分钟，Results + Limitations 2 分钟 |

### 0.2 硬约定

| 约定 | 内容 |
| --- | --- |
| 前端只读 `data/web/` | 网页不读 `data/processed/`，不做计算。所有数字由 `scripts/export_web.py` 算好导出 |
| 不改分析 | 不改 `notebooks/`、`src/` 已有函数、`config.py` 已有参数；导出脚本只调用、不改写 |
| 坐标 | `data/web/` 一律 EPSG:4326，坐标保留 5 位小数；几何简化前先在 EPSG:2272 里做，用 `config.m_to_ft()` 换算 |
| 数字来源 | 网页上出现的每个数字都能在 `data/web/` 里找到，不手抄 notebook 里的数 |
| 代码组织 | 地图逻辑写成共享模块 `site/js/map-core.js`，Story 和 Explore 共用 |
| 推送 | 提交、推送、`quarto publish` 前停下来问用户 |

---

## 1. 技术栈

| 用途 | 选择 | 引入方式 |
| --- | --- | --- |
| 站点 | Quarto ≥ 1.5，`project: type: website` | 本机安装 |
| 地图 | MapLibre GL JS 5 | CDN：`https://unpkg.com/maplibre-gl@5/dist/maplibre-gl.js` 和 `.css` |
| 底图 | CARTO Dark Matter（无需 key） | `https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json` |
| 图表（Results、Data） | OJS + Observable Plot | Quarto 内置，` ```{ojs} ` 代码块，`FileAttachment()` 读文件 |
| 图表（Story、Explore 里的小图） | Observable Plot ESM | `import * as Plot from "https://cdn.jsdelivr.net/npm/@observablehq/plot@0.6/+esm"` |
| 滚动叙事 | Scrollama 3 | CDN：`https://unpkg.com/scrollama` |
| 部署 | `quarto publish gh-pages` | 推到 `gh-pages` 分支，Pages 从该分支发布 |

notebook 不重跑：Quarto 渲染 `.ipynb` 默认用已保存的输出。渲染在 `conda activate night-shift` 环境里做。

---

## 2. 目录

```
_quarto.yml                 站点配置（仓库根目录，notebook 才能被渲染）
index.qmd                   Story（首页，必须在根目录，Pages 才能打开 /）
site/
  data.qmd                  Data
  methods.qmd               Methods
  explore.qmd               Explore（page-layout: custom）
  results.qmd               Results
  limitations.qmd           Limitations & Reproduce
  js/
    map-core.js             共享：建地图、加图层、按情景改样式、颜色常量
    views.js                Explore 6 个视图 × 子情景的配置（见第 5 节）
    explore.js              Explore 页逻辑：控制面板、汇总条、卡片、URL 状态
    story.js                Story 页逻辑：Scrollama 步骤 → 地图状态
  styles/
    custom.scss             全站主题变量（第 9 节）
    explore.css             Explore 全屏布局
  figures/                  从 notebook 拷来的静态图（PNG）
scripts/
  export_web.py             生成 data/web/ 全部文件（第 4 节）
data/web/                   前端唯一数据源
notebooks/*.ipynb           渲染成 /notebooks/*.html，Methods 页链接过去
```

`docs/` 里已有 `technical_documentation.ipynb`，不要用 `docs/` 作输出目录。输出用默认 `_site/`。

---

## 3. 第 1 步：骨架（11-29）

**`_quarto.yml`：**

```yaml
project:
  type: website
  render:
    - index.qmd
    - site/*.qmd
    - notebooks/*.ipynb
  resources:
    - data/web/
    - site/js/
    - site/figures/

website:
  title: "Who Keeps Philadelphia Running After Dark?"
  navbar:
    left:
      - href: index.qmd
        text: Story
      - text: Method & Data
        menu:
          - href: site/data.qmd
            text: Data
          - href: site/methods.qmd
            text: Methods
      - href: site/explore.qmd
        text: Explore
      - href: site/results.qmd
        text: Results
      - href: site/limitations.qmd
        text: Limitations
    right:
      - icon: github
        href: https://github.com/Daisy91222/Night-Shift-Philly

format:
  html:
    theme: [darkly, site/styles/custom.scss]
    toc: true
    code-fold: true
```

**Explore 页头：**

```yaml
---
title: Explore
page-layout: custom
toc: false
include-in-header:
  - text: |
      <link href="https://unpkg.com/maplibre-gl@5/dist/maplibre-gl.css" rel="stylesheet">
      <script src="https://unpkg.com/maplibre-gl@5/dist/maplibre-gl.js"></script>
      <link href="styles/explore.css" rel="stylesheet">
---
```

正文用 ` ```{=html} ` 放 `<div id="explore">` 和 `<script type="module" src="js/explore.js"></script>`。

**其他：**

- 6 个页面先放标题和小节标题的占位。
- `.gitignore` 加 `_site/`；`site/README.md` 改成指向本方案。
- notebook 第一格是 `# Step N: ...`，Quarto 会当作标题，不需要另加 front matter。

**验收：** `quarto preview` 能打开；导航 5 项（Method & Data 是下拉）；`/notebooks/06_scenarios.html` 能打开且图都在。

---

## 4. 第 2 步：导出 `scripts/export_web.py`（11-29）

一个脚本生成全部文件，可重复运行、覆盖写。主版本权重：居住端 `w_total`，工作端 `w_pums`。情景代码以 `config.SCENARIOS` 和 `06_cost_specs.json` 为准：

`headway_x2 headway_half no_b1_owl no_l1_owl improve_tiers improve_cap15 improve_top10 trim_zero trim_greedy10 trim_greedy20 realloc10`

| 输出文件 | 来源（`data/processed/` 实际字段） | 做法 | 字段 |
| --- | --- | --- | --- |
| `tracts.geojson` | `02_tract_bivariate`（408 个普查区，有几何）；`04_access_home` / `04_access_work`；`04b_tract_connectivity`；`06_scenario_tracts`（scenario × end × tract：commuters, affected, mean_d_access_min） | 节点 → 普查区：`00_walk_nodes` 空间连接普查区（与 06 notebook 的做法一致）；基线可达时间按权重平均；情景转宽表 | `geoid, night, night_density, carfree_share, bivar_class, base_home, base_work, no_service_home, direct_pct, connected_pct`；每个情景 × 端：`d_{s}_{home\|work}`（分钟）、`p_{s}_{home\|work}`（affected ÷ commuters，%） |
| `stops.geojson` | `03_owl_stops`（4,784）、`03_owl_stop_routes`、`05a_stop_lighting`、`04_access_*`、`06_scenario_results` | 每站使用者 = 选该站的节点权重和；情景下同理 | `stop_id, name, routes, best_headway, poorly_lit, is_owl, users_home, users_work`；每个情景：`u_{s}_home` |
| `day_stops.geojson` | `03_day_stops`（8,495） | 只留点位 | `stop_id` |
| `routes.geojson` | GTFS `data/raw/gtfs/google_bus/shapes.txt`、`trips.txt`；`03_owl_stop_routes` 的 65 条线 | 每条线 × 方向取夜间班次最多的 shape；简化到约 10 m | `route, direction_id, n_trips, best_headway, is_owl`；每个情景：`st_{s}`（`dropped` / `upgraded` / `none`），撤线来自情景定义和 `06_cost_specs.json` 的 `drop_routes`，升级来自 `headway_upgrade` 和 improve 系列的规则 |
| `catchments.geojson` | `00_walk_nodes`、pandana 网络（同 04 notebook 的构建方式）、`src.access.coverage()` | 三套站点：白天、全部夜间、只有 OWL（`routes` 含 `B1 OWL` 或 `L1 OWL`）；800 m 内的节点 → 各缓冲 50 m → 合并 → 简化 20 m | `kind`（`day` / `night` / `owl`），每种一个多面 |
| `coverage.json` | 同上 + `02_home_nodes`、`02_work_nodes` | 三种服务范围内的夜班通勤者比例 | `{home: {day, night, owl}, work: {day, night, owl}}` |
| `blocks.geojson` | `05b_blocks_baseline`（46,477 个街区，28,772 个有流量，39 个优先） | 只留 `total > 0`；超过 8 MB 时只留流量前 30% + 全部优先街区，并在 `meta.json` 记下 | `block_id, name, home, work, total, density, poorly_lit, priority` |
| `scenarios.json` | `06_cost_scenarios.csv`、`06_scenario_summary.csv` | 每个情景一条 | `id, label, group`（`increase` / `decrease` / `realloc`）`, trips_pct, d_home, d_work, better10_home, worse10_home, affected_home, safety_home` |
| `equity.json` | `06_scenario_tracts` + 无车四分位 | 四分位**复用 `src/regression.py` 的划分**，与 6E 一致 | 每个情景 × Q1–Q4：受影响 / 受益比例；`headway_x2` 给平均分钟 |
| `or_table.csv`、`continuous.csv` | `06b_or_table.csv`、`06b_continuous.csv` | 只留展示列 | — |
| `sensitivity.csv`、`hotspots.csv` | `06c_results.csv`、`06c_hotspot_overlap.csv` | 只留展示列 | — |
| `route_rank.csv` | `06_route_rank.csv` | 原样 | — |
| `profile.json` | `01_profile_night_vs_day.csv`、`01_pums_params.json` | Story 第 1 章柱状图 | — |
| `meta.json` | — | 生成时间、各文件大小、筛选说明 | — |

**验收（脚本末尾打印）：**

- `coverage.json` 的 day / night 与 `04_coverage_day_vs_night.csv` 一致（居住端 99.5% / 93.5%，工作端 97.1% / 89.2%），误差 < 0.1 个百分点。
- `scenarios.json` 的 `d_home` 与 `06_cost_scenarios.csv` 一致（如 `headway_x2` 22.87，`realloc10` −5.28）。
- 普查区 408 个、站点 4,784 个、优先街区 39 个。
- 单个文件 < 8 MB，`data/web/` 总计 < 25 MB。
- 打印“只有 OWL”服务范围的两端比例，**报告给用户**，这是新数字。

---

## 5. 第 3 步：Explore（11-30 – 12-01）

### 5.1 布局

```
┌────────────────┬─────────────────────────────────────┬──────────────┐
│ 视图 ①–⑥        │                                     │ 详情卡片      │
│ 子情景 ▾        │               地图                   │（点站点、街区  │
│ 端  Home/Work   │                                     │  或普查区）    │
│ 图层 ☑☑☑       │                                     │              │
│ Tour ①–⑥        │                                     │              │
├────────────────┴─────────────────────────────────────┴──────────────┤
│ 汇总条：Δ access · night trips Δ% · better/worse share · 无车四分位小图 │
└──────────────────────────────────────────────────────────────────────┘
```

### 5.2 `views.js`：6 个视图

| 视图 | 子视图 / 子情景 | 图层 | 普查区上色 | 汇总条 |
| --- | --- | --- | --- | --- |
| ① Night coverage | `owl`：只有两条 OWL 线 · `night`：全部夜间线路（默认）· 白天范围始终淡显作参照 | catchments、stops（OWL 亮紫，其余青色）、routes | 不上色 | `coverage.json`：day → night → owl |
| ② Last mile | `home` · `work`；热点相机预设：A Roxborough–Manayunk、B Center City、C South Broad / Navy Yard | blocks（线宽、颜色随 `home` 或 `work` 流量）、priority 橙色描边、stops | 不上色 | 步行中位约 200 m、优先街区 39 个、暴露比例 |
| ③ Night travel | `wait`：基线可达时间 · `transfer`：一条线直达 / 一次换乘可达比例 | stops | `base_home` 或 `connected_pct` | 中位可达时间、等车占比；直达 / 一次换乘 / 连不上 |
| ④ More service | `improve_tiers`（默认）· `improve_cap15` · `improve_top10` · `headway_half`（参照） | routes（`upgraded` 高亮） | `d_{s}_{end}`，发散色（变快青绿） | `trips_pct`、`d_home`、`better10_home`、equity 小图 |
| ⑤ Less service | `headway_x2` · `no_b1_owl`（默认）· `no_l1_owl` · `trim_zero` · `trim_greedy10` · `trim_greedy20` | routes（`dropped` 虚线） | `d_{s}_{end}`，发散色（变慢珊瑚红） | `trips_pct`、`d_home`、`worse10_home` / `affected_home`、equity 小图 |
| ⑥ Cut & reinvest | `realloc10` | routes（`dropped` 虚线 + `upgraded` 高亮） | `d_realloc10_{end}` | `trips_pct` −0.4%、`d_home` −5.3，对照 `improve_tiers`（+28% 班次、−6.0） |

每个子情景在 `views.js` 里是一个对象：`{id, label, scenario, layers, fill, summary, camera}`，换视图只改样式和可见性，数据只在页面加载时读一次。

### 5.3 交互

- **点站点：** 名称、线路、最佳间隔、是否照明不足、当前情景下使用者（基线 → 情景）。
- **点普查区：** 夜班通勤者、无车比例、当前视图所有子情景的 Δ 小柱图（Plot）。
- **点街区（视图 ②）：** 街道名、居住端 / 工作端流量、每 100 m 有效路灯、是否优先。
- **安全指标：** 情景下几乎不变（`safety_home` 都 < 1%），④⑤⑥ 只在汇总条写一行，不单独上色。
- **URL 状态：** `#v=5&s=no_b1_owl&end=home&cam=13.2/39.99/-75.15`；改控件就更新 hash，打开带 hash 的链接就恢复。
- **Tour 按钮 ①–⑥：** 就是 6 个写死的 hash，对应第 10 节展示脚本。
- 图例随视图变化，带单位；底部一行数据来源。

**验收：** 6 个视图都能切换、子情景切换不重新请求数据（看 Network 面板）、Tour 按钮能恢复状态、手机宽度下控制面板能折叠。

---

## 6. 第 4 步：Story（12-01）

`index.qmd`：左边文字步骤，右边固定的 MapLibre 地图（复用 `map-core.js`）；Scrollama 每进入一步就切换地图状态。画像那一步把固定区换成 Plot 柱状图。

| 步骤 | 文字要点 | 固定区显示 |
| --- | --- | --- |
| 开场 | Who keeps Philadelphia running after dark? B1、L1 OWL 曾列入撤线名单 | 全部夜间线路 |
| 1 | 夜班通勤者和白天的区别 | `profile.json` 柱状图 |
| How we measured | 效率 = 步行 + 半个间隔；安全 = 照明不足步行 + 站点照明；链接 Methods | 同上 |
| 2 | 住在哪、在哪工作：夜班出发与无车通勤的空间重合 | 普查区 `bivar_class` 3×3 |
| 3 | 只有两条 OWL 线 vs 全部夜间线路 | 服务范围 owl → night |
| 4 | 等车才是成本：中位 23.6 分钟，87% 是等车 | 普查区 `base_home` |
| 5 | 步行只有最后一两个街区；最暗的在工作端大型场地 | 飞到 Navy Yard，blocks |
| 6 | 一半要换乘，四分之一连不上 | 普查区 `connected_pct` |
| 7 | 削减：撤 B1 OWL 落在无车社区 | `d_no_b1_owl_home` |
| 8 | 撤哪些线比撤多少班重要：砍 10% 无损，再分配省 5.3 分钟 | `d_realloc10_home` |
| 结尾 | 按钮：Explore the map → | — |

文字里的数字从 `data/web/` 读出后填进去（`<span data-key="...">`），不手写。

---

## 7. 第 5 步：Results（12-02）

全部用 OJS + Plot，读 `data/web/`。

| 小节 | 图 | 交互 |
| --- | --- | --- |
| Key findings | 4 条一句话结论 | — |
| Scenarios compared | 11 个情景的 Δ 可达时间，等车 / 步行拆分（对应 6A） | 切换居住端 / 工作端 |
| Cost vs access | 班次变化 % × Δ 可达时间散点，加过基线和两个“全部间隔”参照的虚线（对应 6F，主图） | 悬停看情景名和数字 |
| Which routes | `route_rank.csv` 表 | 可排序 |
| Priority blocks | 39 个优先街区按街道汇总的表 | 点行跳到 Explore ② 对应位置 |
| Who bears it | `equity.json` 四分位柱状图（6E）；OR 表 | 选情景 |
| Sensitivity | 各假设下情景排序和 Δ（6J）；热点重合度表 | 选假设 |
| Future work | 一段 | — |

---

## 8. 第 6 步：Data、Methods、Limitations（12-02）

| 页面 | 内容 |
| --- | --- |
| Data | 数据总表（9 个数据集、5 个来源、取数方式、年份、单位）；数据流程图（Mermaid）；每个数据集的清理规则和坑；`data/web/` 文件列表 |
| Methods | 定义；L0–L11 流程图（Mermaid）；第 0–6c 步（含 04b）每步 2–3 句 + 链接 `../notebooks/0x_*.ipynb`（Quarto 自动改成 `.html`）；`config.py` 关键参数表；与 proposal 的差异表（照工程记录“与已提交 proposal 的差异”一节，并补上 11 个情景、04b、6c 改测候选站数和等车假设） |
| Limitations | 汇总 06、06b、06c notebook 的 Limitations 节；复现：环境、notebook 顺序（00 → 06c，含 04b）、`python scripts/export_web.py`、`quarto render` |

---

## 9. 视觉规范（写进 `custom.scss` 和 `map-core.js` 的同一组常量）

| 用途 | 颜色 |
| --- | --- |
| 背景 / 面板 / 正文 / 次要文字 | `#0b1020` / `#151b2e` / `#e6e8ef` / `#9aa3b5` |
| 照明正常 | `#f2b84b`（暖琥珀） |
| 照明不足 | `#5b6b8c`（冷灰蓝） |
| 夜间服务 | `#4cc9f0`（青） |
| OWL 线 | `#b388ff`（亮紫） |
| 变快 / 变慢（发散，0 为 `#3a4052`） | `#2ec4a6` / `#ff6b6b` |
| 优先街区描边 | `#ff9f1c` |
| 被撤线路 | 虚线，`#ff6b6b` |

- 一种无衬线字体（Inter 或 IBM Plex Sans），数字用等宽数字（`font-variant-numeric: tabular-nums`）。
- 每张图标题写成结论句，图例带单位，底部一行数据来源。
- 上线前做一次色盲模拟检查。

---

## 10. 展示脚本（12-04）

讲 8 分钟，留约 2 分钟缓冲。Explore 只点 Tour 按钮。

| 时间 | 段落 | 屏幕 | 要讲的 |
| --- | --- | --- | --- |
| 0:00–1:00 | Story | 开场 → 画像 → 双变量 | 为什么重要；夜班通勤者更依赖公交 |
| 1:00–2:00 | Method | 流程图 + 定义框 | 效率和安全怎么算；情景只改站点 × 线路表 |
| 2:00–2:30 | Tour ① | owl → night | 两条 OWL 线只覆盖一个十字，大部分人靠夜里继续开的普通公交 |
| 2:30–3:10 | Tour ② | South Broad / Navy Yard | 步行只有最后一两个街区；最暗的是工作端大型场地 |
| 3:10–3:50 | Tour ③ | wait → transfer | 87% 是等车，西北部最慢；一半要换乘，四分之一连不上 |
| 3:50–4:35 | Tour ④ | tiers → cap15 | 分档每加一班最划算；上限 15 分钟要近三倍班次 |
| 4:35–5:20 | Tour ⑤ | no_b1_owl → trim_greedy10 | 撤 OWL：少数人、代价大、落在无车社区；砍 10% 班次无损 |
| 5:20–6:00 | Tour ⑥ | realloc10 | 不加预算省 5.3 分钟 |
| 6:00–7:20 | Results | 成本 × 可达散点 → 四分位柱状图 → 敏感性一句 | 增加方案更多帮到有车外围社区；排序在所有假设下不变 |
| 7:20–8:00 | Limitations | 要点 | 均匀班次、只算班次成本、生态推断 |

提前录一段 Explore 屏幕录像作备份。

---

## 11. 时间表

| 日期 | 任务 | 完成标志 |
| --- | --- | --- |
| 11-29 | 第 1 步骨架；第 2 步导出脚本 | `quarto preview` 能开；导出验收全过；报告“只有 OWL”比例 |
| 11-30 | Explore 视图 ①②④⑤ | 地图、子情景、汇总条能用 |
| 12-01 | Explore ③⑥、卡片、Tour、URL；Story | Tour 6 个按钮都能用；Story 滚动切图 |
| 12-02 | Results、Data、Methods、Limitations | 所有页无占位文字 |
| 12-03 | 打磨、手机宽度、加载速度；问用户后 `quarto publish gh-pages`；README 写网站 URL；排练两遍 | 线上网址能打开 |
| 12-04 | 展示 | — |

---

## 12. 停下来问用户的情况

- 导出验收对不上 notebook 里的数字时：报告差异，不要自己改分析。
- “只有 OWL”服务范围的比例算出来后：报告给用户，再写进 Story 和 Explore。
- `blocks.geojson` 超过 8 MB 需要截断时：报告保留规则。
- 需要改 `notebooks/`、`src/` 或 `config.py` 时。
- 任何提交、推送、`quarto publish` 之前。
