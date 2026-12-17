from collections import defaultdict


def rrf(*runs, constant=60):
    score = defaultdict(float)
    for run in runs:
        for rank, key in enumerate(dict.fromkeys(run), 1):
            score[key] += 1 / (constant + rank)
    return sorted(score.items(), key=lambda row: (-row[1], row[0]))


for name, value in rrf(["A6"], ["A10", "A6", "A8"]):
    print(name, f"{value:.5f}")
