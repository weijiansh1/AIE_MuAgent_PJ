"""
metrics/axis1_fidelity.py — 轴一：语义信息保真度 Φ（N→N，jieba 分词 embedding）

算法：
  retain(src_clause, target_clauses) = clip((max_cos - τ_low)/(τ_high - τ_low), 0, 1)
  ρ_j = mean over 发送方可达 clause 的 retain
  Φ_recv = mean_j(ρ_j)
  Φ_sys  = retain over union_pool（排除发送方自己的 clause，避免自匹配）
"""
from __future__ import annotations
import re
from models import Message


def split_clauses(text: str, min_len: int = 5) -> list[str]:
    parts = re.split(r"[。\n；;！!？?]", text)
    return [p.strip() for p in parts if len(p.strip()) >= min_len]


_embed_cache: dict = {}
_sf_client = None


def _get_sf_client():
    global _sf_client
    if _sf_client is None:
        from openai import OpenAI
        from dotenv import dotenv_values
        from pathlib import Path
        cfg = dotenv_values(Path(__file__).resolve().parents[2] / ".env")
        _sf_client = OpenAI(
            api_key=cfg.get("SILICONFLOW_API_KEY", ""),
            base_url=cfg.get("SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1"),
        )
    return _sf_client


def _embed_batch_api(texts: list[str]) -> list:
    """批量调 BGE-M3 API。加重试。"""
    import numpy as np
    import time as _time
    client = _get_sf_client()
    results = []
    batch_size = 16  # 小批量，降低限流风险
    for i in range(0, len(texts), batch_size):
        chunk = texts[i:i+batch_size]
        for attempt in range(5):
            try:
                r = client.embeddings.create(model="BAAI/bge-m3", input=chunk)
                for d in r.data:
                    v = np.array(d.embedding, dtype=np.float64)
                    n = np.linalg.norm(v)
                    results.append(v / n if n > 1e-12 else v)
                break
            except Exception as e:
                if attempt < 4:
                    _time.sleep(2 ** attempt)  # 指数退避：1s, 2s, 4s, 8s
                else:
                    raise
    return results


def _embed(text: str):
    """BGE-M3 embedding（带缓存）。"""
    import numpy as np
    if text in _embed_cache:
        return _embed_cache[text]
    results = _embed_batch_api([text])
    _embed_cache[text] = results[0]
    return results[0]


def embed_all_clauses(clauses: list[str]):
    """预计算所有 clause 的 embedding（批量 API 调用 + 缓存）。
    在 compute_fidelity 开头调用一次，避免逐条调 API。"""
    uncached = [c for c in clauses if c not in _embed_cache]
    if uncached:
        results = _embed_batch_api(uncached)
        for c, v in zip(uncached, results):
            _embed_cache[c] = v
    return {c: _embed_cache[c] for c in clauses}


def _cosine(a, b) -> float:
    import numpy as np
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na < 1e-12 or nb < 1e-12:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


def retain(src_clause: str, target_clauses: list[str],
           tau_high: float = 0.75, tau_low: float = 0.45) -> float:
    """发送方 clause 被目标 clause 集保留的程度。"""
    if not target_clauses:
        return 0.0
    src_emb = _embed(src_clause)
    best = max(_cosine(src_emb, _embed(tc)) for tc in target_clauses)
    if best <= tau_low:
        return 0.0
    if best >= tau_high:
        return 1.0
    return (best - tau_low) / (tau_high - tau_low)


def retain_precomputed(src_emb, target_embs: list,
                       tau_high: float = 0.75, tau_low: float = 0.45) -> float:
    """用预计算的 embedding 做 retain（避免重复调 API）。"""
    if not target_embs:
        return 0.0
    best = max(_cosine(src_emb, te) for te in target_embs)
    if best <= tau_low:
        return 0.0
    if best >= tau_high:
        return 1.0
    return (best - tau_low) / (tau_high - tau_low)


def compute_fidelity(messages: list[Message], tau_high=0.75, tau_low=0.45) -> dict:
    """
    从 trace 算 ⟨Φ_recv, Φ_sys⟩。用 BGE-M3 批量 embedding。
    Single 拓扑（messages 为空）→ 返回 null。
    """
    if not messages:
        return {"phi_recv": None, "phi_sys": None, "redundancy_gain": None}

    # 记录每个 agent 自己的输出 clause
    receiver_outputs: dict[str, list[str]] = {}
    for m in messages:
        receiver_outputs.setdefault(m.sender, []).extend(split_clauses(m.content))

    # 构建可达关系
    edges = []
    for m in messages:
        if m.routing_source == "explicit":
            if m.receiver not in ("report", None):
                edges.append((m.sender, m.receiver))
        else:
            for other in receiver_outputs:
                if other != m.sender:
                    edges.append((m.sender, other))

    # 每个接收方的可达发送方 clause 池
    receiver_pools: dict[str, list[str]] = {}
    for sender_id, receiver_id in edges:
        for m in messages:
            if m.sender == sender_id:
                receiver_pools.setdefault(receiver_id, []).extend(
                    split_clauses(m.content))

    # ── 批量预计算所有 clause 的 embedding（一次 API 调用）──
    all_clauses = set()
    for m in messages:
        all_clauses.update(split_clauses(m.content))
    clause_embs = embed_all_clauses(list(all_clauses))

    # Φ_recv
    rhos = []
    for receiver_id, visible_pool in receiver_pools.items():
        if not visible_pool or receiver_id not in receiver_outputs:
            continue
        target_embs = [clause_embs[c] for c in receiver_outputs[receiver_id] if c in clause_embs]
        retains = [retain_precomputed(clause_embs[c], target_embs, tau_high, tau_low)
                   for c in visible_pool if c in clause_embs]
        rhos.append(sum(retains) / len(retains) if retains else 0.0)
    phi_recv = sum(rhos) / len(rhos) if rhos else 0.0

    # Φ_sys
    sender_ids = set()
    receiver_set = set()
    for snd, rcv in edges:
        sender_ids.add(snd)
        if rcv != "report":
            receiver_set.add(rcv)

    union_pool = []
    for rid in receiver_set:
        union_pool.extend(receiver_outputs.get(rid, []))

    all_sender_clauses = []
    for sid in sender_ids:
        for m in messages:
            if m.sender == sid:
                all_sender_clauses.extend(split_clauses(m.content))

    if union_pool and all_sender_clauses:
        union_embs = [clause_embs[c] for c in union_pool if c in clause_embs]
        sys_retains = [retain_precomputed(clause_embs[c], union_embs, tau_high, tau_low)
                       for c in all_sender_clauses if c in clause_embs]
        phi_sys = sum(sys_retains) / len(sys_retains) if sys_retains else 0.0
    else:
        phi_sys = 0.0

    phi_sys = max(phi_sys, phi_recv)

    return {
        "phi_recv": round(phi_recv, 4),
        "phi_sys": round(phi_sys, 4),
        "redundancy_gain": round(phi_sys - phi_recv, 4),
    }
