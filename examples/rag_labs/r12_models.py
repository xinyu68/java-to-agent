import numpy as np


def unit(rows, dim):
    x = np.asarray(rows, dtype=np.float32)
    if x.ndim != 2 or x.shape[1] != dim or not np.isfinite(x).all():
        raise ValueError("维度或数值异常")
    norms = np.linalg.norm(x, axis=1, keepdims=True)
    if (norms == 0).any():
        raise ValueError("存在零向量")
    return x / norms


x = unit([[3, 4], [0, 2]], 2)
print(x.shape)
print(np.round(x @ x.T, 2))
