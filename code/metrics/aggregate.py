"""
metrics/aggregate.py — CommScore 主评分聚合

层0 硬门槛：Ψ < τ_Ψ → 通信失败
层1 几何平均：CommScore = Φ_recv^0.35 · Φ_sys^0.35 · Ω^0.30
Single 拓扑：CommScore = null（零通信）
"""
from __future__ import annotations


def comm_score(phi_recv, phi_sys, omega, psi, tau_psi=0.5,
               w_recv=0.35, w_sys=0.35, w_cov=0.30) -> dict:
    """
    Returns: {score, status}
    score=None 表示通信失败或零通信(Single)。
    """
    # Single：无通信
    if phi_recv is None:
        return {"score": None, "status": "single_no_communication"}

    # 层0 硬门槛
    if psi is not None and psi < tau_psi:
        return {"score": None,
                "status": "communication_failed",
                "reason": f"psi {psi} < tau {tau_psi}"}

    # 层1 几何平均
    r = max(phi_recv or 0, 1e-6)
    s = max(phi_sys or 0, 1e-6)
    o = max(omega or 0, 1e-6)
    score = (r ** w_recv) * (s ** w_sys) * (o ** w_cov)
    return {"score": round(score, 4), "status": "ok"}
