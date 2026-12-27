"""第十篇的第一条 HTTP 链路。只用本机课堂身份和合成订单。"""
import httpx


def read(client, key, order):
    reply = client.get(f"/delivery/{order}", headers={"Authorization": f"Bearer {key}"})
    if reply.status_code == 404:
        return "不可见"
    reply.raise_for_status()
    row = reply.json()
    if row["order_id"] != order or row["status"] not in {"sent", "empty", "timeout"}:
        raise ValueError("响应与发放契约不符")
    return row["status"]


def compare(address="http://127.0.0.1:8021"):
    cases = [("demo-a", "A17"), ("demo-a", "D20"), ("demo-a", "T30"),
             ("demo-b", "A17"), ("demo-a", "B01"), ("demo-b", "B01")]
    with httpx.Client(base_url=address, timeout=3, trust_env=False) as client:
        for key, order in cases:
            try:
                print(key, order, read(client, key, order))
            except httpx.ConnectError:
                print("连接未建立，本次没有发放证据")
                break


if __name__ == "__main__":
    compare()
