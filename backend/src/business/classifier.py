import numpy as np
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.metrics import balanced_accuracy_score, recall_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .bench import CAUSES
from .measurements import feature_vector


def fit(fitting, holdout):
    classifier = make_pipeline(StandardScaler(), LinearDiscriminantAnalysis(solver="lsqr", shrinkage="auto"))
    classifier.fit([feature_vector(row) for row in fitting], [row["confirmed_cause"] for row in fitting])
    target = [row["confirmed_cause"] for row in holdout]
    predicted = classifier.predict([feature_vector(row) for row in holdout])
    balanced = float(balanced_accuracy_score(target, predicted))
    recalls = recall_score(target, predicted, average=None, labels=CAUSES, zero_division=0)
    if balanced < 0.66 or np.min(recalls) < 0.34:
        raise ValueError("独立整支乐器的留出表现不足以分派维修。请增加确认样本或检查量具。")
    return classifier, balanced, recalls
