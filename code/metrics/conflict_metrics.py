"""
metrics/conflict_metrics.py — 轴二C 冲突分析指标

主要适用于 Graph/Hybrid（有辩论的拓扑）。
从 trace 的 msg_type=challenge 和 references 提取冲突对。
"""
from __future__ import annotations
from models import Message
from metrics.axis1_fidelity import _embed, _cosine


def conflict_freq(messages: list[Message]) -> float:
    """冲突频率 = challenge消息占比。无绝对好方向（需结合ResolveRate看）。"""
    if not messages:
        return 0.0
    challenges = sum(1 for m in messages if m.msg_type == "challenge")
    valid = sum(1 for m in messages if m.msg_type in ("statement", "challenge"))
    if valid == 0:
        return 0.0
    return round(challenges / valid, 4)


def resolve_rate(messages: list[Message], sim_threshold: float = 0.6) -> float:
    """
    冲突解决率。一次冲突 = challenge 消息。
    被解决 ⟺ 被质疑方在后续修正了观点（后续有 confirm 消息，
    或被质疑的原始观点语义上被改变）。
    """
    challenges = [m for m in messages if m.msg_type == "challenge"]
    if not challenges:
        return 1.0  # 无冲突 = 全解决（无未解决冲突）

    by_turn = {m.turn: m for m in messages}
    resolved = 0
    for ch in challenges:
        # 找 challenge 之后是否有 confirm（接受/修正）
        # 或被质疑方（references 指向的 turn 的 sender）后续改口
        resolved_after = False
        for m in messages:
            if m.turn > ch.turn and m.msg_type == "confirm":
                resolved_after = True
                break
            # 语义检查：被质疑方后续发言与原观点相似度下降（改口）
            if ch.references:
                for ref_turn_id in ch.references:
                    ref_turn = int(ref_turn_id.split("__turn_")[-1])
                    orig = by_turn.get(ref_turn)
                    if orig and m.sender == orig.sender and m.turn > ch.turn:
                        sim = _cosine(_embed(orig.content), _embed(m.content))
                        if sim < sim_threshold:  # 观点明显改变
                            resolved_after = True
                            break
            if resolved_after:
                break
        if resolved_after:
            resolved += 1

    return round(resolved / len(challenges), 4)


def stalemate(messages: list[Message], sim_threshold: float = 0.6) -> float:
    """冲突僵持度 = 1 - ResolveRate。"""
    return round(1.0 - resolve_rate(messages, sim_threshold), 4)


def conflict_summary(messages: list[Message]) -> dict:
    """冲突分析汇总。"""
    return {
        "conflict_freq": conflict_freq(messages),
        "resolve_rate": resolve_rate(messages),
        "stalemate": stalemate(messages),
        "n_challenges": sum(1 for m in messages if m.msg_type == "challenge"),
        "n_confirms": sum(1 for m in messages if m.msg_type == "confirm"),
    }
