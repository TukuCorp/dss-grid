from pathlib import Path
from dss_grid.crosscheck import solve_pandapower
base = Path("ref/UDICO Hosting Capacity Analysis/opendss/22kVPowerNetwork/TuyHaStation3T")
for fdr in ["477","475"]:
    r = solve_pandapower(base/fdr/"Master.dss")
    print(f"=== {fdr}: converged={r.converged} max_abs_diff={r.max_abs_diff:.5f} ({r.max_abs_diff*100:.3f}%) ===")
    for b,(o,p,d) in sorted(r.comparison.items(), key=lambda kv:-kv[1][2])[:5]:
        print(f"   {b:18s} odss={o:.4f} pp={p:.4f} diff={d:.5f}")
