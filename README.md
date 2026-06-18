# experiment_formal · 多智能体协作架构实证研究

> 510 次受控实验，系统比较五种多智能体协作拓扑在两类任务下的表现。
> 核心问题：**多智能体的优势来自数量还是架构？不同任务该用不同架构吗？**

---

## 一、研究问题

围绕四个递进问题：

| | 问题 | 回答方式 |
|---|---|---|
| **Q1** | 多智能体的优势源自何处——数量多还是架构好？ | 效应量分解：拓扑贡献 vs N 贡献 |
| **Q2** | 通信质量（M）如何影响产出质量（Y）？ | 全局 + 分拓扑 Spearman 相关 |
| **Q3** | 不同任务类型是否需要不同的协作模式？ | 2 任务 × 5 拓扑交叉对比 |
| **Q4** | 如何基于任务特征适配最优架构？ | 设计建议：深度型 vs 广度型 |

工程约束：全配置不改代码、全栈 Python、RAG 免部署、本地可跑。

---

## 二、实验设计

### 2.1 全因子实验矩阵

- **2 类任务** × **5 种拓扑** × **4 种 Agent 数量（N=3/5/7/9）** × **3 个随机种子** = **510 次运行**

### 2.2 两类任务

| 任务 | 类型 | 数据 | 要求 |
|---|---|---|---|
| **基本面分析** | 深度分析型 | 真实标普500财报 | 6 维度纵深整合，存在因果依赖 |
| **活动策划** | 广度创意型 | 合成活动数据（1000 场景） | 6 维度相对独立，需广度覆盖 |

### 2.3 五种拓扑

| 拓扑 | 信息可见性 | 汇聚方式 | 测什么 |
|---|---|---|---|
| **Single** | 1 人全量 | 无 | Q0 对照基线 |
| **Chain** | 只看上一手输出 | 串行编排 | 累积信息损失 |
| **Star** | 各看原始，互不可见 | Hub 汇总 | Hub 瓶颈 |
| **Graph** | 全员可见，可辩论 | Selector 自由选择 | 循环污染 vs 交叉验证 |
| **Hybrid** | 分区：采集(Star)→推理(Graph) | 混合编排 | 桥接损失 |

### 2.4 模型分工

| 角色 | 模型 | 用途 |
|---|---|---|
| **被测 Agent 群** | `deepseek-v4-flash` (temp=0.3) | 全部拓扑/任务统一，保证 H0 |
| **Judge** | `deepseek-v4-pro` (temp=0.0) | Y 评分（5 维度 × 3 采样取中位） |
| **框架** | autogen 0.7 | 五种拓扑搭建 |

---

## 三、指标体系

### Y 轴：产出质量（LLM-as-Judge）

DeepSeek-V4-Pro 按任务专属量规打分，5 维度加权聚合到 [0,1]：

| 维度 | 权重 | 评分重点 |
|---|---|---|
| 完整性 | 1.0 | 各维度是否有实质性覆盖 |
| 准确性 | 1.2 | 数字自洽、可核实、不编造 |
| 深度 | 1.0 | 跨维度关联分析、推理链完整 |
| 连贯性 | 0.8 | 前后自洽、无矛盾 |
| 可用性 | 0.8 | 可直接执行、有明确结论 |

### M 轴：通信质量（7 子指标 → CommScore）

- **轴一·信息保真度**：Φ_recv（接收侧语义覆盖）、Φ_sys（系统侧语义覆盖），基于 BGE-M3 嵌入
- **轴二·通信结构**：R̄（冗余率）、B（话轮均衡）、Ψ（事实一致性）、Ω（维度覆盖）、Λ（闭环率）
- **CommScore** = Φ_recv^0.35 · Φ_sys^0.35 · Ω^0.30（几何平均）

### 冲突指标（Graph/Hybrid 专属）

- **ConflictFreq**：发生质疑的维度占比
- **ResolveRate**：质疑被 CONFIRM 解决的比例（均值 95.7%）
- **Stalemate**：未解决的僵局比例

---

## 四、核心发现

### 发现一：架构远大于数量

| | 基本面分析 | 活动策划 |
|---|---|---|
| 拓扑贡献度 | **0.459** | 0.282 |
| Agent 数量贡献度 | 0.082 | 0.037 |
| Kruskal-Wallis | H=26.9, p<0.001 | H=18.9, p<0.001 |

**拓扑对产出的贡献是 Agent 数量的 5 倍以上。**

### 发现二：最优拓扑随任务翻转

| 任务 | 最优拓扑 | Y | 最差拓扑 | Y |
|---|---|---|---|---|
| 基本面分析（深度型） | **Star** | 0.680 | Graph | 0.582 |
| 活动策划（广度型） | **Hybrid** | 0.596 | Star | 0.533 |

没有万能最优架构。

### 发现三：通信质量与产出的悖论

全局 CommScore 与 Y 呈**弱负相关**（ρ=-0.11, p=0.028）——通信越好，产出未必越高。

| 拓扑 | CommScore→Y (ρ) | 解读 |
|---|---|---|
| Chain | -0.22* | 串行追问=上游信息不足的信号 |
| Star | +0.08 | 近似无关，Hub 模式通信质量影响小 |
| Graph | -0.23* | 精力花在辩论而非产出 |
| Hybrid | +0.08 | 近似无关 |

根源：**冗余 R̄ 是最强负向驱动**（β=-0.162）。去冗余后全局 ρ 从 -0.11 翻正至 +0.14。

### 发现四：Agent 数量过犹不及

N=9 时多数拓扑产出下降。基本面 Star 在 N=7 达到峰值 Y=0.721，N=9 回落至 0.677。活动策划 Star 从 N=3 的 0.550 持续下降至 N=9 的 0.512。维度拆太碎，整体连贯性受损。

### 发现五：建设性冲突的边界条件

Graph/Hybrid 的质疑-确认机制中，冲突频率与 Y 显著负相关（ρ=-0.253, p=0.001）。虽然 95.7% 的冲突被解决，但高冲突意味着任务本身矛盾大——解决不等于有益，辩论稀释了深度产出的精力。

---

## 五、设计建议

| 任务类型 | 推荐拓扑 | 推荐 N | 关键要点 |
|---|---|---|---|
| **深度型**（分析、推理） | Star 或 Chain | 5–7 | 聚焦优于广撒网，避免维度拆分过细 |
| **广度型**（策划、生成） | Hybrid | 7–9 | 收集区广覆盖 + 推理区深度整合 |
| Agent 数量受限 | 1+N 优先保证维度全覆盖 | — | assign_dimensions 机制保证每个维度有人负责 |
| 通信设计 | 追求"信息保真 + 低冗余" | — | 高频交互 ≠ 高质量产出 |

---

## 六、目录结构

```
experiment_formal/
├── README.md                   本文件
├── NAMING_CONVENTIONS.md       命名规范（目录/文件/ID）
├── DATA_RECORDING_SPEC.md      通信记录规范（trace schema）
├── METRICS_DEFINITION.md       指标定义与数学公式
├── REPRODUCE.md                复现指南
├── data_manifest.json          数据来源清单
│
├── config/                     只读配置
│   ├── models.json             deepseek-v4-flash / deepseek-v4-pro
│   ├── seeds.json              固定随机种子
│   ├── topologies.yaml         5 种拓扑定义
│   ├── matrix.yaml             实验矩阵（分阶段 A/B/C）
│   └── thresholds.json         阈值与收敛参数
│
├── data_prepared/              预处理后的任务实例
│
├── code/                       所有代码
│   ├── runner.py               实验执行器
│   ├── topology/builder.py     5 种拓扑实现
│   ├── tasks/                  2 任务的 agent 定义与 prompts
│   ├── metrics/                8 项指标（Φ / R̄/B/Ψ/Ω/Λ / CommScore）
│   ├── judge/llm_judge.py      DeepSeek-V4-Pro Judge
│   ├── backends/clients.py     LLM 客户端
│   └── fig_final.py            出图入口
│
├── runs/                       510 次实验产物
│
└── analysis/                   分析产物
    ├── report.pdf              研究报告
    ├── tables_final.pdf        统计结果表
    ├── tables_data.json        表格数据
    └── figures_pub/            8 张可视化图
```

---

## 七、如何复现

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置 .env
#    DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxxxxx

# 3. 运行实验（约 12 小时，510 次）
python code/runner.py

# 4. 计算指标
python code/recompute_commscore_local.py

# 5. 生成图表
python code/fig_final.py

# 6. 生成表格和报告
python code/gen_tables_data.py
python code/gen_tables_tex.py
xelatex analysis/tables_final.tex
xelatex analysis/report.tex
xelatex analysis/report.tex
```

---

## 八、已知局限

1. **样本量**：每配置 3 个种子，统计功效有限，精细交互需更多重复
2. **模型单一**：全部用 DeepSeek-V4，未验证对 GPT-4、Claude 的泛化性
3. **任务覆盖**：仅 2 类任务，广度-深度谱系的其他位置待补充
4. **Judge 偏差**：LLM-as-Judge 可能有系统性偏差（偏好结构化输出）
5. **CommScore 的再设计**：聚合指标信息损失大，未来应探索"通信效率"指标

---

## 九、GitHub

https://github.com/weijiansh1/AIE_MuAgent_PJ
