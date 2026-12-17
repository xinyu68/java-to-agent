import json
import math


def as_vector(values, dim):
    if len(values) != dim or not all(math.isfinite(v) for v in values):
        raise ValueError("无效向量")
    if not any(values):
        raise ValueError("余弦检索不能使用零向量")
    return json.dumps(values, allow_nan=False)


params = ("alice", as_vector([1.0, 0.0], 2), 2)
print(params)
