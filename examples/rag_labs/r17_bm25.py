from math import log1p


def score(tf, length, b=0.75, k1=1.2):
    n, df, avg = 10, 1, 20
    idf = log1p((n - df + 0.5) / (df + 0.5))
    norm = 1 - b + b * length / avg
    return idf * tf * (k1 + 1) / (tf + k1 * norm)


for count, size in [(1, 20), (5, 20), (5, 100)]:
    print(f"{score(count, size):.3f}")
