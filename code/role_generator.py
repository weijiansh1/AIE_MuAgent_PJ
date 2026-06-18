"""
role_generator.py — 角色生成器（工作协作范式）

核心：agent 是"干自己工作的专业人员"，不是"聊天者"。
需要别人的信息时，在输出里用 [REQUEST:角色名] 标记。

行为模板随拓扑变：
  generalist  : Single 全栈
  worker      : Chain 流水线工位（串行）
  specialist  : Star 叶子专家（并行）
  synthesizer : Star/Hybrid Hub 综合者
  collaborator: Graph 自由协作（全连接权限）
  collector   : Hybrid 收集区
  reasoner    : Hybrid 推理区
"""
from __future__ import annotations

CAPABILITIES = {
    "fundamental": {
        "财务健康": {"expertise": "营收/利润/ROE/EPS/现金流/负债率分析", "priority": 0},
        "估值水平": {"expertise": "PE/PB估值、合理价格区间判断", "priority": 0},
        "行业地位": {"expertise": "市场份额、竞争优势、行业格局", "priority": 1},
        "成长性": {"expertise": "营收增速、利润趋势、研发投入、潜力", "priority": 1},
        "管理层能力": {"expertise": "资本配置效率、历史决策成效、治理", "priority": 2},
        "宏观风险": {"expertise": "利率周期、行业政策、汇率、经济环境", "priority": 2},
    },
    "activity": {
        "预算": {"expertise": "预算分配、成本控制、ROI分析", "priority": 0},
        "执行流程": {"expertise": "时间轴、人员分工、关键节点", "priority": 0},
        "创意主题": {"expertise": "主题设计、亮点环节、互动创意", "priority": 1},
        "场地物料": {"expertise": "场地选择、容量匹配、物料清单", "priority": 1},
        "需求目标": {"expertise": "需求梳理、目标定义、成功标准", "priority": 2},
        "风险应急": {"expertise": "风险识别、应急预案、安全保障", "priority": 2},
    },
}

TASK_LABEL = {
    "fundamental": "公司基本面投资分析",
    "activity": "活动策划方案设计",
}

CHAIN_WORKFLOW = {
    "fundamental": ["财务健康", "行业地位", "成长性", "估值水平", "宏观风险", "管理层能力"],
    "activity": ["需求目标", "创意主题", "场地物料", "预算", "执行流程", "风险应急"],
}


def select_dimensions(task: str, n: int) -> list[str]:
    """[已弃用] 旧逻辑：按优先级选 n 个维度。N少时维度不全，污染实验。"""
    caps = CAPABILITIES[task]
    return sorted(caps.keys(), key=lambda d: caps[d]["priority"])[:n]


def assign_dimensions(task: str, n_specialists: int) -> list[list[str]]:
    """
    把全部 6 个维度均匀分配给 n_specialists 个 specialist。
    每个 specialist 至少管 1 个维度，N 少时身兼多职。
    返回 [[维度1,维度2], [维度3], ...]，长度 = n_specialists，所有维度都被覆盖。

    例：task=fundamental, n=2 → [['财务健康','估值水平','行业地位'], ['成长性','宏观风险','管理层能力']]
        task=fundamental, n=6 → [['财务健康'], ['估值水平'], ...] 每人1维
        task=fundamental, n=9 → 前6人各1维，后3人也各分1维（重复，产生冗余对比）
    """
    all_dims = list(CAPABILITIES[task].keys())  # 6 个维度，固定顺序
    k = len(all_dims)  # 6

    if n_specialists <= k:
        # N ≤ 6：均匀分配，前面的 agent 多担一维
        assignments = [[] for _ in range(n_specialists)]
        for i, dim in enumerate(all_dims):
            assignments[i % n_specialists].append(dim)
        return assignments
    else:
        # N > 6：前 k 个各管 1 维，多余的 agent 重复分配维度（冗余/对比）
        assignments = [[dim] for dim in all_dims]
        for i in range(n_specialists - k):
            assignments[i % k].append(all_dims[i % k])
        return assignments


# ============================================================
# 工作协作范式的 prompt 模板
# ============================================================
def _generalist_prompt(task: str) -> str:
    dims = "、".join(CAPABILITIES[task].keys())
    label = TASK_LABEL[task]
    return (
        f"你是一名资深{label}专家。你将独立完成完整的{label}。\n"
        f"需要覆盖所有维度：{dims}。\n\n"
        f"【你的任务】基于提供的任务数据，独立完成一份完整的{label}报告。\n"
        f"【输出要求】输出完整的 LaTeX 文档（ctexart 文档类），含标题、"
        f"\\section章节、必要时用 tabular 表格和 itemize 列表。\n"
        f"报告应专业、结构清晰。只输出 LaTeX 源码，不输出其他解释。"
    )


def _worker_prompt(task: str, dims: list[str], position: int, n: int,
                   upstream_dims: list[str] | None, downstream_dims: list[str] | None) -> str:
    label = TASK_LABEL[task]
    dim_str = "、".join(dims)
    expertise_list = "\n".join(f"  - {d}：{CAPABILITIES[task][d]['expertise']}" for d in dims)
    upstream_desc = ("你是第一环，直接基于原始任务数据分析。"
                     if position == 1
                     else f"你的上游负责【{'、'.join(upstream_dims)}】。你能看到他的分析结论。")
    downstream_desc = (f"\n完成后，你的分析会被传给下游。"
                       if downstream_dims else "")
    return (
        f"你是{label}流水线上的工位，负责【{dim_str}】。\n"
        f"你的专业领域：\n{expertise_list}\n\n"
        f"【你的位置】第{position}/{n}环。{upstream_desc}{downstream_desc}\n\n"
        f"【你的任务】聚焦你负责的维度，产出本环节分析。\n"
        f"如果你需要上游没有提供的数据，在分析末尾标注："
        f"[REQUEST:上游维度名] 需要的具体数据\n"
        f"（仅当确实需要时才标注，不需要则不标）"
    )


def _specialist_prompt(task: str, dims: list[str]) -> str:
    """支持多维度（N少时一个agent管多个维度）。"""
    label = TASK_LABEL[task]
    dim_str = "、".join(dims)
    expertise_list = "\n".join(f"  - {d}：{CAPABILITIES[task][d]['expertise']}" for d in dims)
    return (
        f"你是{label}团队的专家，负责以下维度：{dim_str}\n"
        f"你的专业领域：\n{expertise_list}\n\n"
        f"【你的任务】深挖你负责的维度，每个维度产出专业分析。\n"
        f"其他维度有别的专家负责。给出数据支撑和明确结论。"
    )


def _synthesizer_prompt(task: str) -> str:
    label = TASK_LABEL[task]
    dims = "、".join(CAPABILITIES[task].keys())
    return (
        f"你是{label}团队的首席分析师，负责综合所有专家的结论。\n\n"
        f"【你的任务】综合各维度专家的分析，产出完整的{label}报告。\n"
        f"覆盖全部维度：{dims}。处理维度间的关联和矛盾。\n\n"
        f"【输出要求】输出完整的 LaTeX 文档（ctexart），含标题、"
        f"\\section章节、tabular表格、itemize列表。\n"
        f"只输出 LaTeX 源码。"
    )


def _collaborator_prompt(task: str, dims: list[str]) -> str:
    """Graph 自由协作的 agent。支持多维度。"""
    label = TASK_LABEL[task]
    dim_str = "、".join(dims)
    expertise_list = "\n".join(f"  - {d}：{CAPABILITIES[task][d]['expertise']}" for d in dims)
    my_set = set(dims)
    other_dims = [d for d in CAPABILITIES[task] if d not in my_set]
    colleagues = "、".join(other_dims)
    return (
        f"你是{label}团队的专家，负责维度：{dim_str}\n"
        f"你的专业领域：\n{expertise_list}\n"
        f"你的同事负责：{colleagues}\n\n"
        f"【你的任务】完成你负责维度的专业分析。\n\n"
        f"【协作规则 - 重要】你几乎一定需要同事的信息才能做出完整分析。\n"
        f"请在分析末尾标注至少一个请求：\n"
        f"  [REQUEST:同事维度名] 你需要什么具体信息\n"
        f"思考一下：你的分析，哪些地方需要别的维度的数据支撑？\n\n"
        f"【质疑规则】如果你认为某同事的数据/结论有误：\n"
        f"  [CHALLENGE:同事维度名] 你的质疑和依据\n"
        f"如果被同事有效反驳，标注 [CONFIRM]。\n"
        f"当所有分歧解决，标注 [APPROVED]。"
    )


def _collector_prompt(task: str, dims: list[str]) -> str:
    label = TASK_LABEL[task]
    dim_str = "、".join(dims)
    expertise_list = "\n".join(f"  - {d}：{CAPABILITIES[task][d]['expertise']}" for d in dims)
    return (
        f"你是{label}团队的数据采集员，负责维度：{dim_str}\n"
        f"你的专业领域：\n{expertise_list}\n\n"
        f"【你的任务】从任务数据中提取与你负责维度相关的关键事实。\n"
        f"不做推理判断，只采集事实（数字、事件、关系）。\n"
        f"【输出】事实清单（结构化，简洁）。"
    )


def _reasoner_prompt(task: str, dims: list[str]) -> str:
    label = TASK_LABEL[task]
    dim_str = "、".join(dims)
    expertise_list = "\n".join(f"  - {d}：{CAPABILITIES[task][d]['expertise']}" for d in dims)
    my_set = set(dims)
    other_dims = [d for d in CAPABILITIES[task] if d not in my_set]
    colleagues = "、".join(other_dims)
    return (
        f"你是{label}团队的推理专家，负责维度：{dim_str}\n"
        f"你的专业领域：\n{expertise_list}\n"
        f"你的同事负责：{colleagues}\n\n"
        f"【你的任务】基于首席分析师提供的事实汇总，"
        f"对你负责的维度进行深度推理和判断。\n\n"
        f"【协作规则】需要同事信息时标注 [REQUEST:维度名]。\n"
        f"质疑时标注 [CHALLENGE:维度名]，接受时标注 [CONFIRM]。\n"
        f"分歧解决后标注 [APPROVED]。"
    )


# ============================================================
# 角色生成主函数
# ============================================================
def generate_roles(topology: str, task: str, n_agents: int) -> list[dict]:
    if topology == "single":
        return [{"agent_id": "analyst", "role": "全栈分析师",
                 "dimension": None, "system_prompt": _generalist_prompt(task)}]

    if topology == "chain":
        # Chain：按工作流顺序排列，覆盖全部6维度
        workflow = CHAIN_WORKFLOW[task]  # 6维，有因果顺序
        n_specs = n_agents - 1
        # 把6个维度均匀分配到 n_specs 个工位，保持工作流顺序
        assignments = assign_dimensions(task, n_specs)
        # assign_dimensions 用默认顺序，但 Chain 需要工作流顺序
        # 重新按 CHAIN_WORKFLOW 排列
        if n_specs <= len(workflow):
            assignments = [workflow[i::n_specs] for i in range(n_specs)]
        else:
            assignments = [[d] for d in workflow]
            for i in range(n_specs - len(workflow)):
                assignments[i % len(workflow)].append(workflow[i % len(workflow)])
        roles = []
        for i, dims in enumerate(assignments):
            up = assignments[i-1] if i > 0 else None
            down = assignments[i+1] if i < len(assignments)-1 else None
            roles.append({
                "agent_id": f"agent_{i+1}", "role": "、".join(dims)+"工位",
                "dimensions": dims, "dimension": dims[0], "position": i+1,
                "upstream": up, "downstream": down,
                "system_prompt": _worker_prompt(task, dims, i+1, n_agents, up, down)})
        roles.append({"agent_id": "coordinator", "role": "报告撰写",
                      "dimension": None, "position": n_agents,
                      "system_prompt": _synthesizer_prompt(task)})
        return roles

    if topology == "star":
        assignments = assign_dimensions(task, n_agents-1)
        roles = []
        for i, dims in enumerate(assignments):
            roles.append({
                "agent_id": f"agent_{i+1}", "role": "、".join(dims) + "专家",
                "dimensions": dims, "dimension": dims[0],
                "system_prompt": _specialist_prompt(task, dims)})
        roles.append({"agent_id": "coordinator", "role": "首席分析师",
                      "dimension": None, "system_prompt": _synthesizer_prompt(task)})
        return roles

    if topology == "graph":
        assignments = assign_dimensions(task, n_agents-1)
        roles = []
        for i, dims in enumerate(assignments):
            roles.append({
                "agent_id": f"agent_{i+1}", "role": "、".join(dims) + "协作",
                "dimensions": dims, "dimension": dims[0],
                "system_prompt": _collaborator_prompt(task, dims)})
        roles.append({"agent_id": "coordinator", "role": "首席分析师",
                      "dimension": None, "system_prompt": _synthesizer_prompt(task)})
        return roles

    if topology == "hybrid":
        k = max(1, (n_agents-1)//2)
        m = n_agents-1-k
        collect_assign = assign_dimensions(task, k)
        reason_assign = assign_dimensions(task, m)
        roles = []
        for i, dims in enumerate(collect_assign):
            roles.append({"agent_id": f"collector_{i+1}", "role": "、".join(dims)+"采集",
                          "dimensions": dims, "dimension": dims[0], "zone": "collect",
                          "system_prompt": _collector_prompt(task, dims)})
        roles.append({"agent_id": "hub", "role": "首席分析师", "dimension": None,
                      "zone": "hub", "system_prompt": _synthesizer_prompt(task)})
        for i, dims in enumerate(reason_assign):
            roles.append({"agent_id": f"reasoner_{i+1}", "role": "、".join(dims)+"推理",
                          "dimensions": dims, "dimension": dims[0], "zone": "reason",
                          "system_prompt": _reasoner_prompt(task, dims)})
        return roles

    raise ValueError(f"未知拓扑: {topology}")


if __name__ == "__main__":
    for topo in ["single", "chain", "star", "graph", "hybrid"]:
        roles = generate_roles(topo, "fundamental", 5)
        print(f"\n=== {topo} (N=5) ===")
        for r in roles:
            print(f"  {r['agent_id']:14} | {r['role']:10} | dim={r.get('dimension')}")
