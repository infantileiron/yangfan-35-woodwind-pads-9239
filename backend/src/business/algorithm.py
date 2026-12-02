from .bench import CAUSES, prepare_bench
from .classifier import fit
from .disposition import MANUAL, RETEST, decide
from .measurements import feature_vector


def analyze(rows, parameter):
    fitting, holdout, candidates = prepare_bench(rows)
    model, balanced, recall = fit(fitting, holdout)
    probabilities = model.predict_proba([feature_vector(row) for row in candidates])
    output = sorted(
        (decide(row, model.classes_, scores, parameter) for row, scores in zip(candidates, probabilities)),
        key=lambda row: (row["decision"], -row["confidence"], row["sample_id"]),
    )
    pending = sum(row["decision"] in (MANUAL, RETEST) for row in output)
    return {
        "summary": f"完成 {len(output)} 个音孔的台架分流，其中 {pending} 个应先做复核。",
        "rows": output,
        "metrics": [
            {"label": "独立乐器留出平衡准确率", "value": round(balanced, 5)},
            *[{"label": f"{cause}留出召回率", "value": round(float(value), 5)}
              for cause, value in zip(CAUSES, recall)],
            {"label": "先复核的音孔数", "value": pending},
        ],
        "notes": [
            "使用训练样本拟合标准化参数和分类器。相同乐器上的音孔不参与跨组验证。",
            "模型仅给台架工序建议。重复测量失稳、概率模糊或实体测项不符时优先复核。",
            "复核员签发后才把建议计入维修台站的当班工时。",
        ],
    }
