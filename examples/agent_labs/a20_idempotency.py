import sqlite3

with sqlite3.connect(":memory:") as db:
    db.execute("CREATE TABLE tickets(task TEXT PRIMARY KEY, note TEXT)")
    for note in ("首次审批", "重复审批"):
        cursor = db.execute(
            "INSERT INTO tickets VALUES (?, ?) ON CONFLICT(task) DO NOTHING",
            ("t1", note),
        )
        print("新增", cursor.rowcount)
    print(db.execute("SELECT * FROM tickets").fetchall())
db.close()
