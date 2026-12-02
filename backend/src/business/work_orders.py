from collections import defaultdict

from .disposition import LEVEL, MANUAL, MATERIAL, NORMAL, RETEST, SEAT

STATIONS = {
    RETEST: ("气密台", 5), MANUAL: ("总检双工位", 12), NORMAL: ("复测台", 3),
    SEAT: ("皮垫座校准台", 14), LEVEL: ("音孔座量测台", 16), MATERIAL: ("皮垫更换台", 15),
}


def work_orders(rows, approved):
    approval = set(approved)
    ordered = sorted(rows, key=lambda row: (row["instrument"], row["tone_hole"], row["sample_id"]))
    by_action = defaultdict(list)
    for row in ordered:
        by_action[row["decision"]].append(row)
    stations = []
    for action, (station, minutes) in STATIONS.items():
        work = by_action[action]
        ready = [row["sample_id"] for row in work if row["sample_id"] in approval]
        stations.append({
            "station": station,
            "operation": action,
            "suggestions": [row["sample_id"] for row in work],
            "approved_jobs": ready,
            "approved_minutes": minutes * len(ready),
        })
    return {"rows": ordered, "stations": stations}
