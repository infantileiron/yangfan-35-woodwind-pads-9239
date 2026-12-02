from .measurements import feature_vector

RETEST = "重做气密台架"
MANUAL = "双工序人工复核"
NORMAL = "例行气密复测"
SEAT = "重做皮垫居中"
LEVEL = "复查音孔座平面"
MATERIAL = "检查皮垫回弹"
RETEST_DELTA = 4.0

ACTIONS = {
    "正常密封": NORMAL, "皮垫座偏心": SEAT, "音孔座不平": LEVEL, "皮垫材料失效": MATERIAL,
}


def decide(row, classes, scores, threshold):
    order = sorted(range(len(scores)), key=lambda index: (-scores[index], classes[index]))
    cause = str(classes[order[0]])
    probability = float(scores[order[0]])
    gap = probability - float(scores[order[1]])
    repeat_delta = abs(row["leak_idle_sccm"] - row["leak_repeat_sccm"])
    _, recovery, opposite_gap, _, flatness, rebound = feature_vector(row)
    check_conflict = (
        (cause == "正常密封" and (row["leak_idle_sccm"] > 7 or row["leak_repeat_sccm"] > 7))
        or (cause == "皮垫座偏心" and (opposite_gap < 22 or recovery < 5))
        or (cause == "音孔座不平" and flatness < 38)
        or (cause == "皮垫材料失效" and rebound >= 60)
    )
    if repeat_delta > RETEST_DELTA:
        action = RETEST
    elif probability < threshold or gap < 0.18 or check_conflict:
        action = MANUAL
    else:
        action = ACTIONS[cause]
    return {
        "sample_id": row["sample_id"],
        "instrument": row["instrument"],
        "tone_hole": row["tone_hole"],
        "suggested_cause": cause,
        "confidence": round(probability, 5),
        "cause_margin": round(gap, 5),
        "repeat_difference_sccm": round(repeat_delta, 3),
        "opposite_gap_um": round(opposite_gap, 3),
        "rim_flatness_um": flatness,
        "decision": action,
    }
