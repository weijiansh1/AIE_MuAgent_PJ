"""
tasks/activity/prepare.py — 从 1000 条合成数据拆出单场景 instance

输入：data_raw/activity/activity_scenarios_1000.json
输出：data_prepared/activity/{instance_id}.json

每个场景一个文件，instance_id = scenario_id（act_0001~act_1000）。
"""
from __future__ import annotations
import json
from pathlib import Path


def prepare_all(raw_path: Path, out_dir: Path):
    """
    raw_path: data_raw/activity/activity_scenarios_1000.json
    out_dir: data_prepared/activity/
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    data = json.loads(raw_path.read_text(encoding="utf-8"))

    for scenario in data["scenarios"]:
        instance_id = scenario["scenario_id"]  # act_0001 等
        # instance 内容 = scenario 本身（已是 self-contained）
        instance = {**scenario, "instance_id": instance_id}
        out_path = out_dir / f"{instance_id}.json"
        out_path.write_text(
            json.dumps(instance, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"写入 {len(data['scenarios'])} 个 instance 到 {out_dir}")


if __name__ == "__main__":
    # 根目录 = code/ 的上一级（experiment_formal/）
    root = Path(__file__).resolve().parents[3]
    raw = root / "data_raw" / "activity" / "activity_scenarios_1000.json"
    out = root / "data_prepared" / "activity"
    prepare_all(raw, out)
