"""
models.py — 核心数据模型

对应 DATA_RECORDING_SPEC.md §二 的 trace schema。
所有指标计算都基于这些类型。
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Message:
    """trace.jsonl 的一条消息。字段对应 DATA_RECORDING_SPEC §二 schema。"""
    turn: int                              # 全局递增时序（从1起）
    turn_id: str                           # {run_id}__turn_{n}，全局唯一
    sender: str                            # 发送方 agent_id
    receiver: str                          # 接收方；"broadcast"=全员
    routing_source: str                    # explicit|selector|broadcast
    phase: str                             # specialist|debate|synthesis
    msg_type: str                          # work_transfer|collect|provide|request|response|challenge|confirm
    content: str                           # 消息正文（UTF-8，不截断）
    references: list[str] = field(default_factory=list)  # 引用的 turn_id 列表
    selector_decision: Optional[dict] = None  # selector 选了谁、为什么（graph专属）
    constraint_mode: str = "strict"        # strict|loose（stage C 用）
    model_meta: dict = field(default_factory=dict)  # model/temp/seed/prompt_hash
    timestamp: str = ""


@dataclass
class RunConfig:
    """一次 run 的配置（从 config/ 读，写进 manifest）。"""
    task: str                              # fundamental|activity
    instance_id: str                       # 例 fundamental_0001 / act_0042
    topology: str                          # single|chain|star|graph|hybrid
    seed: int
    stage: str                             # A|B|C
    n_agents: int = 7
    constraint_mode: str = "strict"
    # 以下从 config/ 自动填充
    agent_model: str = "deepseek-v4-flash"
    agent_temperature: float = 0.3
    judge_model: str = "deepseek-v4-pro"


@dataclass
class RunManifest:
    """runs/{...}/manifest.json 的结构（复现信息）。"""
    run_id: str
    task: str
    instance_id: str
    topology: str
    seed: int
    stage: str
    config_refs: dict
    code_git_hash: str = ""
    data_source: str = ""
    agent_model: str = "deepseek-v4-flash"
    agent_temperature: float = 0.3
    autogen_version: str = ""
    n_messages: int = 0
    generated_at: str = ""
    prompt_template_versions: dict = field(default_factory=dict)
    # graph/hybrid 专属（DATA_RECORDING_SPEC §三）
    graph_termination: Optional[dict] = None  # {stop_reason, n_rounds, ...}


@dataclass
class Scores:
    """runs/{...}/scores.json 的结构。M各指标 + Y。"""
    task: str
    instance_id: str
    topology: str
    seed: str
    # 轴一
    phi_recv: Optional[float] = None
    phi_sys: Optional[float] = None
    redundancy_gain: Optional[float] = None
    # 轴二A
    redundancy_rbar: Optional[float] = None
    turn_balance_B: Optional[float] = None
    # 轴二B
    fact_consistency_psi: Optional[float] = None
    dim_coverage_omega: Optional[float] = None
    closure_lambda: Optional[float] = None
    # 拓扑特异（按拓扑可选）
    topology_specific: dict = field(default_factory=dict)
    # 聚合
    comm_score: Optional[float] = None  # Single为null
    comm_score_status: str = "ok"       # ok|communication_failed
    # Y 线
    Y: dict = field(default_factory=dict)  # {judge: {weighted_mean, per_dim}}
    # 协变量（分析用）
    n_rounds: Optional[int] = None      # graph/hybrid 的辩论轮数
    n_agents: int = 1                   # agent数量（N消融用）
