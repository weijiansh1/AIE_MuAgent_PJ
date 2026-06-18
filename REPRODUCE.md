# 实验复现指南

## 1. 环境配置

### 系统要求
- Python 3.11+
- Windows / macOS / Linux

### 安装依赖
```cmd
cd experiment_formal
python -m venv .venv
.venv\Scripts\activate          :: Windows
:: source .venv/bin/activate    :: macOS/Linux
pip install -r requirements.txt
```

### 配置 API 密钥
在 `experiment_formal/` 下创建 `.env` 文件：
```
DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxxxxx
SILICONFLOW_API_KEY=sk-xxxxxxxxxxxx
```
- DEEPSEEK_API_KEY：被测模型（deepseek-v4-flash）+ 评分模型（deepseek-v4-pro）
- SILICONFLOW_API_KEY：BGE-M3 嵌入（用于 M 指标计算）

## 2. 代码入口

| 脚本 | 功能 | 命令 |
|------|------|------|
| `code/runner.py` | 运行全部 510 次实验 | `python code/runner.py` |
| `code/recompute_commscore_local.py` |  M 指标 | `python code/recompute_commscore_local.py` |
| `code/fig_final.py` | 生成可视化图 | `python code/fig_final.py` |
| `code/gen_tables_data.py` | 计算表格数据 | `python code/gen_tables_data.py` |



## 3. 一键复现脚本

```cmd
:: 1. 运行实验（约 12 小时，510 次）
python code/runner.py

:: 2.  M 指标
python code/recompute_commscore_local.py

:: 3. 生成图表
python code/fig_final.py

:: 4. 生成表格
python code/gen_tables_data.py
python code/gen_tables_tex.py
xelatex analysis/tables_final.tex

:: 5. 生成报告
xelatex analysis/report.tex
xelatex analysis/report.tex
```

## 4. 结果文件位置

| 文件 | 内容 |
|------|------|
| `runs/` | 510 次实验原始数据（trace.jsonl + scores.json + report） |
| `analysis/figures_pub/` | 8 张图 |
| `analysis/report.pdf` | 研究报告|
| `analysis/tables_data.json` | 表格计算结果 |

## 5. 目录结构

```
experiment_formal/
├── .env                         API 密钥配置
├── config/                      实验配置（矩阵、种子、模型）
├── data_prepared/               预处理后的任务数据
├── code/
│   ├── runner.py                ← 实验运行入口
│   ├── role_generator.py        角色与提示词生成
│   ├── topology/builder.py      5 种拓扑实现
│   ├── metrics/                 M/Y 指标计算
│   ├── fig_final.py             ← 出图入口
│   ├── gen_tables_data.py       ← 表格数据计算
│   ├── gen_tables_tex.py        ← 表格 LaTeX 生成
│   └── demo_for_screenshot.py   演示代码
├── runs/                        510 次实验数据
└── analysis/
    ├── figures_pub/             8 张图
    ├── report.pdf               研究报告
    └── tables_final.pdf         三线表
```

## 6. GitHub

待补充
