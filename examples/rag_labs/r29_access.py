rows = [("bob", "B1", 0.99), ("alice", "A1", 0.91), ("alice", "A2", 0.88)]
ranked = sorted(rows, key=lambda row: -row[2])
late = [key for owner, key, _ in ranked[:1] if owner == "alice"]
allowed = [r for r in rows if r[0] == "alice"]
early = [r[1] for r in sorted(allowed, key=lambda x: -x[2])[:1]]
print(late)
print(early)
