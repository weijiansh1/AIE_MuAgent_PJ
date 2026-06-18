"""
judge/llm_judge.py — Y 线 LLM-as-Judge（GLM-5.1）

设计（PIPELINE 修正版 §5.5）：
  - 单 Judge：glm-5.1（主分析用，无交叉验证）
  - 只评 5 通用维度（completeness/accuracy/depth/coherence/actionability）
  - 每维度采样 3 次取中位
  - 加权聚合成主 Y ∈ [0,1]

6 工程规范：分项打分/1-5整数/多次采样/长度归一/独立实例/元评估。
依赖 backends/clients.py call_glm。
"""
from __future__ import annotations
import statistics

# 5 通用维度（两任务都评，进主 Y）
COMMON_DIMS = [
    ("completeness", "完整性", "", 1.0),
    ("accuracy", "准确性", "", 1.2),
    ("depth", "深度", "", 1.0),
    ("coherence", "连贯性", "", 0.8),
    ("actionability", "可用性", "", 0.8),
]

# 任务专属 rubric —— 每个维度针对任务类型细化"好的标准"
TASK_RUBRICS = {
    "activity": {
        "completeness": "每个环节是否可落地：有具体时间节点、负责人、预算数字、物料清单。仅泛泛描述（如'安排精彩节目'）=未覆盖；有具体可执行细节=覆盖。",
        "accuracy": "预算数字是否自洽（各项加起来=总额）、场地容量是否匹配人数、时间线是否合理。数字矛盾或明显不合理严重扣分。",
        "depth": "是否展示了维度间的协调关系：创意方案与预算的平衡、场地与人数/流程的匹配、执行流程与物料周期的衔接、风险与预案的对应。各维度孤立罗列最高3分。",
        "coherence": "方案是否一体而非拼接。前后是否有呼应（如预算分配与执行流程的资金需求一致）。",
        "actionability": "能否直接拿去执行。每个环节是否清楚'谁、什么时候、做什么、花多少钱'。空泛原则（如'做好风险管理'）低分。",
    },
    "fundamental": {
        "completeness": "每个投资判断是否有数据支撑（营收/利润/ROE等具体数字）。仅定性描述（如'盈利能力强'）而无数据=未覆盖。",
        "accuracy": "财务数据是否正确、可核实。引用的数字是否与原始数据一致。臆测或编造的数据严重扣分。",
        "depth": "是否有完整的推理链：财务表现→行业背景→估值逻辑→投资结论，各环节因果关系清晰。孤立堆砌财务数据（罗列但不解读）最高3分。",
        "coherence": "各维度分析是否自洽、不矛盾。如财务部分说高增长但估值部分说悲观，是否解释了原因。",
        "actionability": "是否有明确的投资结论（方向+估值区间+核心依据+风险）。模糊结论（如'建议关注'）低分。",
    },
}

TASK_LABEL = {"fundamental": "公司基本面分析", "activity": "活动策划"}

SCORE_PROMPT = """你是{task_label}领域的资深评审专家。你要对一份报告就【{dim_name}】维度严格评分。
宁可偏低也不要虚高。大多数报告应该在 2-4 分之间，5 分极少。

【报告（LaTeX源码）】
{report}

【评分维度】{dim_name}
【评分细则】{rubric}

【严格评分标准】
5 = 卓越（极少给）：有独到洞察，几乎无可挑剔。只有顶级专业报告才能获得。
4 = 良好：达到专业水准，内容扎实，仅有微小可改进之处。
3 = 合格（中位数）：基本达到要求，但存在明显不足。多数报告在此。
2 = 偏弱：内容浅薄、有错误、关键信息缺失。
1 = 不合格：该维度基本未涉及。

【关键评分原则（务必遵守）】
- 评的是【信息密度和专业质量】，不是篇幅长度。
  精炼的2页高质量分析 > 灌水的8页空洞罗列。
- 仅仅是"提到某个维度"不等于"覆盖了"——必须有实质性分析才算。
  一句话带过=未覆盖；有数据+分析+结论=覆盖。
- 对"泛泛而谈的完整"保持警惕：
  报告看起来什么都提了，但每个点都浅尝辄止 → 完整性最高3分。
- 奖励【跨维度关联分析】：如果报告展示了不同维度之间的因果关系、矛盾处理、
  权衡取舍（而非各维度孤立罗列），应在深度和连贯性上加分。
- 惩罚【堆砌式报告】：章节多但内容空洞、大量重复、缺乏专业判断 → 降分。

【输出格式】第一行只输出一个1-5的整数，第二行用一句话说明你给这个分的核心理由。
例如：
3
报告罗列了各维度但缺乏跨维度关联分析，推理链不完整。"""


def _parse_int(text: str) -> int:
    """解析第一行的1-5整数。"""
    import re
    first_line = (text or "").strip().split("\n")[0]
    m = re.search(r"\b([1-5])\b", first_line)
    return int(m.group(1)) if m else 3


def _parse_reason(text: str) -> str:
    """解析第二行起的理由。"""
    lines = (text or "").strip().split("\n")
    return " ".join(lines[1:]).strip() if len(lines) > 1 else ""


def score_report(report: str, task: str, llm_call, n_samples: int = 3) -> dict:
    """
    评一份报告，返回主 Y + 各维度明细 + 原始输出（供复查）。
    """
    per_dim = {}
    raw_outputs = {}  # 保存每个维度的原始LLM输出
    rubrics = TASK_RUBRICS.get(task, {})
    for key, name, _, weight in COMMON_DIMS:
        rubric = rubrics.get(key, "")
        prompt = SCORE_PROMPT.format(
            task_label=TASK_LABEL[task], report=report[:8000],
            dim_name=name, rubric=rubric)
        raws = []
        scores = []
        for _ in range(n_samples):
            raw = llm_call(prompt)
            raws.append(raw)
            scores.append(_parse_int(raw))
        raw_outputs[key] = raws
        per_dim[key] = round(statistics.median(scores), 2)

    # 加权聚合成 [0,1]
    items = [(per_dim[k], w) for k, _, _, w in COMMON_DIMS]
    wsum = sum(w for _, w in items)
    arith = sum(s * w for s, w in items) / wsum / 5.0
    # 几何平均（短板惩罚）
    p = 1.0
    for s, _ in items:
        p *= max(s, 1e-9)
    geom = (p ** (1/len(items))) / 5.0
    mn = min(s for s, _ in items) / 5.0

    return {
        "weighted_mean": round(arith, 3),
        "per_dim": per_dim,
        "geometric_mean": round(geom, 3),
        "min_score": round(mn, 3),
        "raw_outputs": raw_outputs,  # 各维度的原始LLM输出（含评分理由），供复查
    }
