import sys, json
sys.path.insert(0, "/workspace/backend")
import numpy as np
from src.business.demo import demo_rows
from src.business.bench import CAUSES, prepare_bench
from src.business.classifier import fit
from src.business.measurements import feature_vector

rows = demo_rows()
fitting, holdout, candidates = prepare_bench(rows)
model, ba, rec = fit(fitting, holdout)
print("classes:", list(model.classes_), "BA=", ba, "recall=", dict(zip(CAUSES, rec)))
print("\n== holdout errors ==")
for r in holdout:
    p = model.predict([feature_vector(r)])[0]
    if p != r["confirmed_cause"]:
        proba = model.predict_proba([feature_vector(r)])[0]
        print(r["sample_id"], r["instrument"], r["tone_hole"], "true=", r["confirmed_cause"],
              "pred=", p, "proba=", {c: round(float(v),4) for c,v in zip(model.classes_, proba)},
              "vals=", [r[k] for k in ("leak_idle_sccm","leak_repeat_sccm","leak_loaded_sccm","gap_n_um","gap_e_um","gap_s_um","gap_w_um","rim_flatness_um","pad_rebound_pct")])

print("\n== pending exact features + probs ==")
probs = model.predict_proba([feature_vector(r) for r in candidates])
for r, pr in zip(candidates, probs):
    fv = feature_vector(r)
    print(r["sample_id"], r["instrument"], r["tone_hole"],
          "FV[init,recovery,opp,avgLight,rim,reb]=", [round(x,3) for x in fv],
          "proba=", {c: round(float(v),5) for c,v in zip(model.classes_, pr)})
