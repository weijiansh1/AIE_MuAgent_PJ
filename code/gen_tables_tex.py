#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""gen_tables_tex.py — 生成 LaTeX 三线表（修复版）"""
import json, math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
data = json.loads((ROOT / "analysis" / "tables_data.json").read_text(encoding="utf-8"))

def star(p):
    if p is None or (isinstance(p,float) and math.isnan(p)): return ""
    if p < 0.001: return "$^{***}$"
    if p < 0.01: return "$^{**}$"
    if p < 0.05: return "$^{*}$"
    return ""

def fmt_rho(rho, p):
    if rho is None or (isinstance(rho,float) and math.isnan(rho)): return "--"
    return f"${rho:+.2f}${star(p)}"

tables = []

# ===== 表1 决策表 =====
t1 = data["table1_decision"]; best = t1["best"]
HL = r"\cellcolor{blue!15}"  # 浅蓝高亮
L = [r"\begin{table}[htbp]\centering",
     r"\caption{拓扑与任务类型对产出质量的影响（均值 $\pm$ 95\% Bootstrap CI）}",
     r"\label{tab:decision}",
     r"\begin{tabular}{lcc}\toprule",
     r"拓扑 & 基本面分析（深度型） & 活动策划（广度型） \\\midrule"]
for row in t1["rows"]:
    topo = row["topo"]; cells = []
    for task in ["fundamental","activity"]:
        c = row["cells"].get(task)
        if c is None:
            cells.append("--")
        else:
            s = f"{c['mean']:.3f} $\\pm$ {(c['ci_hi']-c['ci_lo'])/2:.3f}"
            if best[task]==topo:
                s = HL + r"\textbf{" + s + r"}"
            cells.append(s)
    L.append(f"  {topo} & {cells[0]} & {cells[1]} \\\\")
L += [r"\bottomrule\end{tabular}",
      r"\par\smallskip\footnotesize CI 由 2000 次 bootstrap 重采样估计。",
      r"\end{table}"]
tables.append("\n".join(L))

# ===== 表2 相关系数 =====
t2 = data["table2_correlation"]
L = [r"\begin{table}[htbp]\centering",
     r"\caption{通信质量各子指标与产出质量 $Y$ 的 Spearman 相关系数}",
     r"\label{tab:corr}",
     r"\begin{tabular}{lccccc}\toprule",
     r"指标 & 全局 & chain & star & graph & hybrid \\\midrule"]
HL2 = r"\cellcolor{blue!15}"
for row in t2:
    name = row["metric"]
    g = row["global"]
    # 全局列：显著则高亮
    if g:
        gs_inner = f"$\\rho{{=}}{g['rho']:+.2f}${star(g['p'])}"
        if g["p"] < 0.05:
            gs = HL2 + gs_inner
        else:
            gs = gs_inner
    else:
        gs = "--"
    cells = [gs]
    for topo in ["chain","star","graph","hybrid"]:
        c = row["per_topo"].get(topo)
        if c:
            s = fmt_rho(c["rho"], c["p"])
            if c["p"] < 0.05:
                s = HL2 + s
            cells.append(s)
        else:
            cells.append("--")
    L.append(f"  {name} & " + " & ".join(cells) + r" \\")
L += [r"\bottomrule\end{tabular}",
      r"\par\smallskip\footnotesize $^{*}p<0.05$\quad$^{**}p<0.01$\quad$^{***}p<0.001$。",
      r"\end{table}"]
tables.append("\n".join(L))

# ===== 表3 效应量 =====
t3 = data["table3_eta"]
def fmt_p(p):
    if p<0.001: return "$<0.001$"
    return f"${p:.3f}$"
L = [r"\begin{table}[htbp]\centering",
     r"\caption{各因子对产出质量 $Y$ 的效应量与拓扑差异检验}",
     r"\label{tab:eta}",
     r"\begin{tabular}{lccc}\toprule",
     r" & 全局 & 基本面分析 & 活动策划 \\\midrule",
     f"  $\\eta^2$（拓扑） & {t3['global']['拓扑']:.3f} & {t3['per_task']['fundamental']['拓扑']:.3f} & {t3['per_task']['activity']['拓扑']:.3f} \\\\",
     f"  $\\eta^2$（Agent数量 $N$） & {t3['global']['Agent数量N']:.3f} & {t3['per_task']['fundamental']['Agent数量N']:.3f} & {t3['per_task']['activity']['Agent数量N']:.3f} \\\\",
     f"  $\\eta^2$（任务类型） & \\textbf{{{t3['global']['任务类型']:.3f}}} & --- & --- \\\\\\midrule",
     f"  Kruskal-Wallis $H$ & --- & {t3['per_task']['fundamental']['KW_H']:.1f} & {t3['per_task']['activity']['KW_H']:.1f} \\\\",
     f"  $p$ 值 & --- & {fmt_p(t3['per_task']['fundamental']['KW_p'])} & {fmt_p(t3['per_task']['activity']['KW_p'])} \\\\",
     r"\bottomrule\end{tabular}",
     r"\par\smallskip\footnotesize $\eta^2$：方差解释比例（0.01小，0.06中，0.14大效应）。",
     r"\end{table}"]
tables.append("\n".join(L))

# ===== 表4 N消融（高亮每个任务的全局最优N）=====
t4 = data["table4_N_ablation"]
# 找每个任务的最高 Y 对应的 (topo, n)
best_N = {}
for task in ["fundamental","activity"]:
    best_val, best_key = -1, None
    for topo in ["chain","star","graph","hybrid"]:
        for n in [3,5,7,9]:
            c = t4.get(topo,{}).get(task,{}).get(str(n))
            if c and c["mean"] > best_val:
                best_val, best_key = c["mean"], (topo, task, n)
    best_N[task] = best_key
L = [r"\begin{table}[htbp]\centering",
     r"\caption{Agent 数量消融：各拓扑在不同 $N$ 下的产出质量 $Y$}",
     r"\label{tab:N_ablation}",
     r"\begin{tabular}{lcccccccc}\toprule",
     r" & \multicolumn{4}{c}{基本面分析} & \multicolumn{4}{c}{活动策划} \\",
     r"\cmidrule(lr){2-5}\cmidrule(lr){6-9}",
     r"拓扑 & $N$=3 & $N$=5 & $N$=7 & $N$=9 & $N$=3 & $N$=5 & $N$=7 & $N$=9 \\\midrule"]
HL = r"\cellcolor{blue!15}"
for topo in ["chain","star","graph","hybrid"]:
    cells = []
    for task in ["fundamental","activity"]:
        for n in [3,5,7,9]:
            c = t4.get(topo,{}).get(task,{}).get(str(n))
            if c:
                s = f"{c['mean']:.3f}"
                if best_N.get(task) == (topo, task, n):
                    s = HL + r"\textbf{" + s + r"}"
                cells.append(s)
            else:
                cells.append("--")
    L.append(f"  {topo} & " + " & ".join(cells) + r" \\")
L += [r"\bottomrule\end{tabular}\end{table}"]
tables.append("\n".join(L))

# ===== 表5 冲突 =====
t5 = data["table5_conflict"]
L = [r"\begin{table}[htbp]\centering",
     f"\\caption{{冲突频率与产出质量的关系（Graph 与 Hybrid 拓扑，$n={t5['n']}$）}}",
     r"\label{tab:conflict}",
     r"\begin{tabular}{lcc}\toprule",
     r"冲突频率区间 & $Y$ 均值 & 样本数 \\\midrule"]
HL5 = r"\cellcolor{blue!15}"
# 找 Y 最低档（冲突频率最高 → 产出最差，体现负相关）
min_y = min(b['mean_Y'] for b in t5["bins"])
for b in t5["bins"]:
    rng = b['range'].replace(',', ', ')
    y_str = f"{b['mean_Y']:.3f}"
    if abs(b['mean_Y'] - min_y) < 0.001:
        y_str = HL5 + y_str
    L.append(f"  {{{rng}}} & {y_str} & {b['n']} \\\\")
L += [r"\midrule",
      f"  Spearman $\\rho$ & \\multicolumn{{2}}{{c}}{{${t5['rho']:+.3f}${star(t5['p'])}}} \\\\",
      f"  $p$ 值 & \\multicolumn{{2}}{{c}}{{{fmt_p(t5['p'])}}} \\\\",
      r"\bottomrule\end{tabular}",
      r"\par\smallskip\footnotesize 冲突解决率均值为 0.957（强制收束机制设计所致）。",
      r"\end{table}"]
tables.append("\n".join(L))

doc = r"""\documentclass[11pt,a4paper]{article}
\usepackage[UTF8]{ctex}
\usepackage{xcolor}
\usepackage{colortbl}
\usepackage{booktabs}
\usepackage{amsmath}
\usepackage{geometry}
\geometry{left=2cm,right=2cm,top=2.5cm,bottom=2.5cm}
\usepackage{caption}
\captionsetup{font=small,labelfont=bf}
\setlength{\parindent}{0pt}
\title{多智能体协作实验：统计结果表}
\date{}
\begin{document}
\maketitle
""" + "\n\n".join(tables) + r"""
\end{document}
"""

(ROOT / "analysis" / "tables.tex").write_text(doc, encoding="utf-8")
print("tables.tex 已重新生成（修复 nan/希腊字母问题）")
