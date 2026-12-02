from random import Random

from .bench import CAUSES

# idle leak, loaded leak, N/E/S/W light gaps, rim flatness, pad rebound.
BENCH_STATES = (
    (2.5, 1.1, 8, 7, 6, 7, 14, 86),
    (18, 7.5, 76, 38, 12, 36, 18, 83),
    (19, 15, 34, 33, 41, 34, 76, 81),
    (16, 12, 31, 32, 28, 31, 20, 43),
)

HOLES = ("上节主孔", "下节主孔", "旁键孔", "低音辅助孔")


def entry(code, instrument, hole, stage, cause, values, repeat=None):
    idle, loaded, north, east, south, west, rim, rebound = values
    return {
        "sample_id": code, "instrument": instrument, "tone_hole": hole, "split": stage,
        "confirmed_cause": cause, "leak_idle_sccm": round(idle, 3),
        "leak_repeat_sccm": round(idle if repeat is None else repeat, 3),
        "leak_loaded_sccm": round(loaded, 3),
        "gap_n_um": round(north, 3), "gap_e_um": round(east, 3),
        "gap_s_um": round(south, 3), "gap_w_um": round(west, 3),
        "rim_flatness_um": round(rim, 3), "pad_rebound_pct": round(rebound, 3),
    }


def demo_rows():
    rng = Random(352026)
    rows = []
    for bench in range(1, 22):
        stage = "拟合" if bench <= 15 else "留出"
        shared = rng.gauss(0, 0.65)
        for index, hole in enumerate(HOLES):
            cause = (index + bench) % len(CAUSES)
            deviations = (1.1, 0.85, 4.5, 4.5, 4.5, 4.5, 5.2, 3.5)
            perturbed = [max(0, mean + rng.gauss(0, deviation))
                         for mean, deviation in zip(BENCH_STATES[cause], deviations)]
            if stage == "留出" and bench in (18, 21) and cause == 1:
                # Ambiguous old repair: teardown confirmed an off-centre seat, while the rim was worn too.
                perturbed = [16.8, 11, 51, 36, 27, 38, 59, 80]
            perturbed[0] = max(0, perturbed[0] + shared)
            repeat = max(0, perturbed[0] + rng.gauss(0, 0.5))
            rows.append(entry(f"TS-H{bench:02}-{index + 1}", f"TS-H{bench:02}", hole, stage,
                              CAUSES[cause], perturbed, repeat=repeat))

    rows.extend(entry(f"TS-P{index + 1:02}", "TS-1129-A", hole, "待分流", None, state)
                for index, (hole, state) in enumerate(zip(HOLES, BENCH_STATES)))
    rows.extend([
        entry("TS-P05", "TS-1129-B", HOLES[0], "待分流", None, BENCH_STATES[1], repeat=27.0),
        entry("TS-P06", "TS-1129-B", HOLES[1], "待分流", None, (18, 14, 34, 32, 35, 34, 27, 80)),
        entry("TS-P07", "TS-1129-B", HOLES[2], "待分流", None, (20, 6, 70, 32, 11, 36, 17, 84)),
    ])
    return rows
