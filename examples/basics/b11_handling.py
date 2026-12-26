# region catch
try:
    value = int("x")
    print("编号", value)
except ValueError:
    print("编号应为整数")
print("处理完成")
# endregion catch

# region types
for raw in ["x", None, "8"]:
    try:
        value = int(raw)
    except ValueError as error:
        print("格式错误", error)
    except TypeError:
        print("类型错误")
    else:
        print("编号", value)
# endregion types

# region cleanup
for raw in ["5", "x"]:
    try:
        value = int(raw)
    except ValueError:
        print("转换失败")
    else:
        print("编号", value)
    finally:
        print("本条结束")
# endregion cleanup

# region stop
ids = []
try:
    for raw in ["5", "x", "8"]:
        ids.append(int(raw))
except ValueError:
    print("遇到错误")
print(ids)
# endregion stop

# region skip
ids = []
for raw in ["5", "x", "8"]:
    try:
        value = int(raw)
    except ValueError:
        print("遇到错误")
    else:
        ids.append(value)
print(ids)
# endregion skip


# region positive
def check_id(value):
    if value < 1:
        raise ValueError("编号必须为正数")
    return value


for number in [0, 8]:
    try:
        doc_id = check_id(number)
    except ValueError as error:
        print(error)
    else:
        print("编号", doc_id)
# endregion positive


# region summary
class RowError(ValueError):
    def __init__(self, line, code):
        self.line = line
        self.code = code
        super().__init__(f"第 {line} 行，{code}")


def parse(raw, line):
    try:
        value = int(raw)
    except ValueError as cause:
        raise RowError(line, "BAD_ID") from cause
    if value < 1:
        raise RowError(line, "NOT_POSITIVE")
    return value


def collect(rows):
    ids = []
    counts = {}
    for line, raw in enumerate(rows, start=1):
        try:
            value = parse(raw, line)
        except RowError as error:
            code = error.code
            counts[code] = counts.get(code, 0) + 1
            cause = error.__cause__
            if cause is None:
                print(error, "无直接原因")
            else:
                print(error, type(cause).__name__)
        else:
            ids.append(value)
    print(ids)
    print(counts)
    print("失败总数", sum(counts.values()))


collect(["4", "-1", "x", "6"])
collect(["5", "x", "0", "8", "", " 9 "])
# endregion summary
