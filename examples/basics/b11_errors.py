class InvalidRow(ValueError):
    pass


def read_id(raw: str, line: int) -> int:
    try:
        value = int(raw)
    except ValueError as exc:
        raise InvalidRow(f"第 {line} 行不是整数") from exc
    if value < 1:
        raise InvalidRow(f"第 {line} 行必须为正数")
    return value


ids = []
for number, token in enumerate(["5", "x", "0", "8"], 1):
    try:
        doc_id = read_id(token, number)
    except InvalidRow as error:
        print(error)
    else:
        ids.append(doc_id)
print(ids)
