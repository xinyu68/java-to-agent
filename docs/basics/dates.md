# 日期、时区与历史记录

两条保存记录，一条写着 3 月 1 日凌晨 00:30，另一条写着 2 月 28 日下午 16:30。它们有可能是同一时刻吗？

有可能。假如第一条用东八区的钟表记录，第二条用协调世界时（UTC）记录，前一块钟表要快八个小时。把两条记录换到同一个时区，日期和时间就对上了。

## 先分清日期、时刻和时间差

Python 标准库 `datetime` 里有几个名字很相似。在 `from datetime import datetime` 中，前一个 `datetime` 是模块，后一个是里面的类。

| 名字 | 能表达什么 | 例子 |
|---|---|---|
| `date` | 日历上的某一天 | 2026 年 3 月 1 日 |
| `datetime` | 日期和钟表时间，可以带时区信息 | 当天 00:30，东八区 |
| `timedelta` | 一段时间 | 15 分钟、1 天 |
| `UTC` | 零时差的 UTC 时区对象 | 把各地保存的时间换到同一基准 |

先看只涉及日历的情况。`date(年, 月, 日)` 创建一个日期，加上 `timedelta(days=1)` 就能得到下一天。两个日期相减得到时间差，`.days` 可以取到相差的天数。

```python
from datetime import date, timedelta

start = date(2026, 2, 28)
end = start + timedelta(days=1)
print(start)
print(end)
print((end - start).days)
```

```text
2026-02-28
2026-03-01
1
```

2026 年 2 月只有 28 天，下一天直接进入 3 月。`date(2026, 2, 29)` 会抛出 `ValueError`。只检查字符串是否符合四位年、两位月、两位日，还发现不了这个错误。

## 从保存时间的字符串读出时区

接口里常见的 `2026-03-01T00:30:00+08:00` 可以拆成三段。

- `2026-03-01` 是日期。
- `T` 分开日期和时间，`00:30:00` 是当地钟表显示的时、分、秒。
- `+08:00` 表示当地钟表比 UTC 快八小时。末尾的 `Z` 表示 UTC。

`datetime.fromisoformat` 把这种 ISO 格式的字符串解析成对象。`isoformat()` 做反向转换，得到文字。`utcoffset()` 可以查看这个时间相对于 UTC 的偏移。

```python
from datetime import datetime

text = "2026-03-01T00:30:00+08:00"
moment = datetime.fromisoformat(text)
print(moment.date())
print(moment.hour, moment.minute)
print(moment.utcoffset())
print(moment.isoformat())
```

```text
2026-03-01
0 30
8:00:00
2026-03-01T00:30:00+08:00
```

`date()` 取这个对象当前时区的日历日期。`hour` 和 `minute` 是两个整数属性。`utcoffset()` 返回的八小时是一段时间，可以直接参与时间运算。

## 把时间点与日历日期分开

`astimezone(UTC)` 会换算钟表读数，保留同一个时刻。下面两条输入一个带 `+08:00`，另一个带 `Z`。

```python
from datetime import UTC, datetime

a = datetime.fromisoformat("2026-03-01T00:30:00+08:00")
b = datetime.fromisoformat("2026-02-28T16:30:00Z")
utc_time = a.astimezone(UTC)

print(a == b)
print(a.date())
print(utc_time.date())
print(utc_time.isoformat())
```

```text
True
2026-03-01
2026-02-28
2026-02-28T16:30:00+00:00
```

从 3 月 1 日凌晨 00:30 减去八小时，会跨过午夜，落到 2 月 28 日 16:30。按东八区统计文档的日新增量，这条记录归入 3 月 1 日。按 UTC 做日报，则归入 2 月 28 日。**先换到报表约定的时区，再取日期**。

### replace 和 astimezone 为什么相差八小时

`replace(tzinfo=UTC)` 会把时区属性换成 UTC，原来的钟表读数不变。下面用同一个输入对照两种方法。

```python
from datetime import UTC, datetime, timedelta

text = "2026-03-01T00:30:00+08:00"
a = datetime.fromisoformat(text)
converted = a.astimezone(UTC)
relabeled = a.replace(tzinfo=UTC)
print(converted.isoformat())
print(relabeled.isoformat())
print(relabeled - converted)
later = converted + timedelta(minutes=15)
print(later.isoformat())
```

```text
2026-02-28T16:30:00+00:00
2026-03-01T00:30:00+00:00
8:00:00
2026-02-28T16:45:00+00:00
```

第二行还是 00:30，已经被解释成了 UTC 的 00:30。直接改标记让记录晚了八个小时。最后一行才是真正给换算后的时刻加上 15 分钟。

### 没有偏移量时，为什么不直接用本机时区

```python
from datetime import datetime

a = datetime.fromisoformat("2026-03-01T00:30:00")
b = datetime.fromisoformat("2026-03-01T00:30:00Z")
print(a.utcoffset())
print(b.utcoffset())
try:
    print(a < b)
except TypeError:
    print("两个时间的时区信息不一致")
```

```text
None
0:00:00
两个时间的时区信息不一致
```

`None` 表示没有足够的信息确定偏移量。`0:00:00` 则表示明确知道偏移为零。对没有时区信息的时间直接调用 `astimezone`，Python 会假定它是本机当地时间。同一份文件换台机器处理就可能得到别的结果。

这批历史数据约定每条都必须带偏移，所以缺少时区的单独记录为错误。如果来源明确约定“所有未注明时间均为 UTC”，才有依据给原始读数补 UTC 标记。

::: details 旧系统的时间写成 20260301 003000 +0800
`strptime` 按指定格式把字符串解析成对象，`strftime` 按指定格式把对象输出成字符串。`%Y`、`%m`、`%d` 依次代表年、月、日，`%H`、`%M`、`%S` 代表时、分、秒，`%z` 代表偏移量。

```python
from datetime import UTC, datetime

text = "20260301 003000 +0800"
fmt = "%Y%m%d %H%M%S %z"
moment = datetime.strptime(text, fmt)
utc_time = moment.astimezone(UTC)
print(utc_time.strftime("%Y-%m-%d %H:%M %z"))
```

```text
2026-02-28 16:30 +0000
```

小写 `%m` 是月份，大写 `%M` 是分钟。`fromisoformat` 接受多种表示形式，甚至可以只给日期。若接口限定精确格式，还要检查格式约定。安排未来某地的固定钟点时，遇到夏令时需要考虑该地的规则，可用 `zoneinfo.ZoneInfo` 和对应的时区数据。
:::

## 保留坏行的位置，继续导入 {#history}

旧系统把每条记录保存在一行，三个字段用竖线隔开。这里假设字段内没有竖线。编号要保留前导零，标题要合并连续空白，保存时间统一换成 UTC。

```text [四条原始记录]
 DOC-007 | 操作  指南	FAQ | 2026-03-01T00:30:00+08:00
DOC-008 | 索引 | 2026-02-29T10:00:00Z
DOC-009 | 事务 | 2026-03-01T11:00:00
DOC-010 | 新版 | 2026-03-01T01:00:00Z
```

先只看日期。`enumerate(times, 1)` 给原始输入从 1 开始编号。`try` 只负责解析，在 `except` 里记录无效日期并跳过当前行。解析成功后，还需要确认结果带有时区。

```python
from datetime import UTC, datetime

times = [
    "2026-03-01T00:30:00+08:00",
    "2026-02-29T10:00:00Z",
    "2026-03-01T11:00:00",
    "2026-03-01T01:00:00Z",
]
for line, text in enumerate(times, 1):
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        print(line, "日期无效")
        continue
    if moment.utcoffset() is None:
        print(line, "缺少时区")
        continue
    print(line, moment.astimezone(UTC).isoformat())
```

```text
1 2026-02-28T16:30:00+00:00
2 日期无效
3 缺少时区
4 2026-03-01T01:00:00+00:00
```

第二条在解析时失败，第三条能解析但不符合导入约定。第四条仍然能正常处理，说明错误只影响了各自的那一轮循环。

### 连上编号和标题

完整版把处理过程分成两个函数。`clean_record` 检查一行，使用[上一页的正则](./clean-time)提取编号、清理标题，再处理时间。`import_history` 遍历整批记录，把通过的字典和出错的行分别放进两个列表。

| 行号 | 编号 | 标题 | 最终去向 |
|---|---|---|---|
| 1 | `"007"` | 操作 指南 FAQ | 保存 UTC 时间 2 月 28 日 16:30 |
| 2 | `"008"` | 索引 | 日期无效，进入错误列表 |
| 3 | `"009"` | 事务 | 缺少时区，进入错误列表 |
| 4 | `"010"` | 新版 | 保存 UTC 时间 3 月 1 日 01:00 |

::: details 完整导入代码和运行结果
文件开头用三个双引号围住的一句话是模块说明。以 `# region` 和 `# endregion` 开头的行是分段注释。实际处理逻辑从 `import re` 往下读。

定义里的 `-> dict[str, str]` 表示返回一个键和值都是字符串的字典。`tuple[list[dict], list[tuple[int, str]]]` 从外向里读，返回一个两项元组，第一项是记录列表，第二项是由“行号和原因”组成的列表。这些是[类型提示](./typing)。下方括号里相邻的几段字符串会自动拼接成一段，行尾 `\n` 保留记录之间的换行。

<<< @/../examples/basics/b12_clean_time.py [basics/b12_clean_time.py]

```text
007 操作 指南 FAQ 2026-02-28T16:30:00+00:00
010 新版 2026-03-01T01:00:00+00:00
[(2, '日期无效'), (3, '缺少时区')]
```

空行会在编号后跳过，所以错误位置仍然能对回原文。这里使用 [raise ... from ...](./errors) 保留原始日期异常。`rejected` 只保存行号和简短原因，需要完整异常链时要在捕获处记录。
:::

## 一个编号有多个版本时，哪条更新

`"007"` 新增了一条修订记录，保存时间为 2 月 28 日 17:00 UTC。表面看它的日期比 3 月 1 日更早，实际比原记录晚 30 分钟。直接比较两段原始文字就会选错。

下面的 `rows` 只放通过检查的记录，每项依次是编号、标题和带偏移的时间。`latest` 用编号作键。第一次出现就保存，后来的时刻小于或等于已存时刻时跳过，只有严格更新才替换。

<<< @/../examples/basics/b12_selection.py [basics/b12_selection.py]

```text
2
修订版
```

| 输入顺序 | 折算到 UTC | 结果 |
|---|---|---|
| 007 旧指南 | 16:30 | 首次保存 |
| 010 新版 | 次日 01:00 | 独立的另一个编号 |
| 007 修订版 | 17:00 | 比 16:30 晚，替换 |
| 007 同一时刻 | 17:00 | 已有相同时间，保留先到的“修订版” |

这里所有偏移都是固定偏移，已经能表示明确的时刻。两次保存时间相同时保留谁，是业务约定。这里的 `<=` 正好落实“同一时刻保留先到的一条”。

## CSV 里的时间和错误行号 {#csv-check}

[CSV 一章](./csv)遇到过一条标题占两行的记录。加入时间校验后，表头占第 1 行，第一条记录在第 2 行结束，第二条在第 4 行结束。最后一条时间写成了“待确认”，错误位置是第 5 行。

::: details 完整 CSV 导入代码与三个时间样本
`accepted = rejected = 0` 把两个计数都从 0 开始。`+= 1` 每次加一。`tuple[int, int]` 表示返回两个整数，依次是成功和失败的记录数。

<<< @/../examples/basics/b12_csv.py [basics/b12_csv.py]

```text
007 '用户,指南' 2026-03-01T02:00:00+00:00
008 '上篇\n下篇' 2026-03-01T03:00:00+00:00
检查结束行 5
(2, 1)
```

当最后一个时间为 `2026-03-01T10:00:00+08:00` 时，结果是 `(3, 0)`。去掉偏移后，仍会因缺少时区得到 `(2, 1)`。这里逐条处理，只有计数需要一直保留。
:::

处理错误时，普通循环能清楚地表示“记录原因，跳过这一条”。如果只想从合格记录里取出所有标题，下一章会把[普通循环与推导式](./comprehensions)放在一起比较。

延伸查阅 · [Python 3.12 日期与时间](https://docs.python.org/zh-cn/3.12/library/datetime.html) · [时区信息](https://docs.python.org/zh-cn/3.12/library/zoneinfo.html)
