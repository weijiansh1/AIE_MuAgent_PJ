# 命名规范（NAMING_CONVENTIONS）

> 本文档是**所有目录、文件、ID 的唯一命名真相源**。
> 任何代码、文档、产物都必须遵守此规范。新增类型时在此追加。
>
> 原则：路径即语义——看到路径就知道这是什么数据、哪次实验、什么配置。

---

## 一、目录结构总览

```
experiment_formal/
├── config/              【配置】只读参数，可复现的关键
├── data_raw/            【原始数据】只读，永不修改
├── data_prepared/       【预处理instance】从 data_raw 切出，实验的正式输入
├── code/                【代码】所有脚本
├── runs/                【实验产物】每 run 的 trace + scores + manifest
├── analysis/            【分析产物】汇总表 + 图 + 元评估
└── *.md                 【规范文档】README / DATA_RECORDING_SPEC / 本文件
```

### 各层职责（严格分层，不可越界）

| 层 | 可读 | 可写 | 说明 |
|---|---|---|---|
| `data_raw/` | 所有 | **仅一次性放入，之后只读** | 原始数据，改了=数据源变了 |
| `data_prepared/` | runner | **仅由预处理脚本生成** | instance 切片，不改 raw |
| `code/` | — | 开发 | 所有逻辑在此 |
| `runs/` | analyze | **仅由 runner 生成** | 实验产物，不改 code |
| `analysis/` | 人 | **仅由 analyze 生成** | 分析产物，不改 runs |

> 数据流是单向的：`data_raw → data_prepared → runs → analysis`。上层不可反向修改下层。

---

## 二、ID 命名规则（全局唯一标识符）

### 2.1 instance_id（任务实例）

格式：`{task_prefix}_{编号:04d}`

| task | prefix | 示例 | 来源 |
|---|---|---|---|
| 公司基本面 | `fundamental` | `fundamental_0001` ~ `fundamental_0015` | 从标普500选15家 |
| 活动策划 | `act` | `act_0001` ~ `act_1000` | 合成数据（gen_synthetic 生成） |

- **编号 4 位补零**，保证排序正确（0001 < 0010 < 0100）
- 活动策划的 instance_id 直接复用合成数据的 `scenario_id`（`act_0042`）

### 2.2 run_id（一次实验运行）

格式：`{instance_id}__{topology}__seed_{N}`

示例：`fundamental_0001__star__seed_301`、`act_0042__graph__seed_302`

- 用**双下划线 `__`** 分隔三段，避免与 instance_id 的单下划线混淆
- topology ∈ {single, chain, star, graph, hybrid}
- seed 与 `config/seeds.json` 对应

### 2.3 turn_id（一条消息）

格式：`{run_id}__turn_{n}`

示例：`fundamental_0001__star__seed_301__turn_3`

- n 从 1 起，全局递增（不是每 agent 自己数）
- 被 trace 的 `references` 字段引用

---

## 三、文件命名规则

### 3.1 data_raw/（原始数据，只读）

```
data_raw/
├── fundamental/
│   └── {数据集名}/          ← 保留原始目录名，便于追溯来源
│       └── {原始文件名}     ← 小写蛇形或保留原名
└── activity/
    └── activity_scenarios_{N}.json   ← N=条数，如 _1000
```

- 合成数据文件名**必须带条数**（`_1000`），区分不同规模版本
- 真实数据集保留原始目录结构（不改名），便于追溯

### 3.2 data_prepared/（预处理 instance）

```
data_prepared/
├── fundamental/
│   └── {instance_id}.json     ← fundamental_0001.json
└── activity/
    └── {instance_id}.json     ← act_0042.json
```

- 一个 instance 一个 JSON 文件，文件名 = instance_id
- 由预处理脚本生成（`code/tasks/{task}/prepare.py`），不可手改

### 3.3 runs/（实验产物，每 run 5 件套）

```
runs/{task}/{instance_id}/{topology}/seed_{N}/
    ├── input.json         ← 输入快照（复制 data_prepared 对应 instance）
    ├── trace.jsonl        ← 通信记录（DATA_RECORDING_SPEC §二 schema）
    ├── final_report.pdf   ← 最终报告（带排版设计的正式 PDF，reportlab 生成）
    ├── scores.json        ← M 各指标 + Y
    └── manifest.json      ← 复现信息（config refs / seed / model / git_hash）
```

> **PDF 格式决定（2026-06-16）**：每份 run 的最终报告产出为**带排版设计的正式 PDF**（非 markdown）。
> 生成方式：reportlab（纯 Python，无系统依赖，中文支持好，批量快）。
> PDF 内容：封面（run 元信息）+ 报告正文（章节层级）+ 附录（配置摘要）。

- **路径 = task/instance/topology/seed**，确定性可枚举
- 5 件套文件名固定，不编码配置（路径已含全部配置信息）
- `seed_{N}` 的 N 来自 `config/seeds.json`

### 3.4 analysis/（分析产物）

```
analysis/
├── summary.csv           ← 全配置汇总长表（一行一 run，进中介分析）
├── per_run/
│   └── {run_id}.json     ← 每 run 指标明细
├── meta/
│   ├── meta_report.json  ← 元评估报告
│   └── synthetic_injection/  ← 合成注入检验结果
└── figures/
    └── {描述性名}.png     ← 如 topology_ranking_fundamental.png
```

- 每张图文件名**描述性**（`topology_ranking_fundamental`，不是 `fig1`）
- 图的生成脚本路径在图片同名 `.txt` 里记录（可追溯）

---

## 四、配置与规范文档命名

### 4.1 config/

```
config/
├── models.json        ← 模型版本与分工
├── seeds.json         ← 固定随机种子
├── topologies.yaml    ← 5 拓扑定义
├── matrix.yaml        ← 实验矩阵
└── thresholds.json    ← 所有阈值
```

- 小写蛇形，类型即后缀（`.json` 结构化 / `.yaml` 可读配置）

### 4.2 规范文档

```
README.md                  ← 总说明
NAMING_CONVENTIONS.md      ← 本文件（命名唯一真相源）
DATA_RECORDING_SPEC.md     ← trace schema + 可复现规范
```

- 全大写 + 下划线，表示"规范级"文档，与普通 md 区分

---

## 五、命名速查（一眼对照）

| 东西 | 格式 | 示例 |
|---|---|---|
| instance_id | `{prefix}_{0001}` | `fundamental_0001`、`act_0042` |
| run_id | `{instance}__{topo}__seed_{N}` | `fundamental_0001__star__seed_301` |
| turn_id | `{run_id}__turn_{n}` | `...__star__seed_301__turn_3` |
| run 目录 | `runs/{task}/{instance}/{topo}/seed_{N}/` | `runs/fundamental/fundamental_0001/star/seed_301/` |
| instance 文件 | `data_prepared/{task}/{instance_id}.json` | `data_prepared/activity/act_0042.json` |
| 分隔符 | instance 用 `_`，run 段用 `__` | 避免混淆 |

---

## 六、检查清单（提交前自检）

- [ ] instance_id 编号 4 位补零
- [ ] run_id 用双下划线分段
- [ ] turn_id 全局递增（不每 agent 重数）
- [ ] data_raw 只读，未被任何脚本修改
- [ ] data_prepared 文件名 = instance_id
- [ ] runs/ 路径 = task/instance/topology/seed
- [ ] 5 件套齐全（input/trace/answer/scores/manifest）
- [ ] 图文件名描述性，非 fig1/fig2
