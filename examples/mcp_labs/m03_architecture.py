# 用 Python 函数模拟边界，专门观察 Host 放行和 Server 授权的先后。
def server(order_id):
    print("Server 收到", order_id)
    return {"A17": "empty", "D20": "sent", "T30": "timeout"}.get(order_id, "unavailable")


def client(order_id):
    print("Client 转发", order_id)
    return server(order_id)


def host(order_id, *, enabled):
    if not enabled:
        return "disabled"
    return client(order_id)


print("Host 得到", host("A17", enabled=False))
print("Host 得到", host("A17", enabled=True))
print("Host 得到", host("B01", enabled=True))
