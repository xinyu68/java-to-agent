from datetime import date

cut = date(2026, 7, 1)
rows = [
    ("A1", "alice", date(2025, 1, 1), cut),
    ("V2", "alice", cut, None),
    ("B1", "bob", date(2025, 1, 1), None),
]


def active(user, day):
    return [key for key, owner, start, end in rows
            if owner == user and start <= day and (end is None or day < end)]


print(active("alice", date(2026, 6, 30)))
print(active("alice", cut))
print(active("bob", cut))
