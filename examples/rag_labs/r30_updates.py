# region cache
from hashlib import sha256


def key(text, model):
    return sha256((model + "\0" + text).encode()).hexdigest()


if __name__ == "__main__":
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
# endregion cache


# region tombstone
def apply(current, version, body):
    last_version, last_body = current
    if version == last_version and body != last_body:
        raise ValueError("同一版本出现不同内容")
    if version <= last_version:
        return current
    return version, body
# endregion tombstone
