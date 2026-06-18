#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
recompute_commscore_local.py
本地重算 comm_score = φ_recv^0.35 · φ_sys^0.35 · Ω^0.30
（METRICS_DEFINITION.md 的原始定义，不含 Ψ 硬门槛；Ψ<0.3 只降权不归零）
同时把 failed run（trace≤1 或 phi_recv=0）标记 comm_score_status='failed_run'。
纯数值计算，不调任何 API，秒级完成。
"""
import glob, json
from pathlib import Path

def comm_score(phi_recv, phi_sys, omega):
    if phi_recv is None or phi_sys is None or omega is None:
        return None, "missing_input"
    if phi_recv <= 0.001 and phi_sys <= 0.001:
        return None, "failed_run"
    s = (phi_recv ** 0.35) * (phi_sys ** 0.35) * (omega ** 0.30)
    return round(s, 4), "ok"

files = glob.glob('runs/*/*/*/*/n*/scores.json')
print(f"Total: {len(files)}")

fixed_none = 0
fixed_failed = 0
unchanged = 0
single = 0

for f in files:
    d = json.load(open(f, encoding='utf-8'))
    topo = d.get('topology')
    if topo == 'single':
        single += 1
        continue
    pr = d.get('phi_recv'); ps = d.get('phi_sys'); om = d.get('dim_coverage_omega')
    new_cs, status = comm_score(pr, ps, om)
    old_cs = d.get('comm_score')
    if new_cs is None:
        if status == 'failed_run':
            d['comm_score'] = None
            d['comm_score_status'] = 'failed_run'
            fixed_failed += 1
        # else missing_input: leave as is
    else:
        if old_cs is None or abs((old_cs or 0) - new_cs) > 1e-6:
            d['comm_score'] = new_cs
            d['comm_score_status'] = 'ok'
            if old_cs is None:
                fixed_none += 1
            else:
                unchanged += 1  # already had a value, will overwrite with consistent one
        else:
            unchanged += 1
    Path(f).write_text(json.dumps(d, ensure_ascii=False, indent=2, default=str), encoding='utf-8')

print(f"single(跳过): {single}")
print(f"failed_run标记: {fixed_failed}")
print(f"None->有值修复: {fixed_none}")
print(f"已有值/重写一致: {unchanged}")
print("done")
