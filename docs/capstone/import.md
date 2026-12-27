# 实现流水导入与数据清洗

上传文件后浏览器断线。重新点击导入，屏幕显示“新增 0 条，重复 4 条”。第一次到底成功了没有？如果文件里有一条金额被改过，还能直接跳过吗？

本章把重复投递、冲突和坏数据分开处理。下面是下载包中 `reconcile/sample.csv` 的完整内容，使用 UTF-8 编码。

```text [sample.csv]
order_id,side,tx_id,cents,occurred,visible
REC-101,account,TX-101,2400,10:00,10:00
REC-101,business,BZ-101,2400,10:01,10:19
REC-102,account,TX-102,5000,10:03,10:03
REC-102,business,BZ-102,4500,10:04,10:04
```

## 先让输入格式可验证

金额里有逗号时，直接拆字符串会怎样？这段只用 Python 标准库。

```python [read_one.py]
import csv
from io import StringIO

raw = 'REC-101,account,TX-101,"2,400",10:00,10:00'
print(len(raw.split(",")))
fields = next(csv.reader(StringIO(raw, newline=""), strict=True))
print(len(fields), repr(fields[3]), fields[3].isascii() and fields[3].isdigit())
```

```text
7
6 '2,400' False
```

`split` 把千位分隔符也切开了。CSV 解析器能识别引号，仍会留下 `2,400` 这段文本。本项目要求整数分，不能猜测逗号的语义。请来源方确认单位并按约定重新导出。

| 字段 | 验收标准 |
|---|---|
| `order_id`、`tx_id` | 1 到 40 位，首位大写字母或数字，其余还可用下划线和短横线 |
| `side` | 只允许 `account` 或 `business` |
| `cents` | 1 到 10 位 ASCII 数字，数值从 1 到 1000000000 |
| `occurred`、`visible` | 同天的 `00:00` 到 `23:59`，可见时间不能早于发生时间 |

入口先解码 UTF-8，去掉文件开头可能存在的 BOM，再按固定顺序核对列名。额外的 `tenant` 列也会被拒绝，租户由服务端填入。下面的 `FIELDS` 就是示例首行拆出的六个字段，`_entry` 负责执行上表的检查，返回已将金额转为整数的元组。

<<< @/../examples/reconcile/ledger.py#parse [reconcile/ledger.py]

`reader.line_num` 是读取到的物理行号。引号里出现换行时，一条记录可能占多行，所以报错提示“第几行附近”。应用层最多读取 1 MiB 有效内容，解析器再限制每批 5000 条。二者分别控制文件体积和记录数。

## 同一个编号第二次出现怎么办

把 `tenant + tx_id` 作为本例的幂等键，先查询已经入库的六个字段。只看流水号不看内容，会吞掉最危险的一类错误。

| 原记录 | 这次收到 | 应做的操作 |
|---|---|---|
| 无 | TX-101，2400 分 | 写入 |
| TX-101，2400 分 | 所有字段相同 | 累计重复数 |
| TX-101，2400 分 | TX-101，变为 2500 分 | 报错并撤销整批写入 |
| TX-101，2400 分 | TX-103，同一订单同金额 | 保存新证据，交给匹配阶段 |

<<< @/../examples/reconcile/ledger.py#import [reconcile/ledger.py]

一批数据会依次经过四个位置。

1. 开事务之前完成格式校验。最后一行有错时，不占用写事务，也不写入前面的行。
2. `BEGIN IMMEDIATE` 在查旧记录之前申请 SQLite 写事务，防止两个导入者同时看见“还没有”。并发写入可能等待或因繁忙失败，调用方需要保留失败信息。
3. `record[2]` 是流水号。`old != record` 比较整条规范化记录。不要把它替换成只检查金额。
4. `with conn` 在异常离开代码块时回滚，正常离开时提交。外层 `closing` 负责关闭连接。异常必须传播到事务边界，不能在循环内部吞掉后继续提交。

类比 Spring 的事务方法，如果在方法内部捕获业务冲突，直接返回“导入失败”，已经执行的写操作仍有可能提交。验收时需要重新打开数据库检查，不能只看错误文案。

## 在临时数据库里重放

下面用配套的 `ledger` 读取包内样本。`ledger.__file__` 指向模块文件，`with_name` 取同一目录里的 CSV。数据库位于临时目录，不会写入工作台。

```python [retry_import.py]
from pathlib import Path
from tempfile import TemporaryDirectory
from reconcile import ledger

text = Path(ledger.__file__).with_name("sample.csv").read_text(encoding="utf-8")
with TemporaryDirectory() as folder:
    db = Path(folder) / "ledger.db"
    print(ledger.import_csv(db, text))
    print(ledger.import_csv(db, text))
    print(len(ledger.rows(db, None, "10:05")))
```

```text
{'inserted': 4, 'duplicates': 0}
{'inserted': 0, 'duplicates': 4}
3
```

四条记录已经持久化，10:05 却只能看见三条。业务流水 BZ-101 要到 10:19 才可见，不能用历史查询的条数判断导入是否成功。

::: details 两个文件内容完全一样，文件名不同，可以各导一遍吗？
可以，第二次会计为重复。同样地，文件名保持不变也可能发生内容冲突。文件名适合定位批次，无法代替一条流水的业务身份。
:::

## 前一行是新的，后一行冲突，数据库会剩什么

本例先保存 TX-101 的 2400 分，再完整重放两次。最后一批先加入全新的 TX-103，后面跟着同一 TX-101 的另一个金额。两条都能通过单行格式检查，冲突出现在往数据库里写的阶段。

```python [rollback.py]
from pathlib import Path
from tempfile import TemporaryDirectory
from reconcile import ledger

head = ",".join(ledger.FIELDS) + "\n"
old = "REC-101,account,TX-101,2400,10:00,10:00"
new = "REC-103,account,TX-103,6000,10:03,10:03"
with TemporaryDirectory() as folder:
    db = Path(folder) / "ledger.db"
    for _ in range(3):
        print(ledger.import_csv(db, head + old))
    try:
        ledger.import_csv(db, head + new + "\n" + old.replace("2400", "2500"))
    except ValueError as exc:
        print(exc)
    print([(r["tx_id"], r["cents"]) for r in ledger.rows(db, None, "10:20")])
```

```text
{'inserted': 1, 'duplicates': 0}
{'inserted': 0, 'duplicates': 1}
{'inserted': 0, 'duplicates': 1}
流水号 TX-101 已有不同内容，整批回滚
[('TX-101', 2400)]
```

最后一行重新查询数据库。TX-103 没留下，TX-101 还是 2400。两个结果合在一起，才说明同号冲突没有覆盖旧数据，也没有让本批较早的写入单独提交。

延伸阅读 · [Python 的 CSV 模块](https://docs.python.org/zh-cn/3.12/library/csv.html) · [SQLite 事务模式](https://www.sqlite.org/lang_transaction.html) · [连接上下文管理器](https://docs.python.org/zh-cn/3.12/library/sqlite3.html#how-to-use-the-connection-context-manager)

**实现对账业务核心 · 06 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
