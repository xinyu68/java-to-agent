def rewrite(previous, current):
    names = ("普通商品", "预售商品")
    explicit = [name for name in names if name in current]
    if explicit or current != "那退款呢？":
        return current
    topics = [name for name in names if name in previous]
    if len(topics) != 1:
        return "请确认商品类型"
    return topics[0] + "的退款规则是什么？"


print(rewrite("预售商品多久到账？", "那退款呢？"))
print(rewrite("普通商品和预售商品对比", "那退款呢？"))
print(rewrite("预售商品多久到账？", "普通商品怎么退？"))
