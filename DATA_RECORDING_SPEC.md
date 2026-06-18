# 通信数据记录与管理规范

> 本文档定义：trace 怎么记、怎么存、怎么管理，才能让结果**可复现、有源可循、可独立验证**。
> 这是整个正式实验的命根子。旧 `log/` 的问题就是通信记录散落、格式随拓扑变、无种子无版本——本规范根除这些问题。
>
> 依赖：autogen v0.4+ AgentChat。详见 `config/models.json`。

---

## 一、可复现性的重新定义（重要前提）

LLM 非完全确定性（同 prompt+seed 可能不同输出）。所以"可复现"在本实验里分三层：

| 层次 | 能不能 | 靠什么 |
|---|---|---|
| 比特级复现（完全相同 trace） | ❌ 不可能 | LLM 非确定性 |
| **统计复现**（多次重复的分布稳定） | ✅ | 固定 seed+temp+多次采样取中位 |
| **分析复现**（拓扑排行/中介结论稳定） | ✅ | trace 完整记录 + config 固化 |

**核心策略**：既然比特级不可复现，"可复现"靠**把每次 run 的完整上下文冻结下来**——任何人拿到这份冻结的 trace，能重算指标、重做分析、独立验证。可复现性不靠"重跑出一样的 trace"，而靠"trace 本身完整、自描述、可追溯"。

---

## 二、标准化 trace schema（核心）

每个 run 的 `trace.jsonl` 每行一条消息（JSONL，UTF-8）。字段：

```json
{
  "turn": 1,
  "turn_id": "fundamental_0001__star__seed_301__turn_1",
  "sender": "financial",
  "receiver": "coordinator",
  "routing_source": "explicit",
  "phase": "specialist",
  "msg_type": "statement",
  "content": "（消息正文，UTF-8，不截断）",
  "references": ["fundamental_0001__star__seed_301__turn_0"],
  "selector_decision": null,
  "constraint_mode": "strict",
  "model_meta": {
    "model": "deepseek-v4-flash",
    "temperature": 0.3,
    "seed": 301,
    "prompt_hash": "a1b2c3d4",
    "prompt_template_id": "financial_specialist_v1"
  },
  "timestamp": "2026-06-15T10:23:01Z"
}
```

### 字段语义（逐个敲定）

| 字段 | 类型 | 说明 | 谁用 |
|---|---|---|---|
| `turn` | int | 全局递增时序（从1起）。**不是每agent自己数** | B(话轮均衡)、Φ时序、Λ闭环 |
| `turn_id` | str | `{run_id}__turn_{n}`，全局唯一，被 references 引用 | references 指向 |
| `sender` | str | 发送方 agent_id | Φ、B、Ψ |
| `receiver` | str | 接收方 agent_id；`broadcast`=全员可见 | Φ（决定点对点/union） |
| `routing_source` | str | `explicit`(编排) / `selector`(autogen选) / `broadcast` | Φ 选公式 |
| `phase` | str | `specialist`/`debate`/`synthesis` | 拓扑特异、阶段切分 |
| `msg_type` | str | `statement`/`question`/`challenge`/`assign`/`confirm` | Λ（找开放问题） |
| `content` | str | 消息正文，UTF-8，**不截断** | 所有文本类指标 |
| `references` | list[str] | 显式引用的前序 `turn_id` 列表 | Φ引用判定、Λ闭环 |
| `selector_decision` | obj\|null | 若 routing_source=selector，记 selector 选了谁、理由摘要 | graph/hybrid 诊断 |
| `constraint_mode` | str | `strict`/`loose`（stage C 约束消融用） | 约束消融分组 |
| `model_meta` | obj | 这次调用的模型参数（可追溯） | 复现、版本检查 |
| `model_meta.prompt_hash` | str | prompt 模板的 hash | **prompt 改了能发现** |
| `model_meta.prompt_template_id` | str | prompt 模板版本号 | 复现 |
| `timestamp` | ISO8601 | 生成时刻 | 审计 |

### 关键设计原则

1. **turn 全局递增**：不是每 agent 自己数。这样 B 和 Φ 时序都正确。
2. **references 用 turn_id**：不用文本里"前述"这种模糊引用。这样 Φ 引用判定和 Λ 闭环是精确的。
3. **prompt_hash**：prompt 模板改了，老 trace 的 hash 对不上，立刻发现"这批数据是旧 prompt 跑的"。
4. **content 不截断**：截断会让 embedding/匹配失真。长消息原样存。
5. **routing_source 区分三种通信模式**：这是 autogen 适配的关键（见 §三）。

---

## 三、autogen 适配：五种拓扑怎么搭、trace 怎么记

| 拓扑 | autogen 实现 | routing_source | receiver | 说明 |
|---|---|---|---|---|
| **single** | 单 `AssistantAgent`，无 GroupChat | — | — | 零通信，trace 为空，只评 Y |
| **chain** | 显式串行编排（手动调每个 agent） | `explicit` | 下一个 agent | 强制 A1→A2→...，receiver 明确 |
| **star** | 显式编排（叶子并行产出→coordinator） | `explicit` | coordinator | 叶子→Hub，receiver=Hub |
| **graph** | `SelectorGroupChat`（LLM selector 选 speaker） | `selector` | `broadcast` | emergent 发言，selector_decision 记录选择 |
| **hybrid** | 分组：叶子星形→Hub→`SelectorGroupChat`(推理区) | 混合 | 按阶段 | 收集区 explicit，推理区 selector |

### SelectorGroupChat 的 trace 记录（关键）

graph 用 `SelectorGroupChat` 时，autogen 让一个 LLM selector 每轮选下一个 speaker。这时：
- `receiver` = `broadcast`（autogen 默认所有消息对所有 agent 可见）
- `routing_source` = `selector`
- `selector_decision` = `{"selected": "valuation", "reason_summary": "前文财务提到估值，需估值方接话"}`

**这不是缺陷，是 graph 拓扑的真实特性**。Φ 计算时遇到 broadcast 边用 union 公式（所有接收方 clause 池合并），而不是点对点。trace 如实记录，不强加点对点。

### references 怎么填（显式 turn_id 引用）

三种方式，按可靠性排序：
1. **Agent 输出时自标**（最可靠）：prompt 里要求 Agent 在引用前文时标注 `[ref:turn_3]`，后处理解析成 references。需要 prompt 设计配合。
2. **executor 注入上下文时记录**（中等）：chain/star 编排时，executor 知道喂给 agent 的前文是哪些 turn，直接写进 references。
3. **事后 LLM 抽取**（兜底）：对没自标的 content，用 GLM-5.1 判定"这段话引用了哪些前序 turn"。

**正式实验用方式 1+2 组合**：编排类拓扑(chain/star)用方式2（executor 知道），辩论类(graph/hybrid)用方式1（prompt 强制自标）+ 方式3兜底。

### Graph/Hybrid 推理区的自适应停止（关键）

Graph 和 Hybrid 的推理区用 `SelectorGroupChat`，停止方式 = **自适应 + max_rounds 兜底**（详见 `config/thresholds.json#graph_convergence`）。

**两种停止原因必须区分记录**：
- **自然收敛**：连续 W=3 轮新消息与前文语义冗余 > 0.85，selector 正常判停
- **撞 max_rounds 被截断**：达到 max_rounds=20 仍没收敛，强制停

trace 里每条消息不记这个，而是在 **manifest.json** 里记 run 级的停止信息：

```json
// manifest.json 追加字段（graph/hybrid 专属）
"graph_termination": {
  "stop_reason": "converged" | "truncated",
  "n_rounds": 8,
  "convergence_round": 8,        // 若converged，在第几轮达成收敛
  "max_rounds": 20
}
```

**为什么必须区分**：自然收敛是健康的"达成一致"，撞上限被截断是"没说完被掐断"——两者通信质量完全不同。分析时：
- `truncated=True` 的 run 单独标记，不 cherry-pick 删除，但在报告里透明声明占比
- 中介分析把 `n_rounds` 作协变量控制（Y=β0+β1·topology+β2·n_rounds+β3·M+ε）

**max_rounds 的作用不是破坏自然性**，是给不可靠的 LLM selector 兜底（autogen 官方要求 SelectorGroupChat 必配 max_turns）。正常收敛（5-12 轮）碰不到上限，只有失控循环被兜住。

---

## 四、三级追溯链（有源可循）

```
分析结果（summary.csv 某行的 CommScore=0.87）
        ↑ analyze.py 从 trace 算出来的（指标算法见 PIPELINE 修正版 §五）
每 run 的 scores.json（M 各指标 + Y_glm51）
        ↑ 从 trace.jsonl 算出来的
每 run 的 trace.jsonl + manifest.json  ← 冻结的完整上下文
        ↑ 怎么生成的
config/（种子/模型/阈值/矩阵）+ code/（git hash）+ data_raw/（带 manifest）
```

### 每 run 的 manifest.json（追溯锚）

```json
{
  "run_id": "fundamental_0001__star__seed_301",
  "task": "fundamental",
  "instance_id": "fundamental_0001",
  "topology": "star",
  "seed": 301,
  "stage": "A",
  "config_refs": {
    "models": "config/models.json",
    "topology": "config/topologies.yaml#star",
    "thresholds": "config/thresholds.json",
    "matrix": "config/matrix.yaml#stage_A"
  },
  "code_git_hash": "a1b2c3d",
  "data_source": "data_raw/fundamental/kaggle_finance.csv (manifest: fundamental.kaggle_finance_csv)",
  "agent_model": "deepseek-v4-flash",
  "agent_temperature": 0.3,
  "autogen_version": "0.4.x",
  "n_messages": 9,
  "generated_at": "2026-06-15T10:30:00Z",
  "prompt_template_versions": {
    "financial_specialist": "v1",
    "coordinator": "v1"
  }
}
```

### data_raw 的 manifest（数据有源）

`data_manifest.json` 每个文件记录：source/source_url/acquired_date/version/fields/synthetic。详见已建文件。

---

## 五、数据管理：目录与命名

### run 目录命名（确定性，可枚举）

```
runs/{task}/{instance_id}/{topology}/seed_{N}/
  例: runs/fundamental/fundamental_0001/star/seed_301/
```

- 固定结构，能从 (task, instance, topology, seed) 唯一确定路径
- `run_id` = `{instance_id}__{topology}__seed_{N}`，与 trace 的 turn_id 前缀一致

### 每个 run 的产物（固定 5 件套）

```
seed_301/
├── input.json        ← 该 run 的输入快照（任务数据副本，含 instance 内容）
├── trace.jsonl       ← 通信记录（§二 schema）
├── final_answer.md   ← 最终报告（coordinator/报告撰写 agent 的产出）
├── scores.json       ← M 各指标 + Y_glm51（从 trace + answer 算出）
└── manifest.json     ← 复现信息（§四）
```

### analysis/ 的产物

```
analysis/
├── per_run/          ← 每 run 的指标明细 CSV（一行一 run）
├── summary.csv       ← 全配置汇总长表（进中介分析）
├── meta/             ← 元评估（指标有效性验证）
└── figures/          ← 图表，每张图标注生成它的脚本路径
```

---

## 六、可复现性检查清单（每批数据跑完做）

跑完一批 run，用这个清单验证可复现性：

- [ ] 每个 run 的 5 件套齐全（input/trace/answer/scores/manifest）
- [ ] trace.jsonl 每行字段齐全（§二 schema，无 null 关键字段）
- [ ] manifest.json 的 config_refs 指向当前 config 版本
- [ ] manifest.json 的 code_git_hash 与当前代码一致
- [ ] trace 里所有 prompt_hash 与当前 prompt 模板一致（prompt 没漂）
- [ ] data_raw 文件未变动（用文件 hash 校验）
- [ ] 同配置多次重复的 Y/M 分布稳定（变异系数 < 0.2）
- [ ] Single 拓扑的 trace 为空、M 为 null（零通信验证）

---

## 七、与旧 log/ 的根本区别

| 维度 | 旧 log/ | 本规范 |
|---|---|---|
| 格式 | .md，随拓扑变 | 统一 JSONL schema |
| 路由 | 要从内容猜 | 显式 receiver + routing_source |
| 引用 | 文本里"前述" | 显式 turn_id |
| 种子 | 无 | config/seeds.json 固定 |
| 版本 | 无 | manifest 记 git_hash + prompt_hash |
| 数据来源 | 无说明 | data_manifest 每文件有源 |
| 可复现 | ❌ | ✅ 统计复现 + 分析复现 |

---

## 八、诚实性边界

1. **比特级不可复现**：LLM 非确定性，重跑不会得到完全相同的 trace。但统计分布和分析结论应稳定（元评估验证）。
2. **prompt_hash 保护的是"prompt 没改"**，不能保证 LLM 行为没变（模型供应商可能静默更新 deepseek-v4-flash）。manifest 记 model 名，但无法检测供应商的后端变更——这是已知局限。
3. **references 的方式1（Agent自标）依赖 prompt 配合**：如果 Agent 不按规定标引用，方式3（LLM抽取）兜底，但有误判风险。元评估的合成注入检验能发现 references 抽取是否失准。
4. **Single 基线无 trace**：零通信，M 全 null，只参与 Y 比较。这是设计如此，不是缺失。
