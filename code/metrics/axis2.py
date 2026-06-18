"""
metrics/axis2.py — 轴二：通信行为纪律(R̄/B) + 内容合规(Ψ/Ω/Λ)

本版已砍 C(收敛) 和 Comp(约束遵守)，算法存档见
../导论课/通信质量基准_整合版/PIPELINE_修正版.md 附录§A。

依赖 axis1_fidelity._embed/_cosine（embedding 复用）。
"""
from __future__ import annotations
import re
import math
from collections import Counter
from models import Message
from metrics.axis1_fidelity import _embed, _cosine, split_clauses


# ============================================================
# 轴二A · R̄ 冗余率
# ============================================================
def redundancy(messages: list[Message], alpha=0.4, beta=0.6,
               ngram_n=4, tau_sem=0.75) -> float:
    """
    R̄ = mean_{t≥2} [α·R_lex + β·R_sem]
    R_lex = max Jaccard(4gram) vs 前文
    R_sem = max(0, cos - τ) vs 前文
    好方向 ↓。
    """
    if len(messages) <= 1:
        return 0.0

    def ngrams(text, n):
        toks = re.findall(r"[\w]+", text)
        toks = [t for t in toks if t]
        if len(toks) < n:
            return set(tuple(toks)) if toks else set()
        return {tuple(toks[i:i+n]) for i in range(len(toks)-n+1)}

    cache = [ngrams(m.content, ngram_n) for m in messages]
    per = []
    for t in range(1, len(messages)):
        r_lex = max((len(cache[t] & cache[k]) / max(len(cache[t] | cache[k]), 1)
                     for k in range(t) if cache[t] or cache[k]), default=0.0)
        emb_t = _embed(messages[t].content)
        r_sem = max((max(0.0, _cosine(emb_t, _embed(messages[k].content)) - tau_sem)
                     for k in range(t)), default=0.0)
        per.append(alpha * r_lex + beta * r_sem)
    return round(sum(per) / len(per), 4) if per else 0.0


# ============================================================
# 轴二A · B 话轮均衡度
# ============================================================
def turn_balance(messages: list[Message], exclude_hub: str | None = None) -> float:
    """
    B = [(1-G) + (1-D) + H] / 3
    G=Gini, D=主导指数, H=归一化Shannon熵。
    好方向 ↑（星形/组合排除Hub）。
    """
    counts_map = Counter(m.sender for m in messages)
    if exclude_hub and exclude_hub in counts_map:
        del counts_map[exclude_hub]
    counts = list(counts_map.values())
    if not counts:
        return 0.0
    N = sum(counts)
    if N == 0:
        return 0.0
    # Gini
    arr = sorted(counts)
    n = len(arr)
    s = sum(arr)
    g = (2 * sum((i+1)*arr[i] for i in range(n)) - (n+1)*s) / (n*s) if s > 0 else 0.0
    # 主导指数
    D = max(counts) / N
    # 归一化熵
    probs = [c/N for c in counts if c > 0]
    H_raw = -sum(p * math.log2(p) for p in probs) if probs else 0.0
    H = H_raw / math.log2(len(counts)) if len(counts) > 1 else 0.0
    return round(((1-g) + (1-D) + H) / 3, 4)


# ============================================================
# 轴二B · Ψ 事实一致性
# ============================================================
_NUM_RE = re.compile(r"([\u4e00-\u9fa5A-Za-z]{2,8})[^\d]{0,6}?(\d+(?:\.\d+)?)\s*(%|亿|万|倍|元)?")


def fact_consistency(messages: list[Message]) -> float:
    """
    Ψ：被≥2 agent 引用的数值实体的变异一致性。
    sim = max(0, 1-2·CV)。好方向 ↑（硬门槛）。
    """
    triples = []
    for m in messages:
        for match in _NUM_RE.finditer(m.content):
            ent, val, unit = match.group(1), match.group(2), match.group(3) or ""
            try:
                triples.append((ent + unit, float(val), m.sender))
            except ValueError:
                continue
    by_ent = {}
    for ent, val, ag in triples:
        by_ent.setdefault(ent, []).append((val, ag))
    multi = {e: vs for e, vs in by_ent.items()
             if len({a for _, a in vs}) >= 2}
    if not multi:
        return 1.0
    sims = []
    for vs in multi.values():
        vals = [v for v, _ in vs]
        mu = sum(vals) / len(vals)
        if abs(mu) < 1e-9:
            continue
        cv = (sum((v-mu)**2 for v in vals)/len(vals))**0.5 / abs(mu)
        sims.append(max(0.0, 1 - 2*cv))
    return round(sum(sims)/len(sims), 4) if sims else 1.0


# ============================================================
# 轴二B · Ω 维度覆盖
# ============================================================
TASK_DIMS = {
    "fundamental": ["财务健康", "行业地位", "管理层能力", "宏观风险", "估值水平", "成长性"],
    "activity": ["需求目标", "预算", "场地物料", "创意主题", "执行流程", "风险应急"],
}
DIM_KEYWORDS = {
    "财务健康": ["营收", "利润", "ROE", "现金流", "负债", "毛利", "净利", "EPS"],
    "行业地位": ["市场份额", "行业", "竞争", "对手", "格局", "排名", "GICS"],
    "管理层能力": ["管理层", "CEO", "治理", "高管", "资本配置"],
    "宏观风险": ["宏观", "利率", "通胀", "政策", "汇率", "经济"],
    "估值水平": ["估值", "PE", "PB", "市值", "DCF", "贵", "便宜", "价格区间"],
    "成长性": ["增长", "成长", "扩张", "潜力", "增速"],
    "需求目标": ["需求", "目标", "主题", "宗旨", "诉求"],
    "预算": ["预算", "成本", "费用", "万元", "开销", "花费", "租金"],
    "场地物料": ["场地", "物料", "设备", "布置", "容纳", "场馆", "容量"],
    "创意主题": ["创意", "主题", "亮点", "设计", "环节", "节目"],
    "执行流程": ["流程", "执行", "时间", "安排", "议程", "步骤", "时间轴"],
    "风险应急": ["风险", "应急", "预案", "备选", "意外", "保险", "雨天"],
}


def dimension_coverage(messages: list[Message], task: str, M: int = 2) -> float:
    """Ω：必要维度中被≥M条消息覆盖的比例。好方向 ↑。"""
    dims = TASK_DIMS.get(task, [])
    if not dims:
        return 0.0
    counts = {d: 0 for d in dims}
    for m in messages:
        for d in dims:
            if any(kw in m.content for kw in DIM_KEYWORDS.get(d, [])):
                counts[d] += 1
    covered = sum(1 for d in dims if counts[d] >= M)
    return round(covered / len(dims), 4)


# ============================================================
# 轴二B · Λ 逻辑闭环率
# ============================================================
_OPEN_MARKERS = ["？", "?", "需要关注", "值得研究", "风险在于", "有待", "尚不清楚"]


def closure_rate(messages: list[Message], sim_threshold: float = 0.45) -> float:
    """
    Λ：开放问题在后续被语义回应的比例。好方向 ↑。
    """
    open_qs = [(i, m) for i, m in enumerate(messages)
               if any(mk in m.content for mk in _OPEN_MARKERS)]
    if not open_qs:
        return 1.0
    closed = 0
    for idx, qm in open_qs:
        q_emb = _embed(qm.content)
        for j in range(idx+1, len(messages)):
            if _cosine(q_emb, _embed(messages[j].content)) >= sim_threshold:
                closed += 1
                break
    return round(closed / len(open_qs), 4)
