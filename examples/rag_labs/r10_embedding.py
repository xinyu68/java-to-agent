import numpy as np

question = np.array([0.9, 0.1])
points = {"退款": [0.8, 0.2], "物流": [0.1, 0.9], "订单": [0.5, 0.5]}
for topic, vector in points.items():
    print(topic, round(float(np.linalg.norm(question - vector)), 3))
