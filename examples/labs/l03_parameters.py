def available(history: int) -> int:
    return 4096 - 400 - 500 - history - 800 - 200


for used in [1200, 2000, 2600]:
    room = available(used)
    print(room, "可以放入" if room >= 900 else "需要压缩")
