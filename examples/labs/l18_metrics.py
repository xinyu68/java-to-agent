from decimal import Decimal

rows = [(800, 0, 40), (1200, 500, 160)]
total = Decimal("0")
for incoming, cached, outgoing in rows:
    assert 0 <= cached <= incoming
    raw = incoming - cached
    fee = raw * Decimal("2") + cached * Decimal("0.5") + outgoing * Decimal("8")
    total += fee / 1_000_000

print("总用量", sum(i + o for i, _, o in rows))
print("示例费用", total)
