# 正则表达式、文本清洗与日期时间处理

旧系统留下一批文档历史记录。导入前要保留编号里的零、清理标题空白、按真实时间决定哪个版本更新。先看这四行。字段用竖线分隔，约定每条占一行，字段内不含竖线。带引号和换行的 CSV 仍要用[上一章的 CSV 解析器](./files)。

```text [历史导出样本]
 DOC-007 | 操作  指南	FAQ | 2026-03-01T00:30:00+08:00
DOC-008 | 索引 | 2026-02-29T10:00:00Z
DOC-009 | 事务 | 2026-03-01T11:00:00
DOC-010 | 新版 | 2026-03-01T01:00:00Z
```

第一条在东八区是 3 月 1 日，转成 UTC 却属于 2 月。第二条日期不存在，第三条无法确定时区。第四条应当正常入库。下面分开处理这几个问题。

## 从一段话提取，还是校验整个字段

```python
import re

pattern = re.compile(r"DOC-(?P<number>[0-9]{3})")
note = "见 DOC-007 和 DOC-010"
print(pattern.match(note))
print(pattern.search(note)["number"])
print(pattern.findall(note))
print(pattern.fullmatch("DOC-007x"))
```

```text
None
007
['007', '010']
None
```

- `match` 从开头尝试，遇到“见”就失败。`search` 会向后找首个符合条件的片段。实际检索可能没有命中，取组前需判断结果是否为 `None`。
- `[0-9]{3}` 限定三位 ASCII 数字。`(?P<number>...)` 给捕获组取名。`findall` 在只有一个捕获组时返回组内文本，增加捕获组会改变结果形状。
- 校验整列用 `fullmatch`。换成 `search` 就会从 `DOC-007x` 里捞出看似有效的编号，进而关联错误文档。这里保留 `"007"`，调用 `int` 会丢掉前导零。

## 只清理允许变化的字段

<<< @/../examples/basics/b12_clean_time.py#parse [basics/b12_clean_time.py]

`r"\s+"` 的 `r` 让 Python 字符串保留反斜杠。正则引擎再把 `\s` 解释为空白，`+` 表示连续一个或多个。`re.sub` 将每一段空白替换成一个空格，`strip` 去掉两端的空格。第一行标题得到 `操作 指南 FAQ`。纯空白标题会触发 `ValueError`。

如果先对整批输入运行 `re.sub(r"\s+", " ", text)`，记录间的换行也会消失。先分行，再分列，最后只清理标题。用于代码块或合同原文时，要保留原始内容，另存检索用副本。

## 把时间点与日历日期分开

`datetime.fromisoformat` 接受多种 ISO 形式，能检查真实日期。`Z` 表示 UTC，`+08:00` 表示当地钟表比 UTC 快八小时。不带偏移的值缺少确定时间点所需的信息。本例约定拒收这种数据。若接口要求严格的时间格式，还要单独验证格式，解析器本身也接受只有日期的输入。

```python
from datetime import UTC, datetime, timedelta

a = datetime.fromisoformat("2026-03-01T00:30:00+08:00")
b = datetime.fromisoformat("2026-02-28T16:30:00Z")
print(a == b, a.date(), a.astimezone(UTC).date())
print(a.replace(tzinfo=UTC) - b)
print((b + timedelta(minutes=15)).isoformat())
```

```text
True 2026-03-01 2026-02-28
8:00:00
2026-02-28T16:45:00+00:00
```

`astimezone` 保持同一时刻、换算钟表读数。`replace(tzinfo=UTC)` 保留钟表读数、改掉时区标签，给第一条数据平白增加八小时。统计业务日时先转换到约定时区，再取 `date()`。判断哪个版本更新时直接比较带时区的 `datetime`，混用无时区和带时区的值做大小比较会抛 `TypeError`。

假如另一批数据约定固定格式，可以成对使用 `strptime` 和 `strftime`。前者把字符串解析成对象，后者按格式输出字符串。

```python
from datetime import UTC, datetime

old = datetime.strptime("20260301 003000 +0800", "%Y%m%d %H%M%S %z")
print(old.astimezone(UTC).strftime("%Y-%m-%d %H:%M %z"))
```

```text
2026-02-28 16:30 +0000
```

`%m` 是月份，`%M` 是分钟。固定偏移只能说明这条记录相对于 UTC 的偏移。按有夏令时的地区规则排未来任务，还需要带区域名的 `zoneinfo.ZoneInfo` 和可用的时区数据库。

## 保留坏行的位置，继续导入

<<< @/../examples/basics/b12_clean_time.py#load [basics/b12_clean_time.py]

`enumerate` 从 1 编号后才跳过空行，所以出错的行号能对回原始文件。只捕获预期的 `ValueError`，日期解析失败仍可沿 `__cause__` 查看原因。示例为了演示汇总把两类结果存进列表。大文件应按行读取并分批写出，避免堆积所有结果。

在 PyCharm 右键运行 `basics/b12_clean_time.py`。文件末尾内置了页首样本，逐条打印成功记录，再打印失败行。

<<< @/../examples/basics/b12_clean_time.py#example [basics/b12_clean_time.py]

```text
007 操作 指南 FAQ 2026-02-28T16:30:00+00:00
010 新版 2026-03-01T01:00:00+00:00
[(2, '日期无效'), (3, '缺少时区')]
```

::: details 自测 · DOC-００７ 可以通过吗？两条时间字符串能直接按字典序比较吗？
全角数字不在 `[0-9]` 范围内。Python 默认 Unicode 模式的 `\d` 能匹配这类数字。不同偏移的字符串按字典序比较可能给出错误次序。页首东八区的第一条，实际早于 `2026-02-28T17:00:00Z`。
:::

## 自己动手

在 `history` 末尾另起一行，加入 `DOC-007 | 修订版 | 2026-02-28T17:00:00Z`。同一编号只保留较新的记录，时间相同保留先出现的版本。观察 `007` 的标题和错误列表。

::: details 展开参考解法与验收结果
把下面代码放在 `accepted, errors = import_history(history)` 后，与它保持相同缩进。

```python
latest = {}
for row in accepted:
    key = row["number"]
    previous = latest.get(key)
    if previous is None or (
        datetime.fromisoformat(row["utc"]) > datetime.fromisoformat(previous["utc"])
    ):
        latest[key] = row
print(len(latest), latest["007"]["title"], errors)
```

应得到 `2 修订版 [(2, '日期无效'), (3, '缺少时区')]`。把修订时间改成 `16:30:00Z` 后，标题应回到 `操作 指南 FAQ`。
:::

下一章用[推导式](./comprehensions)整理已经通过校验的记录。

延伸阅读 · [正则表达式](https://docs.python.org/zh-cn/3.12/library/re.html) · [日期与时间](https://docs.python.org/zh-cn/3.12/library/datetime.html)
