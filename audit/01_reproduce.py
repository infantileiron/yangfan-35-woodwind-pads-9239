import sys, json
sys.path.insert(0, "/workspace/backend")
from src.business.demo import demo_rows
from src.business.algorithm import analyze

rows = demo_rows()
print("total rows:", len(rows))
from collections import Counter
print(Counter((r["split"]) for r in rows))
res = analyze(rows, 0.76)
print(json.dumps(res["metrics"], ensure_ascii=False, indent=1))
print(res["summary"])
for r in res["rows"]:
    if r["sample_id"].startswith("TS-P"):
        print(json.dumps(r, ensure_ascii=False))
