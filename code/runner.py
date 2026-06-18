"""
runner.py — 实验执行器（真实实现）

整合：role_generator → topology/builder(autogen) → metrics → judge → PDF
一次 run 产出 5 件套：input.json / trace.jsonl / final_report.pdf / scores.json / manifest.json
"""
from __future__ import annotations
import argparse
import asyncio
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from models import Message, RunManifest, Scores
from role_generator import generate_roles
from topology.builder import build_and_run


def _root() -> Path:
    return Path(__file__).resolve().parent.parent


def _now():
    return datetime.now(timezone.utc).isoformat()


def load_instance(task: str, instance_id: str) -> dict:
    """从 data_prepared 读 instance。"""
    path = _root() / "data_prepared" / task / f"{instance_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"instance 不存在: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def instance_to_task_text(instance: dict, task: str) -> str:
    """把 instance 数据格式化成给 agent 的 task 文本。"""
    if task == "fundamental":
        lines = [f"公司：{instance.get('company_name', instance.get('ticker',''))}",
                 f"代码：{instance.get('ticker','')}",
                 f"行业：{instance.get('gics_sector','')} / {instance.get('gics_sub_industry','')}"]
        funds = instance.get("fundamentals", [])
        if funds:
            lines.append(f"\n【财务数据（共{len(funds)}年）】")
            for f in funds[:6]:  # 最多6年，省 token
                lines.append(f"  期间:{f.get('Period Ending','')} 营收:{f.get('Total Revenue','')} "
                             f"净利:{f.get('Net Income','')} EPS:{f.get('Earnings Per Share','')} "
                             f"总资产:{f.get('Total Assets','')} 总负债:{f.get('Total Liabilities','')}")
        prices = instance.get("prices", [])
        if prices:
            recent = prices[-30:]  # 最近30天
            lines.append(f"\n【近期股价（最近{len(recent)}天）】")
            closes = [p.get("close","") for p in recent[-5:]]
            lines.append(f"  最近5日收盘：{', '.join(closes)}")
        lines.append("\n请基于以上数据进行完整的公司基本面投资分析。")
        return "\n".join(lines)

    elif task == "activity":
        lines = [f"活动类型：{instance.get('event_type','')}",
                 f"委托方：{instance.get('client','')}",
                 f"规模：{instance.get('scale_people','')}人",
                 f"预算：{instance.get('budget_cny',''):,}元",
                 f"时长：{instance.get('duration_days','')}天",
                 f"地点偏好：{instance.get('location_pref','')}"]
        venues = instance.get("venue_options", [])
        if venues:
            lines.append(f"\n【候选场地（{len(venues)}个）】")
            for v in venues:
                lines.append(f"  {v.get('name','')}: 容量{v.get('capacity','')}人, "
                             f"租金{v.get('rental_cny',''):,}元, {v.get('feature','')}")
        cons = instance.get("constraints", [])
        if cons:
            lines.append(f"\n【硬约束】")
            for c in cons:
                lines.append(f"  - {c}")
        lines.append("\n请基于以上需求设计完整的活动策划方案。")
        return "\n".join(lines)

    return json.dumps(instance, ensure_ascii=False, indent=2)


def _fix_latex(src: str) -> str:
    """
    修复 LLM 输出 LaTeX 常见的未转义问题。
    策略：逐行处理，保护以 \\ 开头的命令行和表格行，只修复正文中的裸特殊字符。
    """
    import re as _re
    lines = src.split("\n")
    fixed = []
    in_table = False
    in_math = False
    for line in lines:
        stripped = line.strip()
        # 跳过命令行（\documentclass, \usepackage, \begin, \end 等）
        if stripped.startswith("\\") and not stripped.startswith("\\$"):
            # 检测表格/数学环境进出
            if "\\begin{tabular}" in line or "\\begin{table}" in line:
                in_table = True
            if "\\end{tabular}" in line or "\\end{table}" in line:
                in_table = False
            if "$" in line and line.count("$") % 2 == 1:
                in_math = not in_math
            fixed.append(line)
            continue

        if in_table or in_math:
            # 表格/数学环境里不转义（& 是列分隔符，_ 是下标）
            fixed.append(line)
            continue

        # 正文行：转义裸特殊字符，但不动已有的转义（\\% 等）
        # 先保护已转义的（临时占位）
        placeholders = {}
        def _stash(m):
            key = f"@@P{len(placeholders)}@@"
            placeholders[key] = m.group(0)
            return key
        line = _re.sub(r"\\[%_&$#{}]", _stash, line)

        # 转义裸特殊字符
        line = line.replace("&", r"\&").replace("%", r"\%")
        line = line.replace("#", r"\#").replace("$", r"\$")
        # _ 只在非命令上下文转义（避免破坏 _{} 参数）
        # 简单规则：前面不是字母/反斜杠的 _ 转义
        line = _re.sub(r"(?<![a-zA-Z\\])_", r"\\_", line)

        # 恢复占位
        for key, val in placeholders.items():
            line = line.replace(key, val)

        fixed.append(line)
    return "\n".join(fixed)


def write_pdf(report_text: str, out_path: Path, meta: dict):
    """
    从 agent 输出提取 LaTeX 源码，用 xelatex 编译成 PDF。
    agent 被要求输出完整 LaTeX 文档（ctexart）。若输出不含 \\documentclass，
    则包装一层基础模板。
    """
    import re as _re
    import subprocess
    import tempfile
    import shutil

    latex_src = report_text.strip()

    # 如果 agent 没输出完整文档，包装一层
    if "\\documentclass" not in latex_src:
        title = meta.get("title", "分析报告")
        latex_src = (
            "\\documentclass[12pt,a4paper]{ctexart}\n"
            "\\usepackage{geometry}\n"
            "\\geometry{top=2.5cm,bottom=2.5cm,left=2.5cm,right=2.5cm}\n"
            "\\usepackage{booktabs}\n"
            "\\usepackage{enumitem}\n"
            f"\\title{{{title}}}\n"
            "\\date{}\n"
            "\\begin{document}\n"
            "\\maketitle\n"
            + latex_src +
            "\n\\end{document}\n"
        )

    # 修复常见的 LaTeX 未转义问题（LLM 常犯的错误）
    latex_src = _fix_latex(latex_src)

    # 写 .tex 到临时目录，xelatex 编译
    tmpdir = Path(tempfile.mkdtemp(prefix="latex_"))
    tex_path = tmpdir / "report.tex"
    tex_path.write_text(latex_src, encoding="utf-8")

    try:
        # xelatex 编译（两遍，处理交叉引用）
        for _ in range(2):
            r = subprocess.run(
                ["xelatex", "-interaction=nonstopmode",
                 "-output-directory", str(tmpdir), str(tex_path)],
                capture_output=True, text=True, timeout=120,
                encoding="utf-8", errors="replace")
            if r.returncode != 0:
                # 编译失败，记录错误但继续（留 .tex 供调试）
                err_log = (tmpdir / "report.log")
                err_msg = err_log.read_text(encoding="utf-8",
                                            errors="replace")[-2000:] if err_log.exists() else r.stdout[-2000:]
                # 尝试提取关键错误
                for line in err_msg.split("\n"):
                    if line.startswith("!"):
                        print(f"  [LaTeX错误] {line.strip()}")
                break

        pdf_gen = tmpdir / "report.pdf"
        if pdf_gen.exists():
            shutil.copy(str(pdf_gen), str(out_path))
        else:
            # 编译失败，退回 reportlab 兜底
            print("  [警告] xelatex编译失败，退回reportlab兜底")
            _write_pdf_reportlab(report_text, out_path, meta)
    finally:
        # 保留 .tex 供调试，清理辅助文件
        for ext in [".aux", ".log", ".out", ".toc"]:
            f = tmpdir / f"report{ext}"
            if f.exists():
                f.unlink()
        # 不删 tmpdir（保留 .tex 供调试），但很小的开销


def extract_pdf_text(pdf_path: Path) -> str:
    """从 PDF 提取纯文本（Judge 评价成品内容，非 LaTeX 源码）。"""
    try:
        import pdfplumber
        texts = []
        with pdfplumber.open(str(pdf_path)) as pdf:
            for page in pdf.pages:
                t = page.extract_text() or ""
                texts.append(t)
        return "\n".join(texts)
    except Exception as e:
        print(f"  [警告] PDF文本提取失败: {e}")
        return ""


def _write_pdf_reportlab(report_text: str, out_path: Path, meta: dict):
    """reportlab 兜底（xelatex 编译失败时用）。"""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.lib.enums import TA_CENTER
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    import os

    font_paths = [("C:/Windows/Fonts/msyh.ttc", "MSYH"),
                  ("C:/Windows/Fonts/simsun.ttc", "SimSun")]
    font_name = "Helvetica"
    for fp, fn in font_paths:
        if os.path.exists(fp):
            try:
                pdfmetrics.registerFont(TTFont(fn, fp))
                font_name = fn
                break
            except Exception:
                continue

    doc = SimpleDocTemplate(str(out_path), pagesize=A4,
                            topMargin=2*cm, bottomMargin=2*cm,
                            leftMargin=2*cm, rightMargin=2*cm)
    styles = getSampleStyleSheet()
    ts = ParagraphStyle("T", parent=styles["Title"], fontName=font_name,
                        fontSize=18, alignment=TA_CENTER, spaceAfter=16)
    bs = ParagraphStyle("B", parent=styles["Normal"], fontName=font_name,
                        fontSize=11, leading=18)
    story = [Paragraph(meta.get("title", "报告"), ts), Spacer(1, 1*cm)]
    # 简单处理：去掉 LaTeX 命令，保留纯文本
    clean = re.sub(r"\\[a-zA-Z]+\{?", "", report_text)
    clean = clean.replace("{", "").replace("}", "")
    for para in clean.split("\n"):
        para = para.strip()
        if para:
            para = para.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            story.append(Paragraph(para, bs))
    doc.build(story)


def compute_metrics(messages: list[Message], task: str, topology: str,
                    instance_id: str, seed: str,
                    graph_term) -> Scores:
    """算 M 全部指标。"""
    from metrics.axis1_fidelity import compute_fidelity
    from metrics.axis2 import (redundancy, turn_balance, fact_consistency,
                               dimension_coverage, closure_rate)
    from metrics.conflict_metrics import conflict_summary
    from metrics.aggregate import comm_score

    # Single / 无消息
    if not messages or topology == "single":
        return Scores(task=task, instance_id=instance_id,
                      topology=topology, seed=seed,
                      comm_score_status="single_no_communication")

    fid = compute_fidelity(messages)
    rbar = redundancy(messages)
    hub = messages[-1].sender if topology in ("star", "hybrid") else None
    B = turn_balance(messages, exclude_hub=hub)
    psi = fact_consistency(messages)
    omega = dimension_coverage(messages, task)
    lam = closure_rate(messages)
    cs = comm_score(fid["phi_recv"], fid["phi_sys"], omega, psi, tau_psi=0.3)
    conf = conflict_summary(messages)
    n_rounds = graph_term["n_rounds"] if graph_term else None

    return Scores(
        task=task, instance_id=instance_id, topology=topology, seed=seed,
        phi_recv=fid["phi_recv"], phi_sys=fid["phi_sys"],
        redundancy_gain=fid["redundancy_gain"],
        redundancy_rbar=rbar, turn_balance_B=B,
        fact_consistency_psi=psi, dim_coverage_omega=omega, closure_lambda=lam,
        topology_specific={"conflict": conf},
        comm_score=cs["score"], comm_score_status=cs["status"],
        n_rounds=n_rounds,
    )


async def compute_Y(report_text: str, task: str) -> dict:
    """调 deepseek-v4-pro Judge 评 Y。采样1次（省时，v4-pro足够稳定）。"""
    from judge.llm_judge import score_report
    from backends.clients import call_judge
    try:
        result = score_report(report_text, task, call_judge, n_samples=1)
        return {"v4pro": result}
    except Exception as e:
        return {"v4pro": None, "error": str(e)[:200]}


async def run_once(task: str, instance_id: str, topology: str, seed: int,
                   stage: str = "A", n_agents: int = 7,
                   constraint_mode: str = "strict",
                   max_rounds: int = 20) -> dict:
    """跑一次完整实验。"""
    run_id = f"{instance_id}__{topology}__N{n_agents}__seed_{seed}"
    out_dir = _root() / "runs" / task / instance_id / topology / f"seed_{seed}" / f"n{n_agents}"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. 选角色
    roles = generate_roles(topology, task, n_agents)
    print(f"  角色: {[r['agent_id'] for r in roles]}")

    # 2. 读 instance + 格式化
    instance = load_instance(task, instance_id)
    task_text = instance_to_task_text(instance, task)

    # 3. 跑拓扑
    print(f"  运行拓扑 {topology}...")
    messages, graph_term = await build_and_run(
        topology, roles, task_text, run_id, max_rounds)
    print(f"  完成: {len(messages)} 条消息" +
          (f", graph_term={graph_term}" if graph_term else ""))

    # 4. 写 input.json + trace.jsonl
    (out_dir / "input.json").write_text(
        json.dumps(instance, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(out_dir / "trace.jsonl", "w", encoding="utf-8") as f:
        for m in messages:
            f.write(json.dumps(m.__dict__, ensure_ascii=False, default=str) + "\n")

    # 5. final_answer（最后一条 synthesis 消息）= LaTeX 源码
    final_latex = ""
    for m in reversed(messages):
        if m.phase in ("synthesis", "debate") or m.receiver == "report":
            final_latex = m.content
            break
    if not final_latex and messages:
        final_latex = messages[-1].content

    # 6. 算 M（M 评的是通信过程，不依赖 PDF）
    print(f"  计算 M 指标...")
    scores = compute_metrics(messages, task, topology, instance_id, str(seed), graph_term)

    # 7. 编译 PDF（xelatex，给人看的成品）
    print(f"  生成 PDF (xelatex)...")
    pdf_path = out_dir / "final_report.pdf"
    pdf_meta = {
        "title": f"{task} · {topology} · {instance_id}",
        "info": {"任务": task, "拓扑": topology, "实例": instance_id,
                 "种子": seed, "阶段": stage, "轮数": scores.n_rounds or "-"},
    }
    try:
        write_pdf(final_latex, pdf_path, pdf_meta)
    except Exception as e:
        print(f"  [警告] PDF生成失败: {e}")

    # 8. 存 LaTeX 源码（PDF是编译产物，源码单独留档）
    (out_dir / "report_source.tex").write_text(final_latex, encoding="utf-8")

    # 9. 算 Y（Judge 直接评 LaTeX 源码）
    print(f"  Judge 评分 (deepseek-v4-pro)...")
    scores.Y = await compute_Y(final_latex, task)
    scores.n_agents = n_agents  # 记录N值

    # 10. 写 scores.json
    scores_dict = scores.__dict__
    (out_dir / "scores.json").write_text(
        json.dumps(scores_dict, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8")

    # 11. 写 manifest.json
    manifest = RunManifest(
        run_id=run_id, task=task, instance_id=instance_id,
        topology=topology, seed=seed, stage=stage,
        config_refs={"models": "config/models.json",
                     "topology": f"config/topologies.yaml#{topology}"},
        n_messages=len(messages),
        generated_at=_now(),
        graph_termination=graph_term,
    )
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest.__dict__, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8")

    print(f"  ✓ {run_id} 完成")
    return scores_dict


def main():
    ap = argparse.ArgumentParser(description="多Agent协作实验执行器")
    ap.add_argument("--task", required=True, choices=["fundamental", "activity"])
    ap.add_argument("--topology", required=True,
                    choices=["single", "chain", "star", "graph", "hybrid"])
    ap.add_argument("--instance", required=True)
    ap.add_argument("--seed", type=int, default=301)
    ap.add_argument("--stage", default="A")
    ap.add_argument("--n-agents", type=int, default=7)
    ap.add_argument("--max-rounds", type=int, default=20)
    args = ap.parse_args()

    result = asyncio.run(run_once(
        args.task, args.instance, args.topology, args.seed,
        args.stage, args.n_agents, max_rounds=args.max_rounds))
    print("\n" + "=" * 50)
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
