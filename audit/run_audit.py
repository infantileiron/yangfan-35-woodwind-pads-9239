#!/usr/bin/env python3
"""端到端复算：仓库确定性场景 -> 0.76 分流签发表 -> 约束抽检设计 -> 回单台账 ->
IPW 工位误判率 / 缺回单最好最坏界 -> 场景全量真相复核。

用法：python3 run_audit.py
所有产物写入 ./output/。输入台账为同目录 input_*.csv（审计执行记录）。
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "output"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(HERE))

import audit_core as ac  # noqa: E402

BACKEND = ac.BACKEND
sys.path.insert(0, str(BACKEND))


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def pct(x: float) -> str:
    return f"{100 * x:.2f}%"


def main() -> None:
    # 0) 仓库自带的权威工位映射（单一事实源）
    from src.business.work_orders import STATIONS as CANON_STATIONS
    assert ac.STATIONS == CANON_STATIONS, "工位表与 backend work_orders 不一致"
    station_order = [v[0] for v in CANON_STATIONS.values()]

    # 1) 复现签发分流（与 API worker 调用同一个 analyze）
    signing, metrics = ac.load_signing_table(0.76)
    design_rows, manifest = ac.build_design(signing)
    sig = {s["sample_id"]: s for s in signing}
    pi_of = {s["sample_id"]: float(s["pi"]) for s in signing}  # build_design 写回的全精度 pi

    # 2) 导出本次审计使用的数据版本并做 CSV 往返一致性校验
    from src.business.demo import demo_rows
    from src.business.profile import PROFILE
    from src.business.algorithm import analyze
    from src.utils.csv_data import render_csv, parse_csv, digest

    columns = PROFILE["columns"]
    keys = [c["key"] for c in columns]
    seed_rows = demo_rows()
    csv_text = render_csv(seed_rows, keys)
    dataset_path = OUT / PROFILE["seed_name"]
    dataset_path.write_text("\ufeff" + csv_text, encoding="utf-8")  # 与 API 导出一致带 BOM
    file_sha = hashlib.sha256(dataset_path.read_bytes()).hexdigest()
    data_checksum = digest(parse_csv(csv_text, columns))
    reparsed = parse_csv(csv_text, columns)
    rerun = analyze(reparsed, 0.76)
    canonical = [(r["sample_id"], r["decision"], r["suggested_cause"])
                 for r in analyze(seed_rows, 0.76)["rows"]]
    assert [(r["sample_id"], r["decision"], r["suggested_cause"]) for r in rerun["rows"]] == canonical
    roundtrip_ok = True

    # 3) 读取审计执行台账与场景真相表
    returns = read_csv(HERE / "input_teardown_returns.csv")
    events = read_csv(HERE / "input_audit_events.csv")
    truth_rows = read_csv(HERE / "input_ground_truth.csv")
    truth = {r["sample_id"]: r for r in truth_rows}

    ledger_by_id = {r["sample_id"]: r for r in returns}
    assert {m["sample_id"] for m in manifest} == set(ledger_by_id), "台账必须覆盖冻结清单且不得换孔"

    # 4) 逐孔核对：拆检结论 vs 签发时分因，权重 = 1/实际抽中机会 pi
    enriched = []
    for m in manifest:
        sid = m["sample_id"]
        led = ledger_by_id[sid]
        pi = pi_of[sid]
        w = 1.0 / pi
        status = led["return_status"]
        tc = (led["teardown_cause"] or "").strip()
        if status == "missing" or not tc:
            e = None
            e_text = "缺回单（未知）"
        else:
            e = int(tc != m["signed_cause"])  # 1=拆检结论与签发分因不一致（判错）
            e_text = "一致（判对）" if e == 0 else "不一致（判错）"
        enriched.append({
            "order_id": led["order_id"],
            "sample_id": sid,
            "instrument": m["instrument"],
            "station": m["station"],
            "shift_opened": led["shift_opened"],
            "signed_cause_at_signing": m["signed_cause"],
            "inclusion_pi": round(pi, 6),
            "inverse_weight_1_over_pi": round(w, 4),
            "return_status": status,
            "teardown_cause": tc,
            "received_at": led["received_at"],
            "is_late": led["is_late"],
            "attribution_shift": led["attribution_shift"],
            "error_indicator": "" if e is None else e,
            "weighted_error_contribution": "" if e is None else round(e * w, 4),
            "verdict": e_text,
        })
    write_csv(OUT / "teardown_returns_enriched.csv", enriched, list(enriched[0].keys()))

    # 5) 工位汇总：IPW 加权误判率 + 缺单最好/最坏界
    def bounds_for(holes: list[dict]) -> dict:
        """holes: enriched 行；按固定清单权重做 Hájek 加权率与 HT 错孔数界。"""
        listed_w = [float(h["inverse_weight_1_over_pi"]) for h in holes]
        den = sum(listed_w)
        known_num = sum(float(h["weighted_error_contribution"])
                       for h in holes if h["error_indicator"] != "")
        missing_w = sum(float(h["inverse_weight_1_over_pi"])
                        for h in holes if h["error_indicator"] == "")
        n_missing = sum(1 for h in holes if h["error_indicator"] == "")
        rate_best = known_num / den if den else None
        rate_worst = (known_num + missing_w) / den if den else None
        ht_best = known_num                      # Σ e/π（缺单按对）
        ht_worst = known_num + missing_w          # 缺单按错
        return {"den": den, "known_num": known_num, "missing_w": missing_w,
                "n_missing": n_missing, "rate_best": rate_best, "rate_worst": rate_worst,
                "ht_best": ht_best, "ht_worst": ht_worst}

    station_rows = []
    for station in station_order:
        frame = [s for s in signing if s["station"] == station]
        frame_ids = [s["sample_id"] for s in frame]
        holes = [h for h in enriched if h["station"] == station]
        listed_ids = [h["sample_id"] for h in holes]
        returned_ids = [h["sample_id"] for h in holes if h["error_indicator"] != ""]
        missing_ids = [h["sample_id"] for h in holes if h["error_indicator"] == ""]
        # 场景全量真相复核（仅用于报告交叉验证，不进入审计界计算）
        census_err = [sid for sid in frame_ids
                      if truth.get(sid, {}).get("signing_error") == "true"]
        row = {
            "station": station,
            "frame_signed_holes": len(frame),
            "frame_sample_ids": "|".join(frame_ids),
            "listed_sample_ids": "|".join(listed_ids) if listed_ids else "",
            "returned_ids": "|".join(returned_ids) if returned_ids else "",
            "missing_return_ids": "|".join(missing_ids) if missing_ids else "",
            "ipw_rate_point": "",
            "ipw_rate_best": "",
            "ipw_rate_worst": "",
            "ht_error_count_best": "",
            "ht_error_count_worst": "",
            "census_truth_errors": len(census_err),
            "census_truth_rate": pct(len(census_err) / len(frame)) if frame else "",
            "audit_status": "",
            "note": "",
        }
        if not holes:
            row["audit_status"] = "无样本"
            row["note"] = "本班冻结清单未抽中该工位任何已签孔；按规则不估计误判率"
        else:
            b = bounds_for(holes)
            row["ipw_rate_best"] = pct(b["rate_best"])
            row["ipw_rate_worst"] = pct(b["rate_worst"])
            row["ht_error_count_best"] = round(b["ht_best"], 3)
            row["ht_error_count_worst"] = round(b["ht_worst"], 3)
            if b["n_missing"] == 0:
                row["ipw_rate_point"] = pct(b["rate_best"])
                row["audit_status"] = "已核对"
                row["note"] = "全部抽中孔回单齐备，IPW 加权误判率（权重 1/π）"
            elif returned_ids:
                row["ipw_rate_point"] = ""
                row["audit_status"] = "部分回单·缺单界"
                row["note"] = f"缺回单 {','.join(missing_ids)}；最好=缺单均判对，最坏=缺单均判错；清单冻结不补抽"
            else:
                row["ipw_rate_point"] = ""
                row["audit_status"] = "已抽中·回单缺失"
                row["note"] = f"抽中 {','.join(listed_ids)} 但回单缺失；界 0%–100%"
        station_rows.append(row)
    write_csv(OUT / "station_rates.csv", station_rows, list(station_rows[0].keys()))

    # 6) 全工坊（本班 7 孔总体）汇总
    pooled = bounds_for(enriched)
    n_frame = len(signing)
    verified = [h for h in enriched if h["error_indicator"] != ""]
    verified_errors = sum(int(h["error_indicator"]) for h in verified)
    respondent_w = sum(float(h["inverse_weight_1_over_pi"]) for h in verified)
    respondent_num = sum(float(h["weighted_error_contribution"]) for h in verified)
    pooled_view = {
        "shift": ac.SHIFT,
        "cutoff": ac.AUDIT_FREEZE_AT,
        "constraints": {
            "max_inspect_per_shift": 6,
            "max_same_instrument_per_list": 1,
            "instruments_in_frame": sorted({s["instrument"] for s in signing}),
            "max_feasible_list_size": min(6, len({s["instrument"] for s in signing})),
            "actual_list_size": len(manifest),
            "binding_constraint": "同乐器≤1孔（本批仅2支乐器，6孔上限不构成约束）",
            "sampling_seed": ac.AUDIT_SEED,
            "uncertainty_tilt_K": ac.TILT_K,
            "every_hole_pi_positive": all(s["pi"] > 0 for s in signing),
            "list_frozen_after_issue": True,
            "no_replacement_on_retry": True,
            "late_records_attributed_to_opening_shift": True,
        },
        "model_metrics": metrics,
        "dataset": {
            "name": PROFILE["seed_name"],
            "rows": len(seed_rows),
            "file_sha256": file_sha,
            "canonical_rows_checksum_sha256": data_checksum,
            "csv_roundtrip_analyze_identical": roundtrip_ok,
        },
        "frame_signed_holes": n_frame,
        "list": [{k: m[k] for k in ("sample_id", "instrument", "station", "signed_cause", "pi", "draw_random")}
                 for m in manifest],
        "returns": [{k: h[k] for k in ("sample_id", "station", "signed_cause_at_signing",
                                      "inclusion_pi", "return_status", "teardown_cause",
                                      "is_late", "error_indicator", "verdict")} for h in enriched],
        "audit_estimate": {
            "verified_returns": len(verified),
            "verified_errors": verified_errors,
            "missing_returns": pooled["n_missing"],
            "ipw_weighted_rate_best": round(pooled["rate_best"], 6),
            "ipw_weighted_rate_worst": round(pooled["rate_worst"], 6),
            "ipw_weighted_rate_best_pct": pct(pooled["rate_best"]),
            "ipw_weighted_rate_worst_pct": pct(pooled["rate_worst"]),
            "respondent_only_ipw_rate_pct": pct(respondent_num / respondent_w) if respondent_w else None,
            "ht_error_count_best": round(pooled["ht_best"], 4),
            "ht_error_count_worst": round(pooled["ht_worst"], 4),
            "ht_frame_rate_best_pct": pct(pooled["ht_best"] / n_frame),
            "ht_frame_rate_worst_pct": pct(pooled["ht_worst"] / n_frame),
            "weight_denominator_fixed_list": round(pooled["den"], 4),
        },
        "census_truth_crosscheck": {
            "source": "input_ground_truth.csv（按 demo.py 固定种子生成语义重建）",
            "total_signing_errors": sum(1 for r in truth_rows if r["signing_error"] == "true"),
            "total_frame": n_frame,
            "census_error_rate_pct": pct(sum(1 for r in truth_rows if r["signing_error"] == "true") / n_frame),
            "error_holes": [r["sample_id"] for r in truth_rows if r["signing_error"] == "true"],
            "per_hole": truth_rows,
        },
        "station_rates": station_rows,
        "events": events,
    }
    (OUT / "audit_summary.json").write_text(
        json.dumps(pooled_view, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")

    # 7) 生成 markdown 表格片段供报告引用
    def md_table(rows: list[dict], cols: list[str], headers: list[str] | None = None) -> str:
        headers = headers or cols
        lines = ["| " + " | ".join(headers) + " |",
                 "|" + "|".join(["---"] * len(cols)) + "|"]
        for r in rows:
            lines.append("| " + " | ".join(str(r.get(c, "")) for c in cols) + " |")
        return "\n".join(lines)

    design_md = [{
        "孔号": d["sample_id"], "乐器": d["instrument"], "签发工位": d["station"],
        "签发分因": d["signed_cause"], "不确定度 U": d["U"], "权重 w": d["weight"],
        "实际抽中机会 π": d["pi_pct"],
    } for d in design_rows]
    manifest_md = [{
        "抽中孔": m["sample_id"], "乐器": m["instrument"], "工位": m["station"],
        "签发分因": m["signed_cause"], "π": f"{m['pi']*100:.2f}%", "抽签随机数": m["draw_random"],
    } for m in manifest]
    returns_md = [{
        "孔号": h["sample_id"], "工位": h["station"], "签发分因": h["signed_cause_at_signing"],
        "π": f"{h['inclusion_pi']*100:.2f}%", "权重1/π": h["inverse_weight_1_over_pi"],
        "回单状态": h["return_status"], "拆检结论": h["teardown_cause"] or "—",
        "晚到": {"true": "是（晚到）", "false": "否"}.get(str(h["is_late"]), "—"),
        "核对": h["verdict"],
    } for h in enriched]
    station_md = [{
        "工位": r["station"], "签发孔数": r["frame_signed_holes"], "抽中孔": r["listed_sample_ids"] or "—",
        "已回单": r["returned_ids"] or "—", "缺单": r["missing_return_ids"] or "—",
        "加权误判率(点)": r["ipw_rate_point"] or "—",
        "最好": r["ipw_rate_best"] or "—", "最坏": r["ipw_rate_worst"] or "—",
        "真相复核": f"{r['census_truth_errors']}/{r['frame_signed_holes']}（{r['census_truth_rate']}）",
        "状态": r["audit_status"],
    } for r in station_rows]
    truth_md = [{
        "孔号": r["sample_id"], "签发分因": r["signed_cause"], "拆检真相": r["scenario_true_cause"],
        "判错": "是" if r["signing_error"] == "true" else "否",
    } for r in truth_rows]
    tables_md = "\n\n".join([
        "## 抽样设计与每孔实际抽中机会\n" + md_table(design_md,
            ["孔号", "乐器", "签发工位", "签发分因", "不确定度 U", "权重 w", "实际抽中机会 π"]),
        "## 冻结抽检清单（种子 20261129）\n" + md_table(manifest_md,
            ["抽中孔", "乐器", "工位", "签发分因", "π", "抽签随机数"]),
        "## 回单核对与逆概率权重\n" + md_table(returns_md,
            ["孔号", "工位", "签发分因", "π", "权重1/π", "回单状态", "拆检结论", "晚到", "核对"]),
        "## 各工位误判率（IPW 校正 + 缺单界）\n" + md_table(station_md,
            ["工位", "签发孔数", "抽中孔", "已回单", "缺单", "加权误判率(点)", "最好", "最坏", "真相复核", "状态"]),
        "## 场景确定性真相复核（全量 7 孔）\n" + md_table(truth_md,
            ["孔号", "签发分因", "拆检真相", "判错"]),
    ])
    (OUT / "generated_tables.md").write_text(tables_md, encoding="utf-8")

    print("=== 数据版本 ===")
    print(PROFILE["seed_name"], "rows=", len(seed_rows))
    print("file_sha256=", file_sha)
    print("rows_checksum=", data_checksum, "roundtrip identical:", roundtrip_ok)
    print("\n=== 冻结清单 ===")
    for m in manifest:
        print(m["sample_id"], m["station"], m["signed_cause"], "pi=", round(m["pi"], 6), "r=", m["draw_random"])
    print("\n=== 回单核对 ===")
    for h in enriched:
        print(h["sample_id"], h["return_status"], h["teardown_cause"] or "?", "e=", h["error_indicator"],
              "w=", h["inverse_weight_1_over_pi"])
    print("\n=== 工位汇总 ===")
    for r in station_rows:
        print(f"{r['station']:<10} frame={r['frame_signed_holes']} listed={r['listed_sample_ids'] or '-':<8} "
              f"point={r['ipw_rate_point'] or '-':<7} best={r['ipw_rate_best'] or '-':<8} worst={r['ipw_rate_worst'] or '-':<8} "
              f"census={r['census_truth_rate']:<7} {r['audit_status']}")
    print("\n=== 全班审计估计 ===")
    ae = pooled_view["audit_estimate"]
    print(json.dumps(ae, ensure_ascii=False, indent=2))
    print("census errors:", pooled_view["census_truth_crosscheck"]["total_signing_errors"],
          pooled_view["census_truth_crosscheck"]["error_holes"])
    print("\n产物目录:", OUT)


if __name__ == "__main__":
    main()
