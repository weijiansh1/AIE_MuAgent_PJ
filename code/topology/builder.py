"""
topology/builder.py — 五种拓扑（工作协作范式 + autogen 点对点通信）

核心：agent 各干各的工作，按需向特定 agent 私聊请求信息。
拓扑 = 信息获取权限关系。
通信用 autogen core 的 runtime.send_message（点对点）。

五种拓扑：
  single : 1人独立，无通信
  chain  : 严格串行工作流，下游可向上游追问
  star   : 叶子并行工作→Hub收集整合，Hub可追问
  graph  : 各自工作→自由按需请求→收敛
  hybrid : 收集区(星形)→Hub→推理区(图)
"""
from __future__ import annotations
import asyncio
import re
from typing import Optional
from models import Message
from backends.clients import get_agent_client


def _now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


def _parse_requests(content: str) -> list[tuple[str, str]]:
    """从内容解析 [REQUEST:维度名] 需要什么。返回 [(维度名, 需要的内容)]。"""
    results = []
    for m in re.finditer(r"\[REQUEST:([^\]]+)\]\s*(.+)", content):
        dim = m.group(1).strip()
        req_content = m.group(2).strip()
        # 截到下一个 [ 标记
        cut = req_content.find("[")
        if cut > 0:
            req_content = req_content[:cut].strip()
        results.append((dim, req_content))
    return results


def _parse_challenges(content: str) -> list[tuple[str, str]]:
    """解析 [CHALLENGE:维度名] 质疑内容。"""
    results = []
    for m in re.finditer(r"\[CHALLENGE:([^\]]+)\]\s*(.+)", content):
        dim = m.group(1).strip()
        ch_content = m.group(2).strip()
        cut = ch_content.find("[")
        if cut > 0:
            ch_content = ch_content[:cut].strip()
        results.append((dim, ch_content))
    return results


def _has_approved(content: str) -> bool:
    return "[APPROVED]" in content


def _make_msg(turn, run_id, sender, receiver, routing, phase, msg_type,
              content, refs=None) -> Message:
    return Message(
        turn=turn, turn_id=f"{run_id}__turn_{turn}",
        sender=sender, receiver=receiver, routing_source=routing,
        phase=phase, msg_type=msg_type, content=content,
        references=refs or [], model_meta={"model": "deepseek-v4-flash"},
        timestamp=_now())


async def _call_agent(system_prompt: str, user_input: str, agent_id: str = "agent") -> str:
    """调单个 agent（deepseek-v4-flash），返回输出。加120秒超时防卡死。"""
    from autogen_agentchat.agents import AssistantAgent
    client = get_agent_client()
    agent = AssistantAgent(agent_id, model_client=client, system_message=system_prompt)
    try:
        result = await asyncio.wait_for(agent.run(task=user_input), timeout=300)
        return result.messages[-1].content
    except asyncio.TimeoutError:
        return f"[超时] agent {agent_id} 在300秒内未响应，跳过此步。"


def _strip_tags(content: str) -> str:
    """去掉 [REQUEST:] [CHALLENGE:] [APPROVED] [CONFIRM] 标记，返回纯分析。"""
    return re.sub(r"\[(?:REQUEST|CHALLENGE|CONFIRM|APPROVED)[^\]]*\][^\n]*", "", content).strip()


# ============================================================
# 拓扑 1 · Single
# ============================================================
async def run_single(roles, task_text, run_id) -> tuple[list[Message], None]:
    output = await _call_agent(roles[0]["system_prompt"], task_text, "analyst")
    # Single 只记录最终产出（非通信）
    return ([_make_msg(1, run_id, roles[0]["agent_id"], "report",
                       "explicit", "synthesis", "statement", output)], None)


# ============================================================
# 拓扑 2 · Chain（严格串行工作流）
# ============================================================
async def run_chain(roles, task_text, run_id) -> tuple[list[Message], None]:
    messages: list[Message] = []
    turn = 0
    prev_output = task_text
    work_results = {}  # agent_id → 最终分析

    for i, role in enumerate(roles[:-1]):  # 最后一个是 coordinator
        agent_id = role["agent_id"]
        dim = role["dimension"]

        if i == 0:
            input_text = task_text
        else:
            input_text = f"【上游{roles[i-1]['dimension']}的结论】\n{prev_output}"

        # agent 工作
        output = await _call_agent(role["system_prompt"], input_text, agent_id)

        # 解析是否向上游追问
        requests = _parse_requests(output)
        for req_dim, req_content in requests:
            if i > 0:
                upstream_id = roles[i-1]["agent_id"]
                turn += 1
                messages.append(_make_msg(turn, run_id, agent_id, upstream_id,
                    "explicit", "specialist", "request", req_content))
                # 上游响应
                resp = await _call_agent(roles[i-1]["system_prompt"],
                    f"下游【{dim}】问你：{req_content}。请简短回答。", upstream_id)
                turn += 1
                messages.append(_make_msg(turn, run_id, upstream_id, agent_id,
                    "explicit", "specialist", "response", resp,
                    [f"{run_id}__turn_{turn-1}"]))
                # 整合响应后重新工作
                output = await _call_agent(role["system_prompt"],
                    f"{input_text}\n\n上游回答：{resp}\n请完成你的分析。", agent_id)

        clean = _strip_tags(output)
        work_results[agent_id] = clean
        prev_output = clean

        # work_transfer：把产出传给下游
        if i < len(roles) - 2:
            turn += 1
            messages.append(_make_msg(turn, run_id, agent_id, roles[i+1]["agent_id"],
                "explicit", "specialist", "work_transfer", clean))

    # coordinator 综合
    all_works = "\n\n".join(f"【{r['dimension']}】\n{work_results[r['agent_id']]}"
                            for r in roles[:-1])
    final = await _call_agent(roles[-1]["system_prompt"], all_works, "coordinator")
    turn += 1
    messages.append(_make_msg(turn, run_id, "coordinator", "report",
        "explicit", "synthesis", "statement", final))

    return messages, None


# ============================================================
# 拓扑 3 · Star（并行工作 → Hub收集整合）
# ============================================================
async def run_star(roles, task_text, run_id) -> tuple[list[Message], None]:
    messages: list[Message] = []
    turn = 0
    leaves = roles[:-1]
    hub = roles[-1]
    work_results = {}

    # 阶段1：叶子并行工作（各自看原始数据）
    for role in leaves:
        output = await _call_agent(role["system_prompt"], task_text, role["agent_id"])
        work_results[role["agent_id"]] = _strip_tags(output)

    # 阶段2：Hub 收集（collect + provide）
    for role in leaves:
        turn += 1
        messages.append(_make_msg(turn, run_id, hub["agent_id"], role["agent_id"],
            "explicit", "specialist", "collect", f"请提供你的{role['dimension']}分析"))
        turn += 1
        messages.append(_make_msg(turn, run_id, role["agent_id"], hub["agent_id"],
            "explicit", "specialist", "provide", work_results[role["agent_id"]],
            [f"{run_id}__turn_{turn-1}"]))

    # 阶段3：Hub 综合，可追问
    combined = "\n\n".join(f"【{r['dimension']}】\n{work_results[r['agent_id']]}"
                           for r in leaves)
    final = await _call_agent(hub["system_prompt"], combined, hub["agent_id"])

    # 解析 Hub 是否追问叶子
    requests = _parse_requests(final)
    for req_dim, req_content in requests:
        # 找对应叶子
        target = next((r for r in leaves if r["dimension"] == req_dim), None)
        if target:
            turn += 1
            messages.append(_make_msg(turn, run_id, hub["agent_id"], target["agent_id"],
                "explicit", "synthesis", "request", req_content))
            resp = await _call_agent(target["system_prompt"],
                f"Hub追问：{req_content}。请补充。", target["agent_id"])
            turn += 1
            messages.append(_make_msg(turn, run_id, target["agent_id"], hub["agent_id"],
                "explicit", "synthesis", "response", resp, [f"{run_id}__turn_{turn-1}"]))
            final = await _call_agent(hub["system_prompt"],
                f"{combined}\n\n补充信息：{resp}\n请完成综合报告。", hub["agent_id"])

    turn += 1
    messages.append(_make_msg(turn, run_id, hub["agent_id"], "report",
        "explicit", "synthesis", "statement", final))

    return messages, None


# ============================================================
# 拓扑 4 · Graph（自由协作：各自做→公开→质疑修正→收敛）
# ============================================================
async def run_graph(roles, task_text, run_id, max_rounds=20, min_rounds=3
                    ) -> tuple[list[Message], dict]:
    messages: list[Message] = []
    turn = 0
    agents = roles[:-1]
    coordinator = roles[-1]
    work_results = {}  # agent_id → 最新分析（含标记）

    # 阶段1：各自独立完成初步分析
    for role in agents:
        output = await _call_agent(role["system_prompt"], task_text, role["agent_id"])
        work_results[role["agent_id"]] = output

    # 阶段2：互相公开 + 质疑修正（多轮）
    dim_to_agent = {r["dimension"]: r["agent_id"] for r in agents}
    agent_to_role = {r["agent_id"]: r for r in agents}
    converged = False
    round_n = 0

    while round_n < max_rounds:
        round_n += 1

        # 构造公开看板：所有 agent 的最新分析汇总
        board = "\n\n".join(
            f"【{r['dimension']}】\n{_strip_tags(work_results[r['agent_id']])}"
            for r in agents)

        any_comm = False
        for role in agents:
            # 让 agent 看到所有人的产出，找出矛盾
            prompt = (
                f"以下是团队所有成员的当前分析：\n\n{board}\n\n"
                f"你是【{role['dimension']}】专家。请检查其他人的分析，"
                f"找出与你或彼此矛盾的地方。\n\n"
                f"如果发现矛盾（如预算不够、场地不匹配、流程冲突等），必须提出：\n"
                f"  [CHALLENGE:对方维度名] 具体矛盾和你的依据\n"
                f"  例：[CHALLENGE:预算] 创意方案需50万，但总预算仅30万\n\n"
                f"如果有人之前质疑了你，请回应：\n"
                f"  接受则标 [CONFIRM] 并说明如何修正\n"
                f"  反驳则说明依据\n\n"
                f"如果所有矛盾已解决，标 [APPROVED]。\n"
                f"只输出你发现的问题（没有则只输出[APPROVED]）。"
            )
            response = await _call_agent(role["system_prompt"], prompt, role["agent_id"])

            # 解析质疑
            challenges = _parse_challenges(response)
            for ch_dim, ch_content in challenges:
                target_id = dim_to_agent.get(ch_dim)
                if not target_id or target_id == role["agent_id"]:
                    continue
                # 记录质疑
                turn += 1
                messages.append(_make_msg(turn, run_id, role["agent_id"], target_id,
                    "explicit", "debate", "challenge", ch_content))
                # 被质疑方回应
                target_role = agent_to_role[target_id]
                resp = await _call_agent(target_role["system_prompt"],
                    f"【{role['dimension']}】质疑你：{ch_content}\n"
                    f"你当前的分析：{_strip_tags(work_results[target_id])}\n"
                    f"请回应：接受则标[CONFIRM]并说明修正方案，反驳则说明依据。", target_id)
                turn += 1
                msg_type = "confirm" if "[CONFIRM]" in resp else "response"
                messages.append(_make_msg(turn, run_id, target_id, role["agent_id"],
                    "explicit", "debate", msg_type, resp, [f"{run_id}__turn_{turn-1}"]))
                # 被质疑方更新自己的分析
                work_results[target_id] = resp
                any_comm = True

            # 如果有 CONFIRM，更新质疑方自己的分析
            if "[CONFIRM]" in response or "[APPROVED]" not in response:
                if response.strip() and "[APPROVED]" not in response:
                    work_results[role["agent_id"]] = response

        # 检查收敛
        all_approved = all(_has_approved(work_results[r["agent_id"]]) for r in agents)
        if all_approved:
            converged = True
            break
        if not any_comm and round_n >= min_rounds:
            converged = True
            break

    # 阶段3：每个 agent 产出最终完整分析（基于讨论中达成的共识）
    board = "\n\n".join(
        f"【{r['dimension']}】\n{_strip_tags(work_results[r['agent_id']])}"
        for r in agents)
    for role in agents:
        final_analysis = await _call_agent(role["system_prompt"],
            f"经过团队讨论，请基于你的专业领域【{role['dimension']}】，"
            f"产出最终完整的专业分析（300-500字）。\n"
            f"参考讨论中的所有信息：\n{board}\n"
            f"输出你最终的完整分析（不含任何标记）。", role["agent_id"])
        work_results[role["agent_id"]] = final_analysis

    # 阶段4：coordinator 综合
    all_works = "\n\n".join(
        f"【{r['dimension']}】\n{_strip_tags(work_results[r['agent_id']])}"
        for r in agents)
    final = await _call_agent(coordinator["system_prompt"], all_works, "coordinator")
    turn += 1
    messages.append(_make_msg(turn, run_id, "coordinator", "report",
        "explicit", "synthesis", "statement", final))

    stop_reason = "converged" if converged else "truncated"
    return messages, {"stop_reason": stop_reason, "n_rounds": round_n, "max_rounds": max_rounds}


# ============================================================
# 拓扑 5 · Hybrid（收集区星形 → Hub → 推理区图）
# ============================================================
async def run_hybrid(roles, task_text, run_id, max_rounds=20, min_rounds=4
                     ) -> tuple[list[Message], dict]:
    messages: list[Message] = []
    turn = 0
    collectors = [r for r in roles if r.get("zone") == "collect"]
    hub = next(r for r in roles if r.get("zone") == "hub")
    reasoners = [r for r in roles if r.get("zone") == "reason"]

    # 阶段1：收集区叶子各自采集
    collect_results = {}
    for role in collectors:
        output = await _call_agent(role["system_prompt"], task_text, role["agent_id"])
        collect_results[role["agent_id"]] = _strip_tags(output)

    # 阶段2：Hub 收集整合
    combined_collect = "\n\n".join(f"【{r['dimension']}】\n{collect_results[r['agent_id']]}"
                                   for r in collectors)
    hub_output = await _call_agent(hub["system_prompt"], combined_collect, hub["agent_id"])

    # 阶段3：推理区（Graph 逻辑）
    reason_results = {}
    for role in reasoners:
        output = await _call_agent(role["system_prompt"],
            f"【首席分析师综合的事实】\n{hub_output}", role["agent_id"])
        reason_results[role["agent_id"]] = output

    # 推理区多轮：公开看板 + 质疑修正（同 Graph 逻辑）
    dim_to_agent = {r["dimension"]: r["agent_id"] for r in reasoners}
    agent_to_role = {r["agent_id"]: r for r in reasoners}
    round_n = 0
    converged = False

    while round_n < max_rounds:
        round_n += 1
        board = "\n\n".join(f"【{r['dimension']}】\n{_strip_tags(reason_results[r['agent_id']])}"
                            for r in reasoners)
        any_comm = False
        for role in reasoners:
            prompt = (
                f"以下是推理区所有成员的当前分析：\n\n{board}\n\n"
                f"你是【{role['dimension']}】推理专家。请检查其他人的分析，"
                f"找出矛盾或错误。\n\n"
                f"发现矛盾时：[CHALLENGE:对方维度名] 矛盾和依据\n"
                f"被质疑后接受：[CONFIRM] 并说明修正\n"
                f"所有矛盾解决：[APPROVED]\n"
                f"没有问题就只输出[APPROVED]。"
            )
            response = await _call_agent(role["system_prompt"], prompt, role["agent_id"])
            challenges = _parse_challenges(response)
            for ch_dim, ch_content in challenges:
                target_id = dim_to_agent.get(ch_dim)
                if not target_id or target_id == role["agent_id"]:
                    continue
                turn += 1
                messages.append(_make_msg(turn, run_id, role["agent_id"], target_id,
                    "explicit", "debate", "challenge", ch_content))
                target_role = agent_to_role[target_id]
                resp = await _call_agent(target_role["system_prompt"],
                    f"【{role['dimension']}】质疑你：{ch_content}\n"
                    f"你的分析：{_strip_tags(reason_results[target_id])}\n"
                    f"请回应（接受标[CONFIRM]，反驳说明依据）。", target_id)
                turn += 1
                msg_type = "confirm" if "[CONFIRM]" in resp else "response"
                messages.append(_make_msg(turn, run_id, target_id, role["agent_id"],
                    "explicit", "debate", msg_type, resp, [f"{run_id}__turn_{turn-1}"]))
                reason_results[target_id] = resp
                any_comm = True
            if response.strip() and "[APPROVED]" not in response:
                reason_results[role["agent_id"]] = response

        all_approved = all(_has_approved(reason_results[r["agent_id"]]) for r in reasoners)
        if all_approved or (not any_comm and round_n >= min_rounds):
            converged = True
            break

    # 每个 reasoner 产出最终完整分析
    board = "\n\n".join(f"【{r['dimension']}】\n{_strip_tags(reason_results[r['agent_id']])}"
                        for r in reasoners)
    for role in reasoners:
        final_analysis = await _call_agent(role["system_prompt"],
            f"经过推理区讨论，请基于你的专业领域【{role['dimension']}】，"
            f"产出最终完整的专业分析（300-500字）。\n"
            f"参考讨论中的所有信息：\n{board}\n"
            f"输出你最终的完整分析（不含任何标记）。", role["agent_id"])
        reason_results[role["agent_id"]] = final_analysis

    # coordinator 综合（用 Hub）
    all_works = "\n\n".join(f"【{r['dimension']}】\n{_strip_tags(reason_results[r['agent_id']])}"
                            for r in reasoners)
    final = await _call_agent(hub["system_prompt"], all_works, "coordinator")
    turn += 1
    messages.append(_make_msg(turn, run_id, "coordinator", "report",
        "explicit", "synthesis", "statement", final))

    stop_reason = "converged" if converged else "truncated"
    return messages, {"stop_reason": stop_reason, "n_rounds": round_n, "max_rounds": max_rounds}


# ============================================================
# 统一入口
# ============================================================
async def build_and_run(topology, roles, task_text, run_id, max_rounds=20):
    if topology == "single":
        return await run_single(roles, task_text, run_id)
    if topology == "chain":
        return await run_chain(roles, task_text, run_id)
    if topology == "star":
        return await run_star(roles, task_text, run_id)
    if topology == "graph":
        return await run_graph(roles, task_text, run_id, max_rounds)
    if topology == "hybrid":
        return await run_hybrid(roles, task_text, run_id, max_rounds)
    raise ValueError(f"未知拓扑: {topology}")
