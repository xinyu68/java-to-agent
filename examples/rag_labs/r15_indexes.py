exact = ["A1", "A3", "A5"]
for approx in [["A1", "A5", "A7"], ["A3", "A1", "A5"]]:
    overlap = set(exact).intersection(approx)
    print(f"{len(overlap)}/{len(exact)}", sorted(set(exact) - overlap))
