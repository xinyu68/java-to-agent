def delay(attempt, remaining, sent, retry_after=0.0):
    if sent or attempt >= 3:
        return None
    pause = max(retry_after, 0.25 * 2 ** (attempt - 1))
    if pause + 0.5 > remaining:
        return None
    return pause


for case in [(1, 3, False), (2, 3, False), (1, 1, False, 2),
             (1, 3, True), (3, 3, False)]:
    print(delay(*case))
