"""
tasks/activity/gen_synthetic.py — 生成 1000 条活动策划情境数据集

方法：基于 constraint_library.py 的真实参数区间，参数化采样组合。
固定 seed=42 → 任何人重跑得到完全相同的 1000 条（纯确定性，无 LLM 参与）。

输出：data_raw/activity/activity_scenarios_1000.json

约束库来源已写进 constraint_library.py 和 manifest，保证可复现、有源可循。

用法：
    python code/tasks/activity/gen_synthetic.py
    # 或指定数量
    python code/tasks/activity/gen_synthetic.py --n 1000 --seed 42
"""
from __future__ import annotations
import argparse
import json
import random
from pathlib import Path

from tasks.activity.constraint_library import (
    ACTIVITY_TYPES, CLIENT_TEMPLATES, LOCATION_PREFS, difficulty_from_jitter
)


def gen_one(scenario_idx: int, etype: str, rng: random.Random) -> dict:
    """生成一条活动策划任务。"""
    cfg = ACTIVITY_TYPES[etype]

    # 人数：在对数尺度上采样（大小活动都覆盖）
    lo_s, hi_s = cfg["scale_range"]
    scale = int(round(10 ** rng.uniform(__import__("math").log10(lo_s),
                                          __import__("math").log10(hi_s))))
    scale = max(lo_s, min(hi_s, scale))
    # 圆整到合理粒度
    if scale >= 1000:
        scale = round(scale, -2)
    elif scale >= 100:
        scale = round(scale, -1)

    # 预算：人均 × 人数 × jitter
    lo_pc, hi_pc = cfg["per_capita_range"]
    per_capita = rng.uniform(lo_pc, hi_pc)
    jit_lo, jit_hi = cfg["budget_jitter"]
    jitter = rng.uniform(jit_lo, jit_hi)
    budget = int(round(scale * per_capita * jitter, -3))  # 圆整到千
    budget = max(budget, 10000)  # 下限 1 万

    # 时长
    dur_lo, dur_hi = cfg["duration_range"]
    duration = rng.randint(dur_lo, dur_hi)

    # 场地：从类型池选 2-3 个，构造候选（含容量/租金/特点）
    n_venues = rng.randint(2, 3)
    chosen_venues = rng.sample(cfg["venue_types"], min(n_venues, len(cfg["venue_types"])))
    cap_lo, cap_hi = cfg["capacity_ratio"]
    venues = []
    for i, vname in enumerate(chosen_venues):
        cap_ratio = rng.uniform(cap_lo, cap_hi)
        capacity = int(scale * cap_ratio)
        # 租金：按场地容量的一定比例（这里用人均场地成本近似）
        venue_per_capita = rng.uniform(80, 400)
        rental = int(round(capacity * venue_per_capita, -3))
        rental = max(rental, 5000)
        feature = rng.choice([
            "配套齐全", "需分会场/分批", "受天气影响", "交通不便",
            "媒体友好", "含住宿餐饮", "需改造", "免费但容量有限",
            "地标性强", "专业转播设备",
        ])
        venues.append({
            "name": vname,
            "capacity": capacity,
            "rental_cny": rental,
            "feature": feature,
        })

    # 硬约束：从模板选 3-4 个
    n_cons = rng.randint(3, 4)
    constraints = rng.sample(cfg["hard_constraints"], min(n_cons, len(cfg["hard_constraints"])))

    # 利益相关方
    n_sh = rng.randint(3, 5)
    stakeholders = rng.sample(cfg["stakeholders"], min(n_sh, len(cfg["stakeholders"])))

    # 成功标准（覆盖维度）
    success = rng.choice([
        "预算内覆盖创意/预算/场地/流程/风险5维度，方案完整可执行",
        "创意亮点突出，传播/参与效果好",
        "流程严谨，风险可控，预算不超",
        "多方利益平衡，执行细节到位",
        "低预算下参与度与创意最大化",
    ])

    # 地点偏好（按类型关联，避免不合理组合）
    loc_pref = rng.choice(LOCATION_PREFS[etype])

    # 客户
    client = rng.choice(CLIENT_TEMPLATES[etype])

    # 难度
    difficulty = difficulty_from_jitter(jitter)

    return {
        "scenario_id": f"act_{scenario_idx:04d}",
        "event_type": etype,
        "client": client,
        "scale_people": scale,
        "budget_cny": budget,
        "duration_days": duration,
        "location_pref": loc_pref,
        "venue_options": venues,
        "constraints": constraints,
        "stakeholders": stakeholders,
        "success_criteria": success,
        "difficulty": difficulty,
        "_meta": {
            "per_capita_cny": round(per_capita, 1),
            "budget_jitter": round(jitter, 3),
        },
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=str,
                    default=str(Path(__file__).resolve().parents[3] / "data_raw" / "activity" / "activity_scenarios_1000.json"))
    args = ap.parse_args()

    rng = random.Random(args.seed)

    # 按权重分配各类活动的数量
    types = list(ACTIVITY_TYPES.keys())
    weights = [ACTIVITY_TYPES[t]["weight"] for t in types]
    wsum = sum(weights)
    # 各类目标数量（保证总和 = n）
    counts = {}
    allocated = 0
    for t, w in zip(types, weights):
        c = round(args.n * w / wsum)
        counts[t] = c
        allocated += c
    # 修正四舍五入导致的偏差，加到权重最大的类
    if allocated != args.n:
        max_type = max(types, key=lambda t: ACTIVITY_TYPES[t]["weight"])
        counts[max_type] += args.n - allocated

    print(f"生成 {args.n} 条，seed={args.seed}")
    print("各类分布:")
    for t in types:
        print(f"  {t}: {counts[t]}")

    scenarios = []
    idx = 1
    for t in types:
        for _ in range(counts[t]):
            scenarios.append(gen_one(idx, t, rng))
            idx += 1

    # 打乱顺序（让同类不连续），用独立 seed 保证可复现
    rng2 = random.Random(args.seed + 1)
    rng2.shuffle(scenarios)

    # 重新编号（打乱后 scenario_id 不连续没关系，但保持原 id 便于追溯类型）
    out = {
        "_meta": {
            "description": "活动策划合成任务集（1000条）。基于真实行业参数区间参数化生成。",
            "synthetic": True,
            "n_scenarios": len(scenarios),
            "generation_seed": args.seed,
            "generator": "code/tasks/activity/gen_synthetic.py",
            "constraint_library": "code/tasks/activity/constraint_library.py",
            "constraint_sources": [
                "网络搜索返回的行业经验参考表（年会/发布会人均成本、场地、KOL费用）",
                "模型内置的活动策划行业常识（其他8类活动）",
            ],
            "schema_fields": {
                "scenario_id": "场景唯一ID",
                "event_type": "活动类型（10类）",
                "client": "委托方",
                "scale_people": "参与人数",
                "budget_cny": "预算（元）",
                "duration_days": "时长（天）",
                "location_pref": "地点偏好",
                "venue_options": "候选场地（含容量/租金/特点）",
                "constraints": "硬约束",
                "stakeholders": "利益相关方",
                "success_criteria": "成功标准",
                "difficulty": "难度(hard/medium/easy)，由budget_jitter决定",
            },
            "type_distribution": {t: counts[t] for t in types},
            "reproducibility": "固定seed=42纯确定性生成，无LLM参与。重跑得同样1000条。",
        },
        "scenarios": scenarios,
    }

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print(f"\n已写入: {out_path}")
    print(f"总条数: {len(scenarios)}")

    # 难度分布统计
    diff_dist = {}
    for s in scenarios:
        diff_dist[s["difficulty"]] = diff_dist.get(s["difficulty"], 0) + 1
    print(f"难度分布: {diff_dist}")

    # 规模分布统计
    scales = [s["scale_people"] for s in scenarios]
    print(f"规模范围: {min(scales)}-{max(scales)} 人")

    budgets = [s["budget_cny"] for s in scenarios]
    print(f"预算范围: {min(budgets):,}-{max(budgets):,} 元")


if __name__ == "__main__":
    main()
