import numpy as np

q = np.array([1.0, 0.0])
for d in [np.array([10, 0]), np.array([0.8, 0.6]), np.array([0, 1])]:
    dot = float(q @ d)
    cosine = dot / (np.linalg.norm(q) * np.linalg.norm(d))
    distance = np.linalg.norm(q - d)
    print(f"{dot:.1f} {cosine:.1f} {distance:.3f}")
