# 评价指标定义与数学公式

> 所有指标的完整定义、数学公式、好方向、适用范围。
> 设计依据：PIPELINE_修正版.md

---

## 评价体系总览

```
M (通信质量)                         Y (产出质量)
├── 轴一 · 信息保真度 Φ              ├── completeness 完整性
├── 轴二A · 行为纪律                 ├── accuracy 准确性
│     R̄ / B                         ├── depth 深度
├── 轴二B · 内容合规                 ├── coherence 连贯性
│     Ψ / Ω / Λ                     └── actionability 可用性
├── 轴二C · 冲突分析
│     ConflictFreq / ResolveRate / Stalemate
└── 拓扑特异 (可选)
```

---

## 轴一：信息保真度 Φ

### 定义
发送方的信息被接收方保留的程度。用 clause 级 embedding 软匹配实现。

### 数学公式

**单 clause 保留度**（保留 = 接收方有语义相似的 clause）：
$$\text{retain}(s, T) = \text{clip}\left(\frac{\max_{t \in T} \cos(\text{emb}(s), \text{emb}(t)) - \tau_{low}}{\tau_{high} - \tau_{low}}, 0, 1\right)$$

其中 $s$ 是发送方的一个 clause，$T$ 是接收方的 clause 集合，$\tau_{high}=0.75$, $\tau_{low}=0.45$。

**单接收方保真度**（min 截断语义版）：
$$\rho_j = \frac{1}{|\mathcal{S}_j|} \sum_{s \in \mathcal{S}_j} \text{retain}(s, R_j)$$

其中 $\mathcal{S}_j$ 是接收方 $j$ 可达的发送方 clause 池，$R_j$ 是 $j$ 自己产出的 clause 集。

**系统级指标**：
$$\Phi_{\text{recv}} = \frac{1}{M} \sum_{j=1}^{M} \rho_j \quad \text{（接收侧平均）}$$

$$\Phi_{\text{sys}} = \frac{1}{|S|} \sum_{s \in S} \text{retain}(s, R_{\text{union}}) \quad \text{（union 效应）}$$

**冗余覆盖收益**：$\Delta = \Phi_{\text{sys}} - \Phi_{\text{recv}}$

**不变式**：$\Phi_{\text{sys}} \geq \Phi_{\text{recv}}$

- 好方向：↑
- 适用：所有非 Single 拓扑
- Single：Φ 全 null（零通信）

---

## 轴二A：通信行为纪律

### R̄ 冗余率

**定义**：通信消息中与前文重复的比例（词汇 + 语义双重）。

$$R(m^{(t)}) = \alpha \cdot R_{\text{lex}}(m^{(t)}) + \beta \cdot R_{\text{sem}}(m^{(t)})$$

$$R_{\text{lex}} = \max_{k<t} \text{Jaccard}(\text{4gram}(m_t), \text{4gram}(m_k))$$

$$R_{\text{sem}} = \max_{k<t} \max(0, \cos(\text{emb}(m_t), \text{emb}(m_k)) - \tau_{\text{sem}})$$

$$\bar{R} = \frac{1}{T-1} \sum_{t=2}^{T} R(m^{(t)})$$

- 参数：$\alpha=0.4$, $\beta=0.6$, $\tau_{\text{sem}}=0.75$
- 好方向：↓（但需配合 Φ 看，上下文压缩时冗余假性下降）

### B 话轮均衡度

**定义**：各 agent 发言次数的均衡程度。

$$B = \frac{(1-G) + (1-D) + H}{3}$$

$$G = \text{Gini 系数}(n_1, ..., n_K)$$

$$D = \frac{\max_k n_k}{N} \quad \text{（主导指数）}$$

$$H = \frac{-\sum_k p_k \log_2 p_k}{\log_2 K} \quad \text{（归一化 Shannon 熵）}$$

- 好方向：↑
- Star/Hybrid 排除 Hub 后计算

---

## 轴二B：内容合规

### Ψ 事实一致性（硬门槛）

**定义**：被多个 agent 引用的数值实体的一致程度。

抽取 $(entity, value, agent)$ 三元组，仅保留被 $\geq 2$ 个 agent 引用的实体。

数值型：$\text{sim} = \max(0, 1 - 2 \cdot CV)$，其中 $CV = \sigma/\mu$（变异系数）

定性型：$\text{sim} = \min_{i,j} \cos(\text{emb}(v_i), \text{emb}(v_j))$

$$\Psi = \overline{\text{sim}} \quad \text{（所有共享实体的平均）}$$

- 好方向：↑
- 硬门槛：$\Psi < \tau_\Psi (=0.3)$ → 判通信失败

### Ω 维度覆盖

**定义**：任务必要维度被覆盖的比例。

$$D_q \text{ 被覆盖} \iff \text{count}(D_q) \geq M (=2)$$

$$\Omega = \frac{|\{D_q : \text{被覆盖}\}|}{|\mathcal{D}|}$$

- 好方向：↑
- 必要维度：fundamental 6 维 / activity 6 维

### Λ 逻辑闭环率

**定义**：通信中提出的开放问题在后续被回应的比例。

$$\Lambda = \frac{|\{q \in \mathcal{Q} : \exists\, t > t_q, \cos(\text{emb}(q), \text{emb}(m_t)) \geq \tau_{\text{sim}}\}|}{|\mathcal{Q}|}$$

- $\mathcal{Q}$：开放问题集（含"？""需关注""风险在于"等标记）
- $\tau_{\text{sim}}=0.45$
- 好方向：↑

---

## 轴二C：冲突分析（Graph/Hybrid 特异）

### ConflictFreq 冲突频率

$$\text{ConflictFreq} = \frac{|\{m : m.\text{type} = \text{challenge}\}|}{|\{m : m.\text{type} \in \{\text{statement}, \text{challenge}\}\}|}$$

- 无绝对好方向（需结合 ResolveRate 看）

### ResolveRate 冲突解决率

一次冲突 = 一条 challenge 消息。被解决 ⟺ 后续存在 confirm 消息或被质疑方语义改口。

$$\text{ResolveRate} = \frac{|\text{被解决的冲突}|}{|\text{总冲突}|}$$

- 好方向：↑

### Stalemate 僵持度

$$\text{Stalemate} = 1 - \text{ResolveRate}$$

---

## 主评分聚合

### CommScore

层 0 硬门槛：$\Psi < 0.3$ → 通信失败，CommScore = null

层 1 几何平均：

$$\text{CommScore} = \Phi_{\text{recv}}^{0.35} \cdot \Phi_{\text{sys}}^{0.35} \cdot \Omega^{0.30}$$

- Single：CommScore = null（零通信）
- 几何平均：短板效应，任一维度→0 拉低总分

---

## Y 产出质量（LLM-as-Judge）

### 评分方式
Judge 模型（deepseek-v4-pro）对报告逐维度打分（1-5 整数）。

### 聚合

$$Y = \frac{\sum_i s_i \cdot w_i}{5 \cdot \sum_i w_i} \quad \in [0,1]$$

| 维度 | 权重 |
|---|---|
| completeness 完整性 | 1.0 |
| accuracy 准确性 | 1.2 |
| depth 深度 | 1.0 |
| coherence 连贯性 | 0.8 |
| actionability 可用性 | 0.8 |

---

## 协变量

### n_rounds
Graph/Hybrid 推理区的实际通信轮数。分析时作协变量控制。

### stop_reason
`converged`（自然收敛）或 `truncated`（撞 max_rounds）。
