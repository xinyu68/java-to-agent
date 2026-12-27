"""直接运行即可。两张合成订单都属于当前读者，列表由服务端提供。"""


# region target
def target(visible, selected):
    if selected is not None:
        if selected in visible:
            return selected, "可以查询"
        return None, "无法确认订单"
    if not visible:
        return None, "无法确认订单"
    if len(visible) > 1:
        return None, "请先选择订单"
    return visible[0], "可以查询"


if __name__ == "__main__":
    for choice in [None, "A17", "B01", "X99"]:
        print(target(["A17", "B01"], choice))
# endregion target
