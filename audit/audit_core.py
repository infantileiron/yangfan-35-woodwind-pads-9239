"""桐哨工坊 漏气分因抽检审计 —— 核心计算（可复现）。

数据与分流结论全部来自仓库自带的确定性场景：
  backend/src/business/demo.py  (Random(352026) 生成 91 行)
  backend/src/business/algorithm.py analyze(rows, 0.76)
本模块只新增“抽检设计 / 清单冻结 / 回单台账 / 加权校正与缺单界”。

规则对应（用户任务书）：
  R1 每班拆检 <=6 个已签音孔；
  R2 同一支乐器在本班清单中至多拆 1 孔（按乐器分层，每层抽 1）；
  R3 不确定孔加大抽中权重，但每孔 pi>0；
  R4 清单发出即冻结：重试不重派、不换孔（样本为固定面板，缺回单走界，不补抽）；
  R5 晚到拆检记录归“开单那班”（按开单班归属，不按收到班）；
  R6 工位误判率 = 拆检结论核对签发时分因，再按实际抽中机会 pi 做逆概率加权；
  R7 缺回单给最好/最坏界；无样本工位标“无样本”。
"""
from __future__ import annotations
import csv, json, random
from dataclasses import dataclass, asdict
from pathlib import Path

BACKEND = Path("/workspace/backend")
OUT = Path("/workspace/audit/output")
OUT.mkdir(parents=True, exist_ok=True)

CAUSES = ("正常密封", "皮垫座偏心", "音孔座不平", "皮垫材料失效")
# 工位表与 backend/src/business/work_orders.py 完全一致
STATIONS = {
    "重做气密台架": ("气密台", 5),
    "双工序人工复核": ("总检双工位", 12),
    "例行气密复测": ("复测台", 3),
    "重做皮垫居中": ("皮垫座校准台", 14),
    "复查音孔座平面": ("音孔座量测台", 16),
    "检查皮垫回弹": ("皮垫更换台", 15),
}
SHIFT = "2026-11-29 早班（开单班）"
LIST_ISSUED_AT = "2026-11-29 14:00"
AUDIT_FREEZE_AT = "2026-12-02 09:00"
AUDIT_SEED = 20261129          # 以开单日作为抽检抽签种子（预先登记）
TILT_K = 3.0                   # 不确定权重 w = 1 + K*U，U∈[0,1]


def load_signing_table(parameter: float = 0.76):
    """运行仓库自身的演示生成器与分流算法，返回 7 个当班已签孔的签发记录。"""
    import sys
    sys.path.insert(0, str(BACKEND))
    from src.business.demo import demo_rows
    from src.business.algorithm import analyze
    rows = demo_rows()
    result = analyze(rows, parameter)
    raw = {r["sample_id"]: r for r in rows}
    signing = []
    for r in result["rows"]:
        if not r["sample_id"].startswith("TS-P"):
            continue
        station, minutes = STATIONS[r["decision"]]
        raw_row = raw[r["sample_id"]]
        signing.append({
            "sample_id": r["sample_id"],
            "instrument": r["instrument"],
            "tone_hole": r["tone_hole"],
            "shift": SHIFT,
            "signed_cause": r["suggested_cause"],          # 签发时的分因
            "confidence": r["confidence"],
            "cause_margin": r["cause_margin"],
            "repeat_diff": r["repeat_difference_sccm"],
            "opposite_gap": r["opposite_gap_um"],
            "rim": r["rim_flatness_um"],
            "decision": r["decision"],
            "station": station,
            "station_minutes": minutes,
            # 原始证据（不确定性评分用，全部为签发时可见信息）
            "leak_idle": raw_row["leak_idle_sccm"],
            "leak_repeat": raw_row["leak_repeat_sccm"],
            "leak_loaded": raw_row["leak_loaded_sccm"],
            "pad_rebound": raw_row["pad_rebound_pct"],
        })
    signing.sort(key=lambda x: x["sample_id"])
    return signing, result["metrics"]


def uncertainty_score(s: dict) -> tuple[float, dict]:
    """仅用签发时可见信息构造 U∈[0,1]：复核路由/复测失稳/物理证据矛盾/后验裕度。"""
    flags = {}
    flags["review_route"] = 1.0 if s["decision"] in ("双工序人工复核", "重做气密台架") else 0.0
    flags["repeat_instability"] = min(1.0, s["repeat_diff"] / 10.0)
    init = (s["leak_idle"] + s["leak_repeat"]) / 2
    recovery = init - s["leak_loaded"]
    c = s["signed_cause"]
    if c == "皮垫座偏心":
        gap_def = max(0.0, (22.0 - s["opposite_gap"]) / 22.0)
        rec_def = max(0.0, (5.0 - recovery) / 5.0)
        evidence = max(gap_def, rec_def)
    elif c == "音孔座不平":
        evidence = max(0.0, (38.0 - s["rim"]) / 38.0)
    elif c == "皮垫材料失效":
        evidence = min(1.0, max(0.0, (s["pad_rebound"] - 60.0) / 40.0))
    else:  # 正常密封
        evidence = max(0.0, (max(s["leak_idle"], s["leak_repeat"]) - 7.0) / 133.0)
    flags["evidence_conflict"] = min(1.0, evidence)
    flags["margin_softness"] = max(0.0, 1.0 - s["cause_margin"])
    u = max(flags.values())
    return round(u, 6), {k: round(v, 4) for k, v in flags.items()}, round(recovery, 3)


def build_design(signing: list[dict]):
    """分层（乐器）单孔 PPS 设计：每层抽 1（=该约束下班内最大可行清单，≤6 恒满足）。

    每个孔的实际抽中机会 pi = w_i / Σ_{同乐器} w_j （单层单次抽取的边缘包含概率）。
    """
    by_inst: dict[str, list[dict]] = {}
    for s in signing:
        u, parts, recovery = uncertainty_score(s)
        s["U"] = u
        s["U_parts"] = parts
        s["recovery"] = recovery
        s["weight"] = round(1.0 + TILT_K * u, 6)
        by_inst.setdefault(s["instrument"], []).append(s)
    design_rows = []
    rng = random.Random(AUDIT_SEED)
    manifest = []
    for inst in sorted(by_inst):
        group = sorted(by_inst[inst], key=lambda x: x["sample_id"])
        W = sum(g["weight"] for g in group)
        for g in group:
            g["pi"] = g["weight"] / W
            design_rows.append({
                "sample_id": g["sample_id"], "instrument": inst, "station": g["station"],
                "signed_cause": g["signed_cause"], "decision": g["decision"],
                "U": g["U"], "U_parts": json.dumps(g["U_parts"], ensure_ascii=False),
                "weight": g["weight"], "pi": round(g["pi"], 6),
                "pi_pct": f"{100*g['pi']:.2f}%",
            })
        # 冻结抽签：每层一次 PPS
        draws = []
        for g in group:
            draws.append((g, g["weight"] / W))
        r = rng.random()
        cum = 0.0
        chosen = draws[-1][0]
        for g, p in draws:
            cum += p
            if r <= cum + 1e-12:
                chosen = g
                break
        manifest.append({
            "sample_id": chosen["sample_id"], "instrument": inst,
            "station": chosen["station"], "signed_cause": chosen["signed_cause"],
            "pi": round(chosen["pi"], 6), "draw_random": round(r, 8),
            "list_issued_at": LIST_ISSUED_AT, "shift": SHIFT,
            "order_status": "已派单（清单冻结，重试不重派不换孔）",
        })
    return design_rows, manifest


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None):
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields = fields or list(rows[0].keys())
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


if __name__ == "__main__":
    signing, metrics = load_signing_table()
    design, manifest = build_design(signing)
    print("== metrics ==")
    for m in metrics:
        print(m)
    print("\n== design (pi) ==")
    for d in design:
        print(d["sample_id"], d["instrument"], d["station"], "U=", d["U"],
              "w=", d["weight"], "pi=", d["pi_pct"], d["U_parts"])
    print("\n== frozen manifest (seed", AUDIT_SEED, ") ==")
    for m in manifest:
        print(m)
    write_csv(OUT / "signing_table.csv", signing)
    write_csv(OUT / "sampling_design.csv", design)
    write_csv(OUT / "sampling_manifest.csv", manifest)
