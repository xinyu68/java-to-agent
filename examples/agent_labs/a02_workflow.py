def run(paid, dynamic):
    history = ["查订单", "查支付"]
    if not dynamic or paid:
        history.append("查发放")
    return history, "检查发放" if paid else "未支付"


for dynamic in (False, True):
    print(run(False, dynamic))
