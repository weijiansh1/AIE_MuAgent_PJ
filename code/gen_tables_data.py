#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
gen_tables_data.py — 提取四张表的数据，输出为 JSON 供 LaTeX 使用
"""
import json
from pathlib import Path
from statistics import mean, stdev
import numpy as np
from scipy.stats import spearmanr, kruskal, mannwhitneyu
from collections import defaultdict

ROOT = Path(__file__).resolve().parent.parent

def load():
    rows = []
    for p in ROOT.rglob("scores.json"):
        try: d = json.loads(p.read_text(encoding="utf-8"))
        except: continue
        if d.get("comm_score_status") == "failed_run": continue
        y = ((d.get("Y") or {}).get("v4pro") or {}).get("weighted_mean")
        if y is None or y < 0.3: continue
        c = (d.get("topology_specific") or {}).get("conflict") or {}
        rows.append({"task": d.get("task"), "topo": d.get("topology"),
                     "n": d.get("n_agents"), "Y": y, "M": d.get("comm_score"),
                     "phi_recv": d.get("phi_recv"), "phi_sys": d.get("phi_sys"),
                     "redun": d.get("redundancy_rbar"), "omega": d.get("dim_coverage_omega"),
                     "psi": d.get("fact_consistency_psi"), "balance": d.get("turn_balance_B"),
                     "closure": d.get("closure_lambda"), "cf": c.get("conflict_freq")})
    return rows

rows = load()
TOPO_ORDER = ["single","chain","star","graph","hybrid"]
TASKS = ["fundamental","activity"]
NS = [3,5,7,9]

def bootstrap_ci(vals, n_boot=2000):
    vals = np.array(vals)
    if len(vals) < 2: return float(vals.mean()) if len(vals) else 0, 0, 0
    boots = [np.mean(np.random.choice(vals, size=len(vals), replace=True)) for _ in range(n_boot)]
    return float(vals.mean()), float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))

def eta_sq(rows, factor, task=None):
    sub = [r for r in rows if r["Y"] is not None and (task is None or r["task"]==task)]
    groups = defaultdict(list)
    for r in sub: groups[r[factor]].append(r["Y"])
    groups = {k:v for k,v in groups.items() if len(v)>=2}
    if len(groups)<2: return 0
    all_y = np.array([r["Y"] for r in sub]); g = all_y.mean()
    ss_b = sum(len(v)*(np.mean(v)-g)**2 for v in groups.values())
    ss_t = ((all_y-g)**2).sum()
    return float(ss_b/ss_t) if ss_t>0 else 0

result = {}

# === 表1: 决策表 拓扑×任务 Y±CI ===
t1 = []
for topo in TOPO_ORDER:
    row = {"topo": topo, "cells": {}}
    for task in TASKS:
        ys = [r["Y"] for r in rows if r["task"]==task and r["topo"]==topo]
        if ys:
            m, lo, hi = bootstrap_ci(ys)
            row["cells"][task] = {"mean": round(m,4), "ci_lo": round(lo,4), "ci_hi": round(hi,4), "n": len(ys)}
        else:
            row["cells"][task] = None
    t1.append(row)
# 最优
best = {}
for task in TASKS:
    means = {t["topo"]: t["cells"][task]["mean"] for t in t1 if t["cells"][task]}
    best[task] = max(means, key=means.get)
result["table1_decision"] = {"rows": t1, "best": best}

# === 表2: 相关系数表 M子指标↔Y ===
feats = [("phi_recv","接收保真"),("phi_sys","系统保真"),("redun","冗余度"),
         ("omega","维度覆盖"),("psi","事实一致"),("balance","话轮均衡"),("closure","逻辑闭环"),("M","CommScore")]
t2 = []
for key, cn in feats:
    row = {"metric": cn, "global": {}, "per_topo": {}}
    pts = [(r[key], r["Y"]) for r in rows if r.get(key) is not None and r["topo"]!="single"]
    if len(pts) >= 5:
        rho, p = spearmanr([x for x,_ in pts], [y for _,y in pts])
        row["global"] = {"rho": round(rho,3), "p": round(p,4)}
    for topo in ["chain","star","graph","hybrid"]:
        sub = [(r[key], r["Y"]) for r in rows if r["topo"]==topo and r.get(key) is not None]
        if len(sub) >= 5:
            rho, p = spearmanr([x for x,_ in sub], [y for _,y in sub])
            row["per_topo"][topo] = {"rho": round(rho,3), "p": round(p,4)}
    t2.append(row)
result["table2_correlation"] = t2

# === 表3: 效应量表（分任务排除 single，只比较多智能体拓扑）===
t3 = {"global": {}, "per_task": {}}
# 全局（含 single）
for f, cn in [("topo","拓扑"),("n","Agent数量N"),("task","任务类型")]:
    t3["global"][cn] = round(eta_sq(rows, f), 4)
# 分任务：拓扑比较排除 single
multi_rows = [r for r in rows if r["topo"] != "single"]
for task in TASKS:
    sub = [r for r in multi_rows if r["task"]==task]
    t3["per_task"][task] = {}
    t3["per_task"][task]["拓扑"] = round(eta_sq(sub, "topo"), 4)
    t3["per_task"][task]["Agent数量N"] = round(eta_sq(sub, "n"), 4)
    groups = [np.array([r["Y"] for r in sub if r["topo"]==t])
              for t in ["chain","star","graph","hybrid"]]
    groups = [g for g in groups if len(g)>=2]
    H, p = kruskal(*groups)
    t3["per_task"][task]["KW_H"] = round(float(H),2)
    t3["per_task"][task]["KW_p"] = round(float(p),6)
result["table3_eta"] = t3

# === 表4: N消融表 拓扑×N Y ===
t4 = {}
for topo in ["chain","star","graph","hybrid"]:
    t4[topo] = {}
    for n in NS:
        for task in TASKS:
            ys = [r["Y"] for r in rows if r["task"]==task and r["topo"]==topo and r["n"]==n]
            if ys:
                m, lo, hi = bootstrap_ci(ys)
                t4[topo].setdefault(task, {})[n] = {"mean": round(m,4), "n": len(ys)}
result["table4_N_ablation"] = t4

# === 表5: 冲突分析 ===
conflict_data = [r for r in rows if r["topo"] in ("graph","hybrid") and r["cf"] is not None]
if conflict_data:
    cf = np.array([r["cf"] for r in conflict_data])
    yv = np.array([r["Y"] for r in conflict_data])
    rho, p = spearmanr(cf, yv)
    # 分3档
    bins = np.quantile(cf, [0, 0.33, 0.66, 1.0])
    bins_info = []
    for i in range(3):
        mask = (cf >= bins[i]) & (cf <= bins[i+1])
        if mask.sum()>0:
            bins_info.append({"range": f"[{bins[i]:.2f},{bins[i+1]:.2f}]", "mean_Y": round(float(yv[mask].mean()),4), "n": int(mask.sum())})
    result["table5_conflict"] = {"rho": round(rho,3), "p": round(p,4), "n": len(conflict_data), "bins": bins_info}

out_path = ROOT / "analysis" / "tables_data.json"
out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"数据已输出: {out_path}")
print(f"\n=== 预览 ===")
print(f"表1最优: {best}")
print(f"表3全局η²: {t3['global']}")
print(f"表5冲突: ρ={result['table5_conflict']['rho']} p={result['table5_conflict']['p']}")
