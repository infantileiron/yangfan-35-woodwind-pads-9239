def feature_vector(row):
    fresh = row["leak_idle_sccm"]
    repeat = row["leak_repeat_sccm"]
    pressed = row["leak_loaded_sccm"]
    spokes = [row[key] for key in ("gap_n_um", "gap_e_um", "gap_s_um", "gap_w_um")]
    initial = (fresh + repeat) / 2
    return [
        initial,
        initial - pressed,
        (abs(spokes[0] - spokes[2]) + abs(spokes[1] - spokes[3])) / 2,
        sum(spokes) / 4,
        row["rim_flatness_um"],
        row["pad_rebound_pct"],
    ]
