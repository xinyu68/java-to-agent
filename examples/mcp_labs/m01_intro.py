# 先约定不同调用者都能读懂的业务结果。本例只运行本地函数。
def query_delivery(order_id: str) -> dict[str, str]:
    rows = {"A17": "empty", "D20": "sent", "T30": "timeout"}
    return {"order_id": order_id, "status": rows.get(order_id, "unavailable")}


if __name__ == "__main__":
    for code in ("A17", "D20", "T30"):
        item = query_delivery(code)
        print(item["order_id"], item["status"])
