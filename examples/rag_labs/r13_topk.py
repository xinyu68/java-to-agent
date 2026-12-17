import numpy as np

keys = ["A", "B", "C"]
matrix = np.array([[0.0, 1.0], [0.8, 0.6], [1.0, 0.0]])
query = np.array([1.0, 0.0])
scores = matrix @ query
order = np.argsort(-scores, kind="stable")
print(scores.tolist())
print([(keys[i], float(scores[i])) for i in order[:2]])
