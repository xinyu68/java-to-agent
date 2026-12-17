def consume(events):
    pieces = []
    for kind, value in events:
        if kind == "delta":
            pieces.append(value)
        elif kind == "completed":
            if pieces and "".join(pieces) == value:
                return "完成", value
            return "校验失败", "".join(pieces)
        elif kind in {"failed", "incomplete", "error"}:
            return "失败", "".join(pieces)
    return "中断", "".join(pieces)


prefix = [("delta", "接口"), ("delta", "支持")]
for tail in [[("completed", "接口支持")], [], [("failed", "")],
             [("completed", "接口支持分页")]]:
    print(*consume(prefix + tail))
