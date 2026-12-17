from math import exp

scores = [0.0, 0.0, 2.0]
values = [1, 3, 10]
weights = [exp(s - max(scores)) for s in scores]
weights = [w / sum(weights) for w in weights]
print([round(w, 3) for w in weights])
print(round(sum(w * v for w, v in zip(weights, values)), 2))
