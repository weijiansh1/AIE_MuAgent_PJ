# experiment_formal · 正式实验

> 多 Agent 协作优势归因研究的正式实验目录。
> 设计依据：`../导论课/通信质量基准_整合版/PIPELINE_修正版.md`
>
> 本目录与 `log/`（旧产出，弃用）、`PJ/`（旧 smoke 工程，参考其 executor）、`导论课/`（设计文档）平级，互不污染。

---

## 一、研究问题（一句话）

> **多 Agent 协作系统凭什么比单 Agent 好？是不是架构造成的？不同任务该用不同架构吗？架构如何通过"通信质量"影响产出？**

详见 `../导论课/通信质量基准_整合版/PIPELINE_修正版.md` §一。

---

## 二、模型分工（关键约定）

| 角色 | 模型 | 用途 |
|---|---|---|
| **被测 Agent 群** | `deepseek-v4-flash` | 全部拓扑/任务/消融配置统一使用，保证 H0（个体能力常量） |
| **Judge** | `glm-5.1` | 主 Y 来源，中介分析/拓扑排行用它 |
| **多 Agent 框架** | `autogen v0.4+` (AgentChat) | 5 种拓扑搭建 |

- 被测用 deepseek、Judge 用 GLM → **不同模型族，规避自偏好**
- 单 Judge 设计，只评 5 通用维度 × 采样 3 次

---

## 三、目录结构

> **所有目录和文件的命名规则见 [NAMING_CONVENTIONS.md](NAMING_CONVENTIONS.md)（唯一真相源）。**
> 数据流单向：`data_raw → data_prepared → runs → analysis`，上层不可反向修改下层。

```
experiment_formal/
├── README.md                 ← 本文件
├── NAMING_CONVENTIONS.md     ← 命名规范（目录/文件/ID 唯一真相源）
├── DATA_RECORDING_SPEC.md    ← 通信记录规范（trace schema + 可复现）
├── data_manifest.json        ← 数据来源清单（每个文件的来源/版本/字段）
│
├── config/                   ← 【配置】只读参数
│   ├── models.json           ←   deepseek被测 / glm-5.1 Judge / autogen框架
│   ├── seeds.json            ←   固定随机种子
│   ├── topologies.yaml       ←   5 拓扑定义（single/chain/star/graph/hybrid）
│   ├── matrix.yaml           ←   实验矩阵（分阶段 A/B/C）
│   └── thresholds.json       ←   所有阈值 + Graph收敛参数
│
├── data_raw/                 ← 【原始数据】只读，永不修改
│   ├── fundamental/          ←   标普500原始数据集（真实财报）
│   └── activity/             ←   activity_scenarios_1000.json（合成，已声明）
│
├── data_prepared/            ← 【预处理instance】从 data_raw 切出，实验正式输入
│   ├── fundamental/          ←   fundamental_0001~0015.json（15家，按行业均衡选）
│   └── activity/             ←   act_0001~1000.json（1000个场景）
│
├── code/                     ← 【代码】所有逻辑
│   ├── runner.py             ←   实验执行器（跑 → trace → scores → manifest）
│   ├── analyze.py            ←   runs/ → summary.csv + 元评估
│   ├── topology/builder.py   ←   5 拓扑搭建（autogen v0.4+）
│   ├── tasks/                ←   2 任务的 agent 定义 + prompts + prepare.py
│   ├── metrics/              ←   8 项指标（Φ语义版 + R̄/B/Ψ/Ω/Λ + aggregate）
│   ├── judge/llm_judge.py    ←   Y 线 GLM-5.1 Judge（5维度×3采样）
│   └── backends/clients.py   ←   LLM 客户端（deepseek + glm）
│
├── runs/                     ← 【实验产物】每 run 5 件套（由 runner 生成）
│   └── {task}/{instance_id}/{topology}/seed_{N}/
│       ├── input.json        ←   输入快照（复制 data_prepared instance）
│       ├── trace.jsonl       ←   通信记录（DATA_RECORDING_SPEC §二 schema）
│       ├── final_answer.md   ←   最终报告
│       ├── scores.json       ←   M 各指标 + Y(glm-5.1)
│       └── manifest.json     ←   复现信息（config refs/seed/model/git_hash）
│
└── analysis/                 ← 【分析产物】由 analyze 生成
    ├── summary.csv           ←   全配置汇总长表（进中介分析）
    ├── per_run/              ←   每 run 指标明细
    ├── meta/                 ←   元评估（指标有效性验证）
    └── figures/              ←   图表（描述性命名 + 生成脚本追溯）
```

### 各层职责（严格分层）

| 层 | 可读 | 可写 | 说明 |
|---|---|---|---|
| `data_raw/` | 所有 | 仅一次性放入后只读 | 改了=数据源变了 |
| `data_prepared/` | runner | 仅由 prepare.py 生成 | instance 切片，不改 raw |
| `runs/` | analyze | 仅由 runner.py 生成 | 实验产物，不改 code |
| `analysis/` | 人 | 仅由 analyze.py 生成 | 分析产物，不改 runs |

---

## 四、三条原则如何落地

### 完备
- `config/` 固化所有参数（种子/模型/阈值/矩阵）——换机器照 config 跑能复现
- 每个 run 的 `manifest.json` 记录：config 版本、seed、model、代码 git hash

### 可复现
- `seeds.json` 固定种子；LLM 调用固定 model + temperature + seed + 多次采样取中位
- 被测 Agent 全用同一 deepseek-v4-flash → H0 成立

### 有源可循
- `data_raw/` 放原始数据 + `data_manifest.json` 记录每个文件来源/采集日期/字段含义
- 活动策划数据是**合成**的，manifest 里显式声明 `source: synthetic`
- `analysis/` 每个数都能追溯到 runs/ → config/ → data_raw/

---

## 五、如何跑

```powershell
# 1. 安装依赖
pip install -r code/requirements.txt

# 2. 配置 API keys
#    .env 放在 multi-agent/ 根目录或本目录
#    DEEPSEEK_API_KEY=...   GLM_API_KEY=...

# 3. smoke（1 个 run，验证管道）
python code/runner.py --task fundamental --topology star --instance fundamental_0001 --seed 301 --backend deepseek

# 4. 分阶段正式跑（见 config/matrix.yaml）
python code/runner.py --stage A    # 主效应 30 run
python code/runner.py --stage B    # 数量消融 24 run
python code/runner.py --stage C    # 约束/对抗消融 24 run

# 5. 算指标 + 出分析
python code/analyze.py
```

---

## 六、已知边界（诚实声明）

1. **活动策划数据是合成的**（`data_raw/activity/`，manifest 声明）。活动策划任务 self-contained（给定需求约束即可），合成数据可接受，但需在论文里声明。
2. **两 Judge 不合成**：主分析只用 GLM-5.1，GLM-5.2 作交叉验证。两 Judge 排序一致性（Spearman ρ）作为结论稳健性指标报告。
3. **指标已削减**：C（收敛效率）、Comp（约束遵守率）因数据形态支撑不了，本版砍除（算法存档见 PIPELINE 修正版 附录 §A）。
4. **多 Agent 不一定赢**：Q0 的答案可能是"多 Agent 无优势"，研究公开承认这种可能。

---

## 七、与旧目录的关系

| 目录 | 状态 | 用途 |
|---|---|---|
| `log/` | 弃用 | 旧产出，旧设计产物，不可用于本实验结论 |
| `PJ/` | 参考 | 复用其 executor 骨架（autogen_runner/backends），但 trace 格式需补字段 |
| `导论课/` | 设计依据 | PIPELINE_修正版.md 是本实验的唯一设计真相源 |
| `experiment_formal/` | **本实验** | 所有正式实验在此 |
