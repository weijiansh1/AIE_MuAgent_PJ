"""
tasks/fundamental/prepare.py — 从标普500原始数据切出单公司 instance

输入：data_raw/fundamental/标普500数据集/标普500数据集/{fundamentals,securities,prices-split-adjusted}.csv
输出：data_prepared/fundamental/{instance_id}.json

选定 15 家公司作为固定实例集，覆盖不同 GICS 行业。
固定 seed → 选哪些公司是确定的，可复现。

instance JSON 结构：
{
  "instance_id": "fundamental_0001",
  "ticker": "AAPL",
  "company_name": "Apple Inc",
  "gics_sector": "Information Technology",
  "gics_sub_industry": "Technology Hardware, Storage & Peripherals",
  "fundamentals": [ {年报记录}, ... ],   ← 多年财务
  "prices": [ {日线}, ... ]               ← 股价序列
}
"""
from __future__ import annotations
import json
import random
from pathlib import Path

# 从 fundamentals.csv 实际有数据的公司里，按 GICS 行业均衡选 15 家
# 固定 seed → 选哪些公司是确定的，可复现
SELECTION_SEED = 42
N_COMPANIES = 15


def _select_companies(securities: dict, fundamentals: dict, n: int, seed: int) -> list[str]:
    """
    从有完整财报(fundamentals 非空)的公司里，按 GICS 行业均衡选 n 家。
    固定 seed 保证可复现。
    """
    import collections, random
    rng = random.Random(seed)

    # 只选 fundamentals 非空 且 securities 有元信息的公司
    valid = [t for t in fundamentals
             if fundamentals[t] and t in securities]
    # 按行业分组
    by_sector = collections.defaultdict(list)
    for t in valid:
        sector = securities[t].get("GICS Sector", "Unknown")
        by_sector[sector].append(t)

    # 均衡选：每个行业按权重分配名额，行业内随机（固定seed）
    selected = []
    sectors = sorted(by_sector.keys())
    # 按行业公司数比例分配，但至少每行业1家（如果有的话）
    total_valid = sum(len(v) for v in by_sector.values())
    for sector in sectors:
        companies = sorted(by_sector[sector])
        rng.shuffle(companies)
        # 按比例分配，保证覆盖所有行业
        quota = max(1, round(n * len(companies) / total_valid))
        selected.extend(companies[:quota])

    # 如果超了，截断；如果不够，从剩余补
    if len(selected) > n:
        rng.shuffle(selected)
        selected = selected[:n]
    elif len(selected) < n:
        remaining = [t for t in valid if t not in selected]
        rng.shuffle(remaining)
        selected.extend(remaining[:n - len(selected)])

    return sorted(selected)


def prepare_all(raw_dir: Path, out_dir: Path):
    """
    从标普500原始数据切出 15 家公司的 instance（按行业均衡选，固定seed）。
    raw_dir: data_raw/fundamental/标普500数据集/标普500数据集/
    out_dir: data_prepared/fundamental/
    """
    import csv

    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. 读 securities.csv（公司元信息 + 行业）
    sec_path = raw_dir / "securities.csv"
    securities = {}
    with open(sec_path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            ticker = row["Ticker symbol"]
            securities[ticker] = row

    # 2. 读 fundamentals.csv（按 ticker 分组）
    fund_path = raw_dir / "fundamentals.csv"
    fundamentals = {}
    with open(fund_path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            ticker = row["Ticker Symbol"]
            fundamentals.setdefault(ticker, []).append(row)

    # 3. 按行业均衡选 15 家（只选有完整财报的）
    selected = _select_companies(securities, fundamentals, N_COMPANIES, SELECTION_SEED)

    # 4. 读 prices（只取选中的，省内存）
    prices_path = raw_dir / "prices-split-adjusted.csv"
    needed = set(selected)
    prices = {t: [] for t in needed}
    with open(prices_path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            t = row["symbol"]
            if t in needed:
                prices[t].append(row)

    # 5. 切出每家公司，写 instance
    for i, ticker in enumerate(selected):
        sec = securities[ticker]
        instance = {
            "instance_id": f"fundamental_{i+1:04d}",
            "ticker": ticker,
            "company_name": sec.get("Security", ticker),
            "gics_sector": sec.get("GICS Sector", ""),
            "gics_sub_industry": sec.get("GICS Sub Industry", ""),
            "headquarters": sec.get("Address of Headquarters", ""),
            "fundamentals": fundamentals.get(ticker, []),
            "prices": prices.get(ticker, []),
        }
        out_path = out_dir / f"{instance['instance_id']}.json"
        out_path.write_text(
            json.dumps(instance, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"写入 {out_path.name}: {instance['company_name']} "
              f"({instance['gics_sector']}, {len(instance['fundamentals'])}年报, "
              f"{len(instance['prices'])}价格)")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[3]
    raw = root / "data_raw" / "fundamental" / "标普500数据集" / "标普500数据集"
    out = root / "data_prepared" / "fundamental"
    prepare_all(raw, out)
