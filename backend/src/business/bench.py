from collections import Counter

CAUSES = ("正常密封", "皮垫座偏心", "音孔座不平", "皮垫材料失效")
STAGES = ("拟合", "留出", "待分流")


def prepare_bench(rows):
    sets = {stage: [] for stage in STAGES}
    instruments = {}
    holes = set()
    for row in sorted(rows, key=lambda row: row["sample_id"]):
        stage = row["split"]
        instrument = row["instrument"]
        if instruments.setdefault(instrument, stage) != stage:
            raise ValueError(f"乐器 {instrument} 不能同时用于两个数据阶段。")
        identity = (instrument, row["tone_hole"])
        if identity in holes:
            raise ValueError(f"乐器 {instrument} 的 {row['tone_hole']} 重复登记。")
        holes.add(identity)
        cause = row["confirmed_cause"]
        if stage == "待分流" and cause is not None:
            raise ValueError(f"待分流音孔 {row['sample_id']} 应留空拆检结论。")
        if stage != "待分流" and cause not in CAUSES:
            raise ValueError(f"历史音孔 {row['sample_id']} 缺少经拆检确认的原因。")
        sets[stage].append(row)

    for stage, limit in (("拟合", 8), ("留出", 3)):
        entries = sets[stage]
        counts = Counter(row["confirmed_cause"] for row in entries)
        if any(counts[cause] < limit for cause in CAUSES):
            raise ValueError(f"{stage}中四类拆检结果均须至少有 {limit} 个音孔。")
        if len({row["instrument"] for row in entries}) < 3:
            raise ValueError(f"{stage}至少需要 3 支独立乐器。")
    if not sets["待分流"]:
        raise ValueError("至少需要一条待分流音孔台架记录。")
    return tuple(sets[stage] for stage in STAGES)
