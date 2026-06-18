# -*- coding: utf-8 -*-
# pyright: reportMissingImports=false, reportMissingModuleSource=false, reportUndefinedVariable=false, reportMissingParameterType=false, reportUnknownArgumentType=false, reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownParameterType=false, reportGeneralClassIssues=false, reportUnusedImport=false
"""
演示文件：Graph 拓扑多智能体协作全过程
用途：直接打开此文件截图，展示三部分内容：
  1. autogen 0.7 的 agent 定义代码
  2. role_generator 生成的真实 system message（提示词）
  3. 真实通信记录（challenge → confirm → synthesis）

代表 Run: fundamental_0001 / graph / N=7 / seed_301
任务：ADM 公司基本面投资分析
"""
# —— 占位定义（真实运行时由 .env 和 role_generator 注入，此处消除 IDE 报错）——
DEEPSEEK_API_KEY = "<api-key-from-env>"
PROMPTS = {"财务健康": "...", "估值水平": "...", "行业地位": "...",
            "成长性": "...", "管理层能力": "...", "宏观风险": "..."}
SYNTHESIS_PROMPT = "..."
all_analyses = ""
# type: ignore
# ============================================================
# 第一部分：autogen 0.7 的 Agent 定义
# ============================================================

import asyncio
from autogen_agentchat.agents import AssistantAgent
from autogen_ext.models.openai import OpenAIChatCompletionClient
from autogen_core import CancellationToken



# 1. 创建模型客户端（DeepSeek，OpenAI 兼容端点）
model_client = OpenAIChatCompletionClient(
    model="deepseek-v4-flash",
    base_url="https://api.deepseek.com",
    api_key=DEEPSEEK_API_KEY, 
    model_info={
        "function_calling": False,
        "json_output": False,
        "vision": False,
        "family": "unknown",
        "structured_output": False,
    },
)

# 2. 定义各角色的 agent（Graph 拓扑：N=7，6 维度专家 + 1 coordinator）
agent_1 = AssistantAgent(
    "agent_1", model_client=model_client, system_message=PROMPTS["财务健康"]
)
agent_2 = AssistantAgent(
    "agent_2", model_client=model_client, system_message=PROMPTS["估值水平"]
)
agent_3 = AssistantAgent(
    "agent_3", model_client=model_client, system_message=PROMPTS["行业地位"]
)
agent_4 = AssistantAgent(
    "agent_4", model_client=model_client, system_message=PROMPTS["成长性"]
)
coordinator = AssistantAgent(
    "coordinator", model_client=model_client, system_message=SYNTHESIS_PROMPT
)

# 3. Graph 拓扑工作流：独立工作 → 质疑-确认 → 综合


async def run_graph(task_data: str):
    # 阶段一：各专家独立完成自己维度的分析
    analysis_2 = await agent_2.run(task=task_data)   # 估值专家初稿
    analysis_4 = await agent_4.run(task=task_data)   # 成长性专家初稿

    # 阶段二：质疑-确认（Graph 的核心机制）
    # agent_4 发现 agent_2 的估值没考虑成长性下滑风险
    challenge = await agent_4.run(task=analysis_2.messages[-1].content)
    # agent_2 接受质疑，修正估值结论
    revised = await agent_2.run(task=challenge.messages[-1].content)

    # 阶段三：coordinator 综合所有（含修正后的）分析
    final_report = await coordinator.run(task=all_analyses)
    return final_report


# ============================================================
# 第二部分：真实 System Message（提示词）
# ============================================================

# —— agent_4 的提示词（成长性专家 / collaborator 角色）——
AGENT_4_SYSTEM_MESSAGE = """
你是公司基本面投资分析团队的专家，负责维度：成长性
你的专业领域：
  - 成长性：营收增速、利润趋势、研发投入、潜力
你的同事负责：财务健康、估值水平、行业地位、管理层能力、宏观风险

【你的任务】完成你负责维度的专业分析。

【协作规则 - 重要】你几乎一定需要同事的信息才能做出完整分析。
请在分析末尾标注至少一个请求：
  [REQUEST:同事维度名] 你需要什么具体信息
思考一下：你的分析，哪些地方需要别的维度的数据支撑？

【质疑规则】如果你认为某同事的数据/结论有误：
  [CHALLENGE:同事维度名] 你的质疑和依据
如果被同事有效反驳，标注 [CONFIRM]。
当所有分歧解决，标注 [APPROVED]。
""".strip()

# —— coordinator 的提示词（综合者 / synthesizer 角色）——
COORDINATOR_SYSTEM_MESSAGE = """
你是公司基本面投资分析团队的首席分析师，负责综合所有专家的结论。

【你的任务】综合各维度专家的分析，产出完整的公司基本面投资分析报告。
覆盖全部维度：财务健康、估值水平、行业地位、成长性、管理层能力、宏观风险。
处理维度间的关联和矛盾。

【输出要求】输出完整的 LaTeX 文档（ctexart），含标题、
\\section章节、tabular表格、itemize列表。
只输出 LaTeX 源码。
""".strip()


# ============================================================
# 第三部分：真实通信记录（trace.jsonl 回放）
# ============================================================

# —— 消息 1/3 · 协作阶段 · 质疑 ——
# agent_4（成长性专家）→ agent_2（估值水平专家）
MESSAGE_1_CHALLENGE = """
[CHALLENGE:估值水平]

成长性分析显示营收连续三年加速下滑（2013年 -0.83%，2014年 -9.58%，
2015年 -16.63%），利润波动剧烈（2014年异常增长 67.5% 后 2015年回落
-17.8%）。当前 PE（15.27 倍）基于 2015年 EPS 2.99 美元计算，但盈利
高度依赖一次性因素或成本优化，可持续性存疑。若营收继续下滑或利润
进一步恶化，PE 可能被动抬升，当前估值中枢可能偏高。建议结合成长性
趋势调整合理价格区间。
""".strip()

# —— 消息 2/3 · 协作阶段 · 确认 ——
# agent_2（估值水平专家）→ agent_4（成长性专家）
MESSAGE_2_CONFIRM = """
[CONFIRM] 接受质疑。你的分析指出营收持续下滑且利润依赖一次性因素，
这直接挑战了我基于历史 EPS 计算的 PE 合理性。我的初步结论未充分
反映盈利下行风险，需要修正。

【修正方案】放弃单纯依赖 2015年 EPS 和静态历史 PE 中枢（15倍）的
定价方法，改为基于盈利可持续性假设调整估值倍数：
  - 若成长性同事确认 2016年 EPS 可能降至 2.50–2.80 美元（保守情景），
    且行业平均 PE 因盈利下滑风险需折价至 13–14 倍，
    则合理股价区间为 32.5–39.2 美元（13×2.5=32.5, 14×2.8=39.2）。
  - 当前股价 45.65 美元对应 2016年预期 PE 高达 16.3–18.3 倍，
    明显高估约 15%–30%。

【最终调整结论】基于盈利恶化风险，当前估值偏高，
建议持有者减仓或等待更优买点。

[REQUEST:成长性] 请提供 2016年 EPS 预测（包括区间及概率），
以及营收是否已触底的判断依据。
""".strip()

# —— 消息 3/3 · 综合阶段 · 最终产出（节选）——
# coordinator → report
MESSAGE_3_SYNTHESIS = r"""
\documentclass[UTF8]{ctexart}
\usepackage{booktabs}
\usepackage{array}
\usepackage{geometry}
\geometry{a4paper, margin=1in}
\title{Archer-Daniels-Midland Co (ADM) 基本面投资分析报告}
\author{综合团队分析}
\date{\today}
\begin{document}
\maketitle

\section{概述}
Archer-Daniels-Midland Co (ADM) 是全球四大粮商之一，在农产品加工与
贸易领域拥有稳固的行业地位。然而 2012–2015 年间，公司面临营收持续
下滑（从 906 亿降至 677 亿美元，降幅 25%）、利润波动加剧、宏观逆风
等多重挑战。估值水平显示当前股价（45.65 美元）较合理区间
（32.5–39.2 美元）溢价 15–30%，安全边际不足。

\section{各维度分析}
\subsection{财务健康}
\subsection{估值水平}
\subsection{行业地位}
\subsection{成长性}
\subsection{管理层能力}
\subsection{宏观风险}

\section{投资建议}
基于盈利恶化风险，当前估值偏高，建议持有者减仓或等待更优买点。
\end{document}
""".strip()


# ============================================================
# 实验结果
# ============================================================
RESULT = {
    "run_id": "fundamental_0001__graph__N7__seed_301",
    "task": "公司基本面投资分析 (ADM)",
    "topology": "graph",
    "n_agents": 7,
    "Y_score": 0.667,               # 产出质量（5维加权）
    "conflict_freq": 0.50,          # 50% 维度发生质疑
    "resolve_rate": 1.00,           # 全部解决
    "n_challenges": 1,
    "key_finding": "agent_4 的质疑促使 agent_2 将合理股价"
                   "从 $45.65 修正至 $32.5–39.2",
}

if __name__ == "__main__":
    # 本文件主要用于阅读和截图展示，也可打印验证内容完整性
    print("=" * 70)
    print("Graph 拓扑协作演示 — fundamental_0001 / N7 / seed_301")
    print("=" * 70)
    print("\n[1] autogen 定义：见上方 import 与 AssistantAgent 部分")
    print("\n[2] 提示词：")
    print(AGENT_4_SYSTEM_MESSAGE[:200], "...\n")
    print("[3] 通信记录：3 条消息（challenge → confirm → synthesis）")
    print(f"\n[结果] Y = {RESULT['Y_score']}, "
          f"冲突频率 = {RESULT['conflict_freq']}, "
          f"解决率 = {RESULT['resolve_rate']}")
