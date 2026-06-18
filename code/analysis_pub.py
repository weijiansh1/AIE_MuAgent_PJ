#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
analysis_pub.py — 科研投稿风格出图 + 统计分析
对应研究问题 Q0-Q5。统一：Okabe-Ito色盲友好色板 / seaborn whitegrid / 矢量PDF / 95%CI
产出：analysis/figures_pub/ 下 F1-F8 + analysis/stats_summary.json
"""
from __future__ import annotations
import glob, json, sys
from pathlib import Path
from collections import defaultdict
from statistics import mean, stdev

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.colors import LinearSegmentedColormap
import seaborn as sns
from scipy import stats
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

# ============================================================
# 全局样式
# ============================================================
sns.set_theme(style="whitegrid", context="paper", font="Microsoft YaHei")
plt.rcParams["font.family"] = ["Microsoft YaHei", "DejaVu Sans"]
plt.rcParams["mathtext.fontset"] = "dejavuserif"
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 150
plt.rcParams["savefig.dpi"] = 300
plt.rcParams["savefig.bbox"] = "tight"

# Okabe-Ito 色盲友好
OI = {
    "single": "#999999", "chain": "#0072B2", "star": "#009E73",
    "graph": "#D55E00", "hybrid": "#CC79A7",
}
TOPOS = ["single", "chain", "star", "graph", "hybrid"]
TOPO_ORDER = ["chain", "star", "graph", "hybrid"]  # non-single
TASK_CN = {"fundamental": "基本面分析(深度型)", "activity": "活动策划(广度型)"}
TASKS = ["fundamental", "activity"]
NS = [3, 5, 7, 9]

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "analysis" / "figures_pub"
OUT.mkdir(parents=True, exist_ok=True)

# ============================================================
# 数据加载（排除 failed_run）
# ============================================================
def load():
    rows = []
    for p in ROOT.rglob("scores.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if d.get("comm_score_status") == "failed_run":
            continue  # 排除失败 run
        y = ((d.get("Y") or {}).get("v4pro") or {}).get("weighted_mean")
        per_dim = ((d.get("Y") or {}).get("v4pro") or {}).get("per_dim", {})
        row = {
            "task": d.get("task"),
            "topo": d.get("topology"),
            "n": d.get("n_agents"),
            "seed": d.get("seed"),
            "Y": y,
            "comm_score": d.get("comm_score"),
            "phi_recv": d.get("phi_recv"),
            "phi_sys": d.get("phi_sys"),
            "redundancy_rbar": d.get("redundancy_rbar"),
            "turn_balance_B": d.get("turn_balance_B"),
            "fact_consistency_psi": d.get("fact_consistency_psi"),
            "dim_coverage_omega": d.get("dim_coverage_omega"),
            "closure_lambda": d.get("closure_lambda"),
            "conflict_freq": ((d.get("topology_specific") or {}).get("conflict") or {}).get("conflict_freq"),
            "resolve_rate": ((d.get("topology_specific") or {}).get("conflict") or {}).get("resolve_rate"),
            "stalemate": ((d.get("topology_specific") or {}).get("conflict") or {}).get("stalemate"),
            "per_dim": per_dim,
        }
        rows.append(row)
    return rows

def bootstrap_ci(vals, n_boot=2000, ci=95):
    """Bootstrap 均值的 CI。"""
    vals = np.array([v for v in vals if v is not None])
    if len(vals) < 2:
        m = float(np.mean(vals)) if len(vals) else 0.0
        return m, m, m
    boots = [np.mean(np.random.choice(vals, size=len(vals), replace=True)) for _ in range(n_boot)]
    lo = np.percentile(boots, (100-ci)/2)
    hi = np.percentile(boots, 100-(100-ci)/2)
    return float(np.mean(vals)), float(lo), float(hi)

def save(fig, name):
    p = OUT / f"{name}.pdf"
    fig.savefig(p)
    fig.savefig(OUT / f"{name}.png", dpi=150)
    plt.close(fig)
    print(f"  ✓ {name}")

# ============================================================
# F1 — 热力图 [拓扑×N] = Y：破除"人多就好"神话
# ============================================================
def fig1_topo_N_heatmap(rows):
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
    for ax, task in zip(axes, TASKS):
        mat = np.full((len(TOPO_ORDER), len(NS)), np.nan)
        for i, topo in enumerate(TOPO_ORDER):
            for j, n in enumerate(NS):
                ys = [r["Y"] for r in rows if r["task"]==task and r["topo"]==topo and r["n"]==n and r["Y"] is not None]
                if ys:
                    mat[i, j] = mean(ys)
        cmap = LinearSegmentedColormap.from_list("pub", ["#FFFFFF", "#0072B2"])
        im = ax.imshow(mat, cmap=cmap, aspect="auto", vmin=0.45, vmax=0.70)
        ax.set_xticks(range(len(NS))); ax.set_xticklabels(NS)
        ax.set_yticks(range(len(TOPO_ORDER))); ax.set_yticklabels(TOPO_ORDER)
        ax.set_xlabel("Agent 数量 N")
        ax.set_title(TASK_CN[task], fontsize=12)
        # 标注数值 + 最优N标记
        for i in range(len(TOPO_ORDER)):
            for j in range(len(NS)):
                if not np.isnan(mat[i,j]):
                    best = not np.isnan(mat[i]).any() and j==np.nanargmax(mat[i])
                    col = "white" if mat[i,j] > 0.60 else "black"
                    ax.text(j, i, f"{mat[i,j]:.3f}", ha="center", va="center", color=col, fontsize=9,
                            fontweight="bold" if best else "normal")
                    if best:
                        ax.add_patch(plt.Rectangle((j-0.5, i-0.5), 1, 1, fill=False, edgecolor="#D55E00", lw=2.5))
        # 底部加 single 基线参考
        sy = [r["Y"] for r in rows if r["task"]==task and r["topo"]=="single" and r["Y"]]
        if sy:
            ax.text(0.02, 0.02, f"单Agent基线: {mean(sy):.3f}", transform=ax.transAxes,
                    fontsize=8, color="#999", style="italic")
    fig.colorbar(im, ax=axes, label="Y 均值", shrink=0.85, pad=0.02)
    fig.suptitle("F1  拓扑 × Agent数量 → 产出质量 Y（橙色框=该拓扑最优N）", fontsize=13, fontweight="bold", y=1.02)
    save(fig, "F1_topo_N_heatmap")

# ============================================================
# F2 — Raincloud: 固定N=7，5拓扑Y分布，证明是架构不是数量
# ============================================================
def fig2_raincloud(rows):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.2), sharey=True)
    rng = np.random.default_rng(42)
    for ax, task in zip(axes, TASKS):
        data, labels, colors = [], [], []
        for topo in TOPOS:
            ys = [r["Y"] for r in rows if r["task"]==task and r["topo"]==topo and r["n"]==7 and r["Y"]]
            if ys:
                data.append(ys); labels.append(topo); colors.append(OI[topo])
        parts = ax.violinplot(data, showmeans=False, showmedians=False, showextrema=False)
        for pc, c in zip(parts["bodies"], colors):
            pc.set_facecolor(c); pc.set_alpha(0.35); pc.set_edgecolor(c)
        for i, (d, c) in enumerate(zip(data, colors)):
            x = np.random.normal(i+1, 0.05, size=len(d))
            ax.scatter(x, d, color=c, s=18, alpha=0.7, zorder=3, edgecolors="white", linewidths=0.3)
            q1, med, q3 = np.percentile(d, [25,50,75])
            ax.hlines([q1,med,q3], i+0.75, i+1.25, color=c, lw=1.5)
        ax.set_xticks(range(1, len(labels)+1)); ax.set_xticklabels(labels)
        ax.set_title(TASK_CN[task], fontsize=12)
        ax.set_ylim(0.3, 0.8)
        # single 基线
        sy = [r["Y"] for r in rows if r["task"]==task and r["topo"]=="single" and r["Y"]]
        if sy:
            m, lo, hi = bootstrap_ci(sy)
            ax.axhline(m, color=OI["single"], ls="--", lw=1.2, alpha=0.8)
            ax.fill_between([-0.5, len(labels)+0.5], lo, hi, color=OI["single"], alpha=0.1)
    axes[0].set_ylabel("Y (产出质量)")
    fig.suptitle("F2  固定 N=7：架构差异 >> 数量差异（虚线=单Agent 95%CI带）", fontsize=13, fontweight="bold", y=1.02)
    save(fig, "F2_raincloud_N7")

# ============================================================
# F3 — 效应量分解条形图：拓扑≫N 的硬证据
# ============================================================
def eta_squared(rows, factor, task=None):
    """单因素 η² for a factor on Y. factor ∈ {'topo','n','task'}."""
    sub = [r for r in rows if r["Y"] is not None and (task is None or r["task"]==task)]
    if not sub: return 0.0
    groups = defaultdict(list)
    for r in sub:
        groups[r[factor]].append(r["Y"])
    groups = {k: v for k, v in groups.items() if len(v) >= 2}
    if len(groups) < 2: return 0.0
    all_y = np.array([r["Y"] for r in sub])
    grand = all_y.mean()
    ss_between = sum(len(v) * (np.mean(v) - grand)**2 for v in groups.values())
    ss_total = ((all_y - grand)**2).sum()
    return float(ss_between / ss_total) if ss_total > 0 else 0.0

def fig3_eta_squared(rows):
    factors = [("topo", "拓扑"), ("n", "Agent数量 N"), ("task", "任务类型")]
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    # 全局 + 分任务
    labels, vals, colors = [], [], []
    for f, cn in factors:
        e = eta_squared(rows, f)
        labels.append(f"{cn}\n(全局)"); vals.append(e); colors.append("#0072B2")
    for task, c in zip(TASKS, ["#009E73", "#D55E00"]):
        e = eta_squared(rows, "topo", task)
        labels.append(f"拓扑\n({task})"); vals.append(e); colors.append(c)
    bars = ax.barh(labels, vals, color=colors, alpha=0.85, edgecolor="white")
    for b, v in zip(bars, vals):
        ax.text(v + 0.003, b.get_y()+b.get_height()/2, f"{v:.3f}", va="center", fontsize=9)
    ax.set_xlabel(r"效应量 $\eta^2$（解释 Y 方差的比例）")
    ax.set_title("F3  效应量分解：拓扑架构主导，Agent数量贡献微小", fontsize=12, fontweight="bold")
    # 参考线：Cohen 标准
    for x, lab in [(0.01,"小"),(0.06,"中"),(0.14,"大")]:
        ax.axvline(x, color="#999", ls=":", lw=0.8, alpha=0.6)
        ax.text(x, -0.7, lab, fontsize=7, color="#999", ha="center")
    ax.invert_yaxis()
    save(fig, "F3_eta_squared")

# ============================================================
# F4 — PCA biplot: M 指标的潜结构
# ============================================================
def fig4_pca_biplot(rows):
    feats = ["phi_recv", "phi_sys", "redundancy_rbar", "turn_balance_B",
             "dim_coverage_omega", "closure_lambda"]
    X, meta = [], []
    for r in rows:
        if r["topo"] == "single": continue
        v = [r.get(f) for f in feats]
        if any(x is None for x in v): continue
        X.append(v); meta.append((r["task"], r["topo"]))
    X = np.array(X)
    Xs = StandardScaler().fit_transform(X)
    pca = PCA()
    comps = pca.fit_transform(Xs)
    fig, ax = plt.subplots(figsize=(8.5, 6.5))
    # 散点按拓扑着色
    for topo in TOPO_ORDER:
        idx = [i for i, (t, tp) in enumerate(meta) if tp == topo]
        if not idx: continue
        ax.scatter(comps[idx,0], comps[idx,1], color=OI[topo], s=24, alpha=0.6,
                   edgecolors="white", linewidths=0.3, label=topo)
    # 任务用 marker 区分
    # 载荷箭头
    loadings = pca.components_.T * np.sqrt(pca.explained_variance_)
    for i, f in enumerate(feats):
        ax.annotate("", xy=(loadings[i,0], loadings[i,1]), xytext=(0,0),
                    arrowprops=dict(arrowstyle="->", color="#222", lw=1.4))
        fcn = {"phi_recv":"Φ_recv","phi_sys":"Φ_sys","redundancy_rbar":"R̄ 冗余",
               "turn_balance_B":"B 均衡","dim_coverage_omega":"Ω覆盖","closure_lambda":"Λ闭环"}[f]
        # YaHei 缺 R̄/↔，用 fallback：冗余率
        fcn = {"phi_recv":"Φ_recv","phi_sys":"Φ_sys","redundancy_rbar":"冗余率 R",
               "turn_balance_B":"均衡 B","dim_coverage_omega":"Ω覆盖","closure_lambda":"Λ闭环"}[f]
        ax.text(loadings[i,0]*1.12, loadings[i,1]*1.12, fcn, fontsize=9, color="#222", fontweight="bold")
    ev = pca.explained_variance_ratio_
    ax.set_xlabel(f"PC1 ({ev[0]*100:.1f}% 方差)")
    ax.set_ylabel(f"PC2 ({ev[1]*100:.1f}% 方差)")
    ax.set_title("F4  通信质量 M 的潜结构（PCA biplot）", fontsize=13, fontweight="bold")
    ax.axhline(0, color="#ccc", lw=0.5); ax.axvline(0, color="#ccc", lw=0.5)
    ax.legend(title="拓扑", loc="lower right", fontsize=8)
    save(fig, "F4_pca_biplot")

# ============================================================
# F5 — CommScore → Y：分拓扑呈现（探索发现：关系拓扑依赖）
# 左：chain/star/graph/hybrid 四面板分拓扑散点+拟合
# 右：拓扑级聚合点 + 棒棒糖图（每个拓扑的 M↔Y Spearman）
# ============================================================
def fig5_comm_vs_Y(rows):
    fig = plt.figure(figsize=(14, 6))
    gs = fig.add_gridspec(2, 4, hspace=0.35, wspace=0.3)
    # 上排：四个拓扑的散点+拟合
    for col, topo in enumerate(TOPO_ORDER):
        ax = fig.add_subplot(gs[0, col])
        pts = [(r["comm_score"], r["Y"]) for r in rows if r["topo"]==topo
               and r["comm_score"] is not None and r["Y"] is not None]
        if len(pts) >= 3:
            xs, ys = zip(*pts)
            ax.scatter(xs, ys, color=OI[topo], s=18, alpha=0.65, edgecolors="white", linewidths=0.3)
            # 拟合线
            if len(pts) >= 5:
                z = np.polyfit(xs, ys, 1)
                xx = np.linspace(min(xs), max(xs), 50)
                ax.plot(xx, np.polyval(z, xx), color="#222", lw=1.8, ls="--")
            rho, p = stats.spearmanr(xs, ys) if len(pts)>=5 else (0,1)
            star = "***" if p<0.001 else ("**" if p<0.01 else ("*" if p<0.05 else "ns"))
            ax.set_title(f"{topo}  ρ={rho:+.2f} {star}  n={len(pts)}", fontsize=10, color=OI[topo])
        ax.set_xlabel("M", fontsize=8); ax.set_ylabel("Y", fontsize=8)
        ax.tick_params(labelsize=7)
    # 下排跨2列：棒棒糖图（M↔Y Spearman per topo）
    ax = fig.add_subplot(gs[1, :2])
    res = []
    for topo in TOPO_ORDER:
        pts = [(r["comm_score"], r["Y"]) for r in rows if r["topo"]==topo and r["comm_score"] and r["Y"]]
        if len(pts) >= 5:
            xs, ys = zip(*pts)
            rho, p = stats.spearmanr(xs, ys)
            res.append((topo, rho, p))
    res.sort(key=lambda x: x[1])
    for i, (topo, rho, p) in enumerate(res):
        c = OI[topo]
        ax.hlines(i, 0, rho, color=c, lw=3)
        ax.scatter(rho, i, color=c, s=120, zorder=3, edgecolors="white", linewidths=1)
        star = "***" if p<0.001 else ("**" if p<0.01 else ("*" if p<0.05 else "ns"))
        ax.text(rho + (0.03 if rho>=0 else -0.03), i, f"{rho:+.2f} {star}",
                va="center", ha="left" if rho>=0 else "right", fontsize=10, fontweight="bold")
    ax.set_yticks(range(len(res))); ax.set_yticklabels([r[0] for r in res])
    ax.axvline(0, color="#666", lw=1, ls="-")
    ax.axvspan(-1, 0, color="#D55E00", alpha=0.05)
    ax.axvspan(0, 1, color="#009E73", alpha=0.05)
    ax.set_xlabel("Spearman ρ (M ↔ Y)")
    ax.set_title("通信边际收益：结构化拓扑为正，去中心化递减", fontsize=10, fontweight="bold")
    ax.set_xlim(-0.6, 0.6)
    # 下排右2列：拓扑级聚合散点（M均值 vs Y均值，按任务）
    ax = fig.add_subplot(gs[1, 2:])
    for task in TASKS:
        for topo in TOPO_ORDER:
            sub = [r for r in rows if r["task"]==task and r["topo"]==topo
                   and r["comm_score"] is not None and r["Y"] is not None]
            if not sub: continue
            mm = np.mean([r["comm_score"] for r in sub])
            ym = np.mean([r["Y"] for r in sub])
            mk = "o" if task=="fundamental" else "s"
            ax.scatter(mm, ym, color=OI[topo], s=160, marker=mk, alpha=0.85,
                       edgecolors="white", linewidths=1.5, zorder=3)
            ax.text(mm, ym+0.008, f"{topo[:3]}", ha="center", fontsize=7, color=OI[topo])
    ax.set_xlabel("拓扑级 M 均值"); ax.set_ylabel("拓扑级 Y 均值")
    ax.set_title("聚合到拓扑层：M↔Y 趋正（○基本面 □活动）", fontsize=10, fontweight="bold")
    fig.suptitle("F5  通信质量 M → 产出质量 Y：关系是拓扑依赖的（*p<0.05 **p<0.01 ***p<0.001）",
                 fontsize=13, fontweight="bold", y=1.01)
    save(fig, "F5_comm_vs_Y")

# ============================================================
# F6 — 斜率图/平行坐标：任务×拓扑 Y（Q3：任务决定最优拓扑）
# ============================================================
def fig6_task_topo_slopes(rows):
    fig, ax = plt.subplots(figsize=(8.5, 5))
    x_pos = {"fundamental": 0, "activity": 1}
    for topo in TOPO_ORDER:
        ys = []
        for task in TASKS:
            vals = [r["Y"] for r in rows if r["task"]==task and r["topo"]==topo and r["Y"]]
            m, lo, hi = bootstrap_ci(vals) if vals else (np.nan, np.nan, np.nan)
            ys.append((m, lo, hi))
        xs = [0, 1]
        ms = [y[0] for y in ys]
        ax.plot(xs, ms, "-o", color=OI[topo], lw=2, markersize=9, label=topo, alpha=0.85)
        # CI 带
        for xi, (m, lo, hi) in zip(xs, ys):
            if not np.isnan(m):
                ax.vlines(xi, lo, hi, color=OI[topo], lw=3, alpha=0.25)
        # 端点标注
        ax.text(-0.08, ys[0][0], f"{ys[0][0]:.3f}", color=OI[topo], fontsize=8, ha="right", va="center")
        ax.text(1.08, ys[1][0], f"{ys[1][0]:.3f}", color=OI[topo], fontsize=8, ha="left", va="center")
    # single 基线
    for task in TASKS:
        sy = [r["Y"] for r in rows if r["task"]==task and r["topo"]=="single" and r["Y"]]
        m, lo, hi = bootstrap_ci(sy)
        xi = x_pos[task]
        ax.hlines(m, xi-0.15, xi+0.15, color=OI["single"], lw=2.5, ls="--")
    ax.set_xticks([0,1]); ax.set_xticklabels([TASK_CN[t] for t in TASKS], fontsize=11)
    ax.set_ylabel("Y 均值 (95%CI)")
    ax.set_xlim(-0.3, 1.3)
    ax.set_title("F6  任务类型 × 拓扑：最优架构随任务翻转", fontsize=13, fontweight="bold")
    ax.legend(title="拓扑", loc="lower right", fontsize=9)
    ax.text(0.5, -0.12, "灰色虚线=单Agent基线  |  连线斜率=拓扑对两种任务的适配差异",
            transform=ax.transAxes, ha="center", fontsize=8.5, color="#666")
    # F7 x 轴标签里的 ↔ 改为中文
    save(fig, "F6_task_topo_slopes")

# ============================================================
# F7 — 决策矩阵表（Q4：怎么选）—— 干净的结果总表
# 行=拓扑，列=任务，每格 Y均值±95%CI + n，最优高亮
# ============================================================
def fig7_decision_quadrant(rows):
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.axis("off")
    # 收集数据
    cell_text = []; cell_colors = []
    best_per_task = {}
    for task in TASKS:
        sub = {t: [r["Y"] for r in rows if r["task"]==task and r["topo"]==t and r["Y"]]
               for t in TOPO_ORDER}
        means = {t: (np.mean(v) if v else 0) for t, v in sub.items()}
        best_per_task[task] = max(means, key=means.get) if any(sub.values()) else None
    # 表内容
    header = ["拓扑", "基本面(深度型)\nY ± 95%CI [n]", "活动(广度型)\nY ± 95%CI [n]", "优势任务"]
    for topo in TOPO_ORDER + ["single"]:
        row_data = [topo]
        per_task_mean = {}
        for task in TASKS:
            ys = [r["Y"] for r in rows if r["task"]==task and r["topo"]==topo and r["Y"]]
            if ys:
                m, lo, hi = bootstrap_ci(ys)
                row_data.append(f"{m:.3f} ± {(hi-lo)/2:.3f}  [{len(ys)}]")
                per_task_mean[task] = m
            else:
                row_data.append("—")
                per_task_mean[task] = None
        # 优势任务
        valid_t = {t: v for t, v in per_task_mean.items() if v is not None}
        adv = max(valid_t, key=valid_t.get) if valid_t else "—"
        adv_cn = {"fundamental":"深度型","activity":"广度型"}.get(adv, adv)
        row_data.append(adv_cn)
        cell_text.append(row_data)
    # 颜色：最优格高亮
    table = ax.table(cellText=cell_text, colLabels=header, loc="center", cellLoc="center")
    table.auto_set_font_size(False); table.set_fontsize(10)
    table.scale(1, 1.8)
    # 表头样式
    for j in range(len(header)):
        c = table[0, j]
        c.set_facecolor("#333"); c.set_text_props(color="white", fontweight="bold")
    # 最优高亮
    for i, topo in enumerate(TOPO_ORDER + ["single"], start=1):
        for j, task in enumerate(TASKS, start=1):
            if best_per_task.get(task) == topo:
                table[i, j].set_facecolor("#009E73")
                table[i, j].set_text_props(fontweight="bold", color="white")
        # 拓扑名列着色
        table[i, 0].set_text_props(color=OI.get(topo, "#333"), fontweight="bold")
    ax.set_title("F7  任务-架构适配决策表（绿格=该任务最优架构，Y±95%Bootstrap CI）",
                 fontsize=12, fontweight="bold", pad=15)
    save(fig, "F7_decision_quadrant")

# ============================================================
# F8 — 冲突动力学散点（Q5）
# ============================================================
def fig8_conflict(rows):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    # 左：冲突频率 vs Y
    ax = axes[0]
    for topo in ["graph", "hybrid"]:
        pts = [(r["conflict_freq"], r["Y"]) for r in rows if r["topo"]==topo
               and r["conflict_freq"] is not None and r["Y"] is not None]
        if pts:
            xs, ys = zip(*pts)
            ax.scatter(xs, ys, color=OI[topo], s=26, alpha=0.65, label=topo, edgecolors="white", linewidths=0.3)
    ax.set_xlabel("冲突频率 (ConflictFreq)"); ax.set_ylabel("Y")
    ax.set_title("冲突频率 vs 产出质量", fontsize=12)
    ax.legend(fontsize=9)
    # 右：冲突解决率 vs Y
    ax = axes[1]
    for topo in ["graph", "hybrid"]:
        pts = [(r["resolve_rate"], r["Y"]) for r in rows if r["topo"]==topo
               and r["resolve_rate"] is not None and r["Y"] is not None]
        if pts:
            xs, ys = zip(*pts)
            ax.scatter(xs, ys, color=OI[topo], s=26, alpha=0.65, label=topo, edgecolors="white", linewidths=0.3)
            if len(pts) >= 5:
                rho, p = stats.spearmanr(xs, ys)
                ax.text(0.03, 0.03, f"{topo}: ρ={rho:.2f} p={p:.3f}", transform=ax.transAxes,
                        va="bottom", fontsize=8, color=OI[topo])
    ax.set_xlabel("冲突解决率 (ResolveRate)"); ax.set_ylabel("Y")
    ax.set_title("冲突解决率 vs 产出质量", fontsize=12)
    ax.legend(fontsize=9)
    fig.suptitle("F8  冲突动力学：频率未必有害，解决率才是关键", fontsize=13, fontweight="bold", y=1.02)
    save(fig, "F8_conflict")

# ============================================================
# 统计汇总 → JSON
# ============================================================
def stats_summary(rows):
    out = {"overview": {}, "Q0_multi_vs_single": {}, "Q1_topology": {},
           "Q2_mediator": {}, "Q3_task_interaction": {}, "Q5_conflict": {}}

    # 概览
    out["overview"]["total_valid_runs"] = len(rows)
    out["overview"]["excluded_failed"] = sum(1 for p in ROOT.rglob("scores.json")
        if json.loads(p.read_text(encoding="utf-8")).get("comm_score_status") == "failed_run")

    # Q0: 多 vs 单（每任务）
    for task in TASKS:
        sy = [r["Y"] for r in rows if r["task"]==task and r["topo"]=="single" and r["Y"]]
        my = [r["Y"] for r in rows if r["task"]==task and r["topo"]!="single" and r["Y"]]
        u, p = stats.mannwhitneyu(sy, my, alternative="two-sided")
        d = (mean(my) - mean(sy)) / (stdev(my) if len(my)>1 else 1)
        out["Q0_multi_vs_single"][task] = {
            "single_Y": round(mean(sy),4), "multi_Y": round(mean(my),4),
            "delta": round(mean(my)-mean(sy),4), "U_p": float(p), "cohen_d": round(d,3),
            "multi_better": mean(my) > mean(sy),
        }

    # Q1: 拓扑主效应 η²（每任务 Kruskal-Wallis）
    for task in TASKS:
        groups = [np.array([r["Y"] for r in rows if r["task"]==task and r["topo"]==t and r["Y"]])
                  for t in TOPO_ORDER]
        groups = [g for g in groups if len(g)>=2]
        H, p = stats.kruskal(*groups) if len(groups)>=2 else (0,1)
        out["Q1_topology"][task] = {
            "eta2_topology": round(eta_squared(rows, "topo", task),4),
            "eta2_N": round(eta_squared(rows, "n", task),4),
            "kruskal_H": float(H), "kruskal_p": float(p),
            "best_topology": max(TOPO_ORDER,
                key=lambda t: mean([r["Y"] for r in rows if r["task"]==task and r["topo"]==t and r["Y"]] or [0])),
        }

    # Q2: M↔Y 相关（全局+分拓扑）
    valid = [r for r in rows if r["comm_score"] is not None and r["Y"] is not None and r["topo"]!="single"]
    if len(valid) >= 5:
        xs = [r["comm_score"] for r in valid]; ys = [r["Y"] for r in valid]
        rho, p = stats.spearmanr(xs, ys)
        out["Q2_mediator"]["global_spearman"] = {"rho": round(float(rho),4), "p": float(p), "n": len(valid)}
    for topo in TOPO_ORDER:
        pts = [(r["comm_score"], r["Y"]) for r in valid if r["topo"]==topo]
        if len(pts) >= 5:
            xs, ys = zip(*pts)
            rho, p = stats.spearmanr(xs, ys)
            out["Q2_mediator"][topo] = {"rho": round(float(rho),4), "p": float(p), "n": len(pts)}

    # Q3: 拓扑×任务交互（最优翻转）
    best = {}
    for task in TASKS:
        scores = {t: mean([r["Y"] for r in rows if r["task"]==task and r["topo"]==t and r["Y"]] or [0])
                  for t in TOPO_ORDER}
        best[task] = max(scores, key=scores.get)
        out["Q3_task_interaction"][task] = {t: round(v,4) for t, v in scores.items()}
    out["Q3_task_interaction"]["best_per_task"] = best
    out["Q3_task_interaction"]["topology_flips"] = best["fundamental"] != best["activity"]

    # Q5: 冲突
    for topo in ["graph", "hybrid"]:
        cf = [r["conflict_freq"] for r in rows if r["topo"]==topo and r["conflict_freq"] is not None]
        rr = [r["resolve_rate"] for r in rows if r["topo"]==topo and r["resolve_rate"] is not None]
        out["Q5_conflict"][topo] = {
            "conflict_freq_mean": round(mean(cf),4) if cf else None,
            "resolve_rate_mean": round(mean(rr),4) if rr else None,
            "n": len(cf),
        }

    sp = ROOT / "analysis" / "stats_summary.json"
    sp.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n统计汇总 → {sp.relative_to(ROOT)}")
    return out

# ============================================================
# main
# ============================================================
def main():
    rows = load()
    print(f"加载 {len(rows)} 有效 run（已排除 failed_run）")
    print(f"输出目录: {OUT.resolve()}\n")

    fig1_topo_N_heatmap(rows)
    fig2_raincloud(rows)
    fig3_eta_squared(rows)
    fig4_pca_biplot(rows)
    fig5_comm_vs_Y(rows)
    fig6_task_topo_slopes(rows)
    fig7_decision_quadrant(rows)
    fig8_conflict(rows)

    s = stats_summary(rows)
    print("\n" + "="*60)
    print("核心结论：")
    for task in TASKS:
        q0 = s["Q0_multi_vs_single"][task]
        print(f"  [{task}] 单={q0['single_Y']} 多={q0['multi_Y']} Δ={q0['delta']:+.3f} p={q0['U_p']:.3f} {'✓' if q0['multi_better'] else '✗'}")
    for task in TASKS:
        q1 = s["Q1_topology"][task]
        print(f"  [{task}] η²(拓扑)={q1['eta2_topology']} vs η²(N)={q1['eta2_N']}  最优={q1['best_topology']}  KW p={q1['kruskal_p']:.4f}")
    q2 = s["Q2_mediator"]
    print(f"  [全局] M↔Y Spearman ρ={q2['global_spearman']['rho']} p={q2['global_spearman']['p']:.2e}")
    q3 = s["Q3_task_interaction"]
    print(f"  [Q3] 基本面最优={q3['best_per_task']['fundamental']}  活动最优={q3['best_per_task']['activity']}  翻转={q3['topology_flips']}")

if __name__ == "__main__":
    main()
