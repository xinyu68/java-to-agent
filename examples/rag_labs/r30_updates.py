from hashlib import sha256


def key(text, model):
    return sha256((model + "\0" + text).encode()).hexdigest()


old = ["订单\n普通商品 15 分钟", "退款\n三个工作日"]
new = ["订单\n普通商品 30 分钟", "退款\n三个工作日"]
cache = {key(t, "m1") for t in old}
print([key(t, "m1") in cache for t in new])
print([key(t, "m2") in cache for t in new])
active = old
ready = False
if ready:
    active = new
print(active[0].splitlines()[-1])
