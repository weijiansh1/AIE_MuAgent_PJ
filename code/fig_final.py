#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
fig_final.py — 最终版图表
- 统一简洁中文 title（无编号前缀、无问号）
- EXP2 重画：原始散点+原始折线(淡)+平滑曲线(粗)三层叠加
- PCA biplot：对 M 子指标做主成分分析（样本=run，按拓扑着色）
同时重画 NB/NC/EXP1 统一 title
"""
import json
from pathlib import Path
from statistics import mean
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
from scipy.stats import spearmanr
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler
from matplotlib.colors import LinearSegmentedColormap

sns.set_theme(style="whitegrid", context="paper", font="Microsoft YaHei")
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["font.family"] = ["Microsoft YaHei", "DejaVu Sans"]
plt.rcParams["mathtext.fontset"] = "dejavuserif"

OI = {"single":"#999999","chain":"#0072B2","star":"#009E73","graph":"#D55E00","hybrid":"#CC79A7"}
TOPO_ORDER = ["chain","star","graph","hybrid"]
TASK_CN = {"fundamental":"基本面分析(深度型)","activity":"活动策划(广度型)"}
NS = [3,5,7,9]
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "analysis" / "figures_pub"

def load():
    rows = []
    for p in ROOT.rglob("scores.json"):
        try: d = json.loads(p.read_text(encoding="utf-8"))
        except: continue
        if d.get("comm_score_status") == "failed_run": continue
        y = ((d.get("Y") or {}).get("v4pro") or {}).get("weighted_mean")
        if y is None or y < 0.3: continue
        rows.append({"task": d.get("task"), "topo": d.get("topology"),
                     "n": d.get("n_agents"), "Y": y, "M": d.get("comm_score"),
                     "redun": d.get("redundancy_rbar"), "phi_recv": d.get("phi_recv"),
                     "phi_sys": d.get("phi_sys"), "omega": d.get("dim_coverage_omega"),
                     "psi": d.get("fact_consistency_psi"), "balance": d.get("turn_balance_B"),
                     "closure": d.get("closure_lambda")})
    return rows
rows = load()

def smooth(arr, w):
    if len(arr) < w: return np.array(arr, dtype=float)
    return np.convolve(arr, np.ones(w)/w, mode="valid")

def tight_ylim(vals, pad=0.015):
    lo, hi = min(vals), max(vals)
    rng = hi - lo
    return (lo - pad - rng*0.08, hi + pad + rng*0.08)

# ============================================================
# 1. 拓扑×N → Y 折线图（原 NB）
# ============================================================
def fig_N_vs_Y():
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.5))
    for ax, task in zip(axes, ["fundamental","activity"]):
        all_means = []
        for topo in TOPO_ORDER:
            means = []
            for n in NS:
                ys = [r["Y"] for r in rows if r["task"]==task and r["topo"]==topo and r["n"]==n]
                means.append(mean(ys) if ys else np.nan)
                if ys: all_means.append(mean(ys))
            valid_ns = [n for n, m in zip(NS, means) if not np.isnan(m)]
            valid_ms = [m for m in means if not np.isnan(m)]
            if valid_ns:
                ax.plot(valid_ns, valid_ms, "-o", color=OI[topo], lw=2.6, ms=11,
                        label=topo, zorder=4, markeredgecolor="white", markeredgewidth=1.3)
        ax.set_xticks(NS); ax.set_xticklabels([f"N={n}" for n in NS])
        ax.set_xlabel("Agent 数量 N")
        ax.set_ylabel("Y 均值")
        lo, hi = tight_ylim(all_means)
        lo = np.floor(lo*50)/50; hi = np.ceil(hi*50)/50
        ax.set_ylim(lo, hi)
        ax.set_yticks(np.arange(lo, hi+0.001, 0.02))
        ax.set_title(TASK_CN[task], fontsize=12, fontweight="bold")
        ax.legend(title="拓扑", fontsize=8, loc="best")
        ax.grid(alpha=0.3)
    fig.suptitle("产出质量随 Agent 数量的变化", fontsize=14, fontweight="bold")
    plt.tight_layout()
    fig.savefig(OUT/"fig_N_vs_Y.png", dpi=150); plt.close(fig)
    print("  ✓ fig_N_vs_Y")

# ============================================================
# 2. 拓扑×N → Y 热力图（原 NC，红色调，已修）
# ============================================================
def fig_heatmap():
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5))
    red_cmap = LinearSegmentedColormap.from_list("red", ["#FFF5F0","#FEE0D2","#FCBBA1","#FC9272","#FB6A4A","#EF3B2C","#CB181D","#99000D"])
    for ax, task in zip(axes, ["fundamental","activity"]):
        mat = np.full((len(TOPO_ORDER), len(NS)), np.nan)
        for i, topo in enumerate(TOPO_ORDER):
            for j, n in enumerate(NS):
                ys = [r["Y"] for r in rows if r["task"]==task and r["topo"]==topo and r["n"]==n]
                if ys: mat[i,j] = mean(ys)
        im = ax.imshow(mat, cmap=red_cmap, aspect="auto", vmin=0.5, vmax=0.72)
        ax.set_xticks(range(len(NS))); ax.set_xticklabels([f"N={n}" for n in NS])
        ax.set_yticks(range(len(TOPO_ORDER))); ax.set_yticklabels(TOPO_ORDER)
        ax.set_xlabel("Agent 数量 N")
        ax.set_title(TASK_CN[task], fontsize=12, fontweight="bold")
        ax.grid(False); ax.tick_params(length=0)
        for spine in ax.spines.values(): spine.set_visible(False)
        for i in range(len(TOPO_ORDER)):
            for j in range(len(NS)):
                if not np.isnan(mat[i,j]):
                    col = "white" if mat[i,j] > 0.64 else "#333"
                    ax.text(j, i, f"{mat[i,j]:.3f}", ha="center", va="center",
                            color=col, fontsize=9, fontweight="bold")
                else:
                    ax.text(j, i, "—", ha="center", va="center", color="#bbb", fontsize=10)
        flat = [(mat[i,j], i, j) for i in range(len(TOPO_ORDER)) for j in range(len(NS)) if not np.isnan(mat[i,j])]
        if flat:
            _, bi, bj = max(flat)
            ax.add_patch(plt.Rectangle((bj-0.5, bi-0.5), 1, 1, fill=False, edgecolor="#1a1a1a", lw=3))
    fig.subplots_adjust(right=0.88)
    cbar_ax = fig.add_axes([0.90, 0.15, 0.018, 0.7])
    fig.colorbar(im, cax=cbar_ax, label="Y 均值")
    fig.suptitle("拓扑与 Agent 数量对产出质量的联合影响", fontsize=14, fontweight="bold")
    fig.savefig(OUT/"fig_heatmap.png", dpi=150, bbox_inches="tight"); plt.close(fig)
    print("  ✓ fig_heatmap")

# ============================================================
# 3. M↔Y 趋势（原 EXP1）：按M升序，原始散点+平滑线
# ============================================================
def fig_M_Y_trend():
    both = [r for r in rows if r["M"] is not None and r["topo"]!="single"]
    order = sorted(both, key=lambda r: r["M"])
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(15, 7), sharex=True,
                                    gridspec_kw={"height_ratios":[1,1]})
    xs = np.arange(len(order))
    Ms = np.array([r["M"] for r in order]); Ys = np.array([r["Y"] for r in order])
    for task, c in [("fundamental","#0072B2"),("activity","#D55E00")]:
        idxs = [i for i,r in enumerate(order) if r["task"]==task]
        if idxs:
            for ax in (ax1, ax2):
                ax.axvspan(min(idxs)-0.5, max(idxs)+0.5, color=c, alpha=0.06)
    # 上：M 原始点 + 平滑
    ax1.scatter(xs, Ms, c=[OI[r["topo"]] for r in order], s=10, alpha=0.5, zorder=3)
    ax1.plot(xs, Ms, color="#666", lw=0.5, alpha=0.3)
    w = 30
    ax1.plot(range(w-1, len(Ms)), smooth(Ms, w), color="#0072B2", lw=2.8, label=f"滑动均值(w={w})")
    ax1.set_ylabel("通信质量 M")
    ax1.set_ylim(0.5, 1.0)
    ax1.legend(loc="upper left", fontsize=9)
    # 下：Y 原始点 + 平滑
    ax2.scatter(xs, Ys, c=[OI[r["topo"]] for r in order], s=10, alpha=0.5, zorder=3)
    ax2.plot(xs, Ys, color="#666", lw=0.5, alpha=0.3)
    ax2.plot(range(w-1, len(Ys)), smooth(Ys, w), color="#D55E00", lw=2.8, label=f"滑动均值(w={w})")
    ax2.set_ylabel("产出质量 Y")
    ax2.set_ylim(0.4, 0.8)
    ax2.set_xlabel("样本序号（按 M 升序）")
    ax2.legend(loc="upper left", fontsize=9)
    from matplotlib.patches import Patch
    handles = [Patch(color=OI[t], label=t) for t in ["chain","star","graph","hybrid"]]
    ax1.legend(handles=handles + [plt.Line2D([0],[0], color="#0072B2", lw=2.8, label="M滑动均值")],
               loc="upper left", fontsize=8, ncol=3)
    fig.suptitle("按通信质量排序的全部样本", fontsize=14, fontweight="bold")
    plt.tight_layout()
    fig.savefig(OUT/"fig_M_Y_trend.png", dpi=150); plt.close(fig)
    print("  ✓ fig_M_Y_trend")

# ============================================================
# 4. EXP2 重画：分拓扑，原始散点+原始折线(淡)+平滑曲线(粗)三层
# ============================================================
def fig_topo_MY_overlay():
    both = [r for r in rows if r["M"] is not None and r["topo"]!="single"]
    fig, axes = plt.subplots(2, 2, figsize=(14, 8))
    for ax, topo in zip(axes.flat, TOPO_ORDER):
        sub = sorted([r for r in both if r["topo"]==topo], key=lambda r: r["M"])
        if len(sub) < 5: continue
        xs = np.arange(len(sub))
        Ms = np.array([r["M"] for r in sub]); Ys = np.array([r["Y"] for r in sub])
        w = max(5, len(sub)//6)
        # 三层：散点 + 原始折线(淡) + 平滑(粗)
        ax.scatter(xs, Ys, color="#D55E00", s=14, alpha=0.4, zorder=2)
        ax.plot(xs, Ys, color="#D55E00", lw=0.6, alpha=0.25, zorder=1)
        Ms_s = smooth(Ms, w); Ys_s = smooth(Ys, w)
        ax.plot(xs[w-1:], Ys_s, color="#D55E00", lw=3, label="Y 平滑", zorder=4)
        ax2 = ax.twinx()
        ax2.scatter(xs, Ms, color="#0072B2", s=14, alpha=0.4, zorder=2)
        ax2.plot(xs, Ms, color="#0072B2", lw=0.6, alpha=0.25, zorder=1)
        ax2.plot(xs[w-1:], Ms_s, color="#0072B2", lw=3, label="M 平滑", zorder=4)
        ax.set_ylabel("产出质量 Y", color="#D55E00")
        ax2.set_ylabel("通信质量 M", color="#0072B2")
        ax.tick_params(axis="y", labelcolor="#D55E00", labelsize=8)
        ax2.tick_params(axis="y", labelcolor="#0072B2", labelsize=8)
        # 收紧y轴让变化明显
        ax.set_ylim(min(Ys)-0.03, max(Ys)+0.03)
        ax2.set_ylim(min(Ms)-0.03, max(Ms)+0.03)
        rho, p = spearmanr(Ms, Ys)
        star = "***" if p<0.001 else ("**" if p<0.01 else ("*" if p<0.05 else "ns"))
        ax.set_title(f"{topo}（ρ={rho:+.2f} {star}，n={len(sub)}）", fontsize=11, fontweight="bold")
        ax.set_xlabel("样本序号（按 M 升序）")
    fig.suptitle("各拓扑内通信质量与产出质量的协同变化", fontsize=14, fontweight="bold")
    plt.tight_layout()
    fig.savefig(OUT/"fig_topo_MY_overlay.png", dpi=150); plt.close(fig)
    print("  ✓ fig_topo_MY_overlay")

# ============================================================
# 5. PCA biplot：对 M 子指标做主成分分析
# ============================================================
def fig_pca_biplot():
    feats = ["phi_recv","phi_sys","redun","omega","psi","balance","closure"]
    feat_cn = {"phi_recv":"φ_recv","phi_sys":"φ_sys","redun":"冗余R","omega":"覆盖Ω",
               "psi":"一致Ψ","balance":"均衡B","closure":"闭环Λ"}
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
    fig, ax = plt.subplots(figsize=(9, 7))
    # 散点按拓扑着色
    for topo in TOPO_ORDER:
        idx = [i for i, (t, tp) in enumerate(meta) if tp == topo]
        if not idx: continue
        ax.scatter(comps[idx,0], comps[idx,1], color=OI[topo], s=28, alpha=0.55,
                   edgecolors="white", linewidths=0.4, label=topo, zorder=3)
    # 拓扑中心标记（均值 + 文字）
    for topo in TOPO_ORDER:
        idx = [i for i, (t, tp) in enumerate(meta) if tp == topo]
        if idx:
            cx, cy = comps[idx,0].mean(), comps[idx,1].mean()
            ax.scatter(cx, cy, color=OI[topo], s=200, marker="X",
                       edgecolors="#222", linewidths=1.5, zorder=5)
    # 载荷箭头
    loadings = pca.components_.T * np.sqrt(pca.explained_variance_)
    for i, f in enumerate(feats):
        ax.annotate("", xy=(loadings[i,0]*1.1, loadings[i,1]*1.1), xytext=(0,0),
                    arrowprops=dict(arrowstyle="->", color="#222", lw=1.6))
        ax.text(loadings[i,0]*1.25, loadings[i,1]*1.25, feat_cn[f],
                fontsize=10, color="#222", fontweight="bold",
                ha="center", va="center")
    ev = pca.explained_variance_ratio_
    ax.set_xlabel(f"主成分一 ({ev[0]*100:.1f}%)", fontsize=11)
    ax.set_ylabel(f"主成分二 ({ev[1]*100:.1f}%)", fontsize=11)
    ax.axhline(0, color="#ddd", lw=0.8); ax.axvline(0, color="#ddd", lw=0.8)
    ax.legend(title="拓扑", loc="lower right", fontsize=9)
    fig.suptitle("通信质量指标的主成分结构", fontsize=14, fontweight="bold")
    plt.tight_layout()
    fig.savefig(OUT/"fig_pca_biplot.png", dpi=150); plt.close(fig)
    print("  ✓ fig_pca_biplot")
    # 输出方差解释
    print(f"    方差解释: PC1={ev[0]*100:.1f}% PC2={ev[1]*100:.1f}% PC3={ev[2]*100:.1f}% 累计前2={sum(ev[:2])*100:.1f}%")
    return ev

fig_N_vs_Y()
fig_heatmap()
fig_M_Y_trend()
fig_topo_MY_overlay()
ev = fig_pca_biplot()
print("\n全部完成")
