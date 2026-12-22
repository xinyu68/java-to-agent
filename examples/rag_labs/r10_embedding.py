import numpy as np

question = np.array([0.9, 0.1])
points = {"退款": [0.8, 0.2], "物流": [0.1, 0.9], "订单": [0.5, 0.5]}


def ranked(query, documents):
    pairs = [(name, float(np.linalg.norm(query - vector))) for name, vector in documents.items()]
    return sorted(pairs, key=lambda item: (item[1], item[0]))


if __name__ == "__main__":
    for topic, distance in ranked(question, points):
        print(topic, round(distance, 3))

    old = {**points, "退款": [0.9, 0.1]}
    q = np.array(old["物流"])
    changed = {name: value[::-1] for name, value in old.items()}
    for query, docs in [(q, old), (q, changed), (q[::-1], changed)]:
        print(ranked(query, docs)[0])
