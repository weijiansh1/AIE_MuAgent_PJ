# code/ · 代码模块

> 各模块职责。实现顺序按优先级（P0 阻塞主实验）。
> 通信数据记录规范见 `../DATA_RECORDING_SPEC.md`。

---

## 模块地图

```
code/
├── runner.py              ← 实验执行器（P0）：读 config → autogen 搭建 → 跑 → 输出标准化 trace
├── topology/
│   └── builder.py         ← 5 种拓扑搭建（P0）：autogen AssistantAgent + SelectorGroupChat
├── tasks/
│   ├── fundamental/       ← 公司基本面 agent 定义/prompts
│   └── activity/          ← 活动策划 agent 定义/prompts + gen_synthetic.py（合成数据生成）
├── metrics/               ← 8 项指标（P0）
│   ├── axis1_fidelity.py  ←   Φ 语义保真度（重写为语义版，弃探针）
│   ├── axis2a_behavior.py ←   R̄ 冗余率 + B 话轮均衡（C/Comp 已砍，函数保留备用）
│   ├── axis2b_content.py  ←   Ψ 一致性 + Ω 覆盖 + Λ 闭环
│   ├── topology.py        ←   拓扑特异（Hub/Path/Loop/Bridge）
│   └── aggregate.py       ←   CommScore 聚合（几何平均，过 Ψ 门槛）
├── judge/
│   └── llm_judge.py       ← Y 线 GLM-5.1 Judge（P0）：5 通用维度 × 3 采样
├── analyze.py             ← 从 runs 读 trace → 算指标 → 出 summary.csv
└── requirements.txt       ← 固定依赖
```

---

## 实现顺序（P0 先行）

1. **P0-a `topology/builder.py`**：5 种拓扑用 autogen 搭。
   - single: 单 `AssistantAgent`
   - chain/star: 显式串行编排（手动调 agent，强制信息流）
   - graph: `SelectorGroupChat`（selector 自主选 speaker）
   - hybrid: 叶子星形→Hub→`SelectorGroupChat`(推理区)

2. **P0-b `runner.py`**：执行器，按 `DATA_RECORDING_SPEC.md §二` 输出标准化 trace.jsonl + manifest.json。
   - 关键：trace 里显式存 receiver、references、routing_source、prompt_hash
   - graph/hybrid 的 references 用 prompt 强制 Agent 自标 + LLM 抽取兜底

3. **P0-c `metrics/axis1_fidelity.py`**：Φ 重写为语义版（PIPELINE 修正版 §5.1）。

4. **P0-d `judge/llm_judge.py`**：接 GLM-5.1，5 维度 × 3 采样。

5. **P0-e `metrics/aggregate.py`**：CommScore 聚合（改权重 Φ_recv^0.35·Φ_sys^0.35·Ω^0.30）。

---

## 与旧 PJ 代码的关系

| PJ 文件 | 复用方式 |
|---|---|
| `PJ/experiments/autogen_runner.py` | **复用骨架**：autogen adapter 思路（graph→SelectorGroupChat, hybrid→分组） |
| `PJ/experiments/backends.py` | **复用**：deepseek/openai 兼容后端 |
| `PJ/experiments/metrics.py` | **弃用**：MD5 冗余、子串覆盖口径错，换本目录 metrics/ |
| `PJ/experiments/scorer.py` | **弃用**：Q_llm=null，换本目录 judge/ |

---

## 关键实现提醒

1. **autogen 的 GroupChat 默认 broadcast**：graph 拓扑所有消息对所有 agent 可见，trace 的 receiver 记 `broadcast`，routing_source 记 `selector`。Φ 计算遇 broadcast 用 union 公式。

2. **prompt_hash 必须算**：每次 agent 调用前，对 prompt 模板算 hash 存进 model_meta。prompt 改了老 trace 能发现。

3. **references 三种方式**（DATA_RECORDING_SPEC §三）：编排类(chain/star)用 executor 注入，辩论类(graph/hybrid)用 prompt 自标 + LLM 抽取兜底。

4. **Single 拓扑特殊处理**：trace 为空，scores.json 的 M 全 null，只评 Y。
