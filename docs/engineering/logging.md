# 日志与异常现场

文档导入结束，控制台只留下一行 `failed`。到底哪一批失败了？整批都失败，还是只有一个文件没通过？能不能继续处理下一份？只靠这一个词都看不出来。

日志的价值在于把**某次操作、它的输入标识和结果**联系起来。先看最短的一条。

## 记录上下文

Python 标准库 `logging` 自带日志功能。`logging.getLogger(__name__)` 取得一个以当前模块命名的日志记录器，后面可以通过它的 `info`、`warning`、`error` 等方法记录不同级别的事件。

`logging.basicConfig` 用来在程序入口配置输出。`level` 是最低显示级别。`stream=sys.stdout` 让日志和 `print` 使用同一个输出流，便于按顺序阅读。`format` 是每条日志的外观，`%(levelname)s` 放级别，`%(message)s` 放业务消息。

```python
import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    stream=sys.stdout,
    format="%(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)

logger.debug("准备解析")
logger.info("批次=%s 文件=%s 解析成功", "A17", "a.md")
logger.error("批次=%s 文件=%s 缺少一级标题", "A17", "b.md")
```

```text
INFO 批次=A17 文件=a.md 解析成功
ERROR 批次=A17 文件=b.md 缺少一级标题
```

代码里有两种占位符。外层 `%(levelname)s` 由日志库从记录中取值，内层的两个 `%s` 则按顺序使用消息后面的两个参数。把模板和参数分开传，日志库可以在需要输出这条记录时再拼字符串。参数中如果有函数调用，Python 仍会先执行那个函数。

`debug` 那行没有出现，因为 `DEBUG` 低于入口设置的 `INFO`。下表按从低到高的顺序列出常用级别。

| 级别 | 导入场景中的例子 |
| --- | --- |
| `DEBUG` | 临时排查解析器走了哪个分支 |
| `INFO` | 一次导入完成，成功多少份 |
| `WARNING` | 暂时变慢，仍能继续处理 |
| `ERROR` | 当前文件解析失败 |
| `CRITICAL` | 关键故障，服务已无法继续处理 |

应用通常在入口配置一次日志。可复用模块只需要拿到自己的 `logger`。如果入口已经配置了处理器，再次调用 `basicConfig` 默认不会覆盖已有设置。本页每段代码都按独立脚本展示。

## 一份失败后，下一份还能成功吗

下面的解析规则很小。每份文档的首行必须以 `"# "` 开头，后面要有标题。`partition("\n")` 从第一个换行符处把文本拆成首行、分隔符和后续正文。用 `_` 接住当前不需要的部分。`removeprefix("# ")` 只在开头匹配时移除标记。

```python
for text in ("# 日志\n正文", "无标题", "  # 标题", "#   "):
    first, _, body = text.partition("\n")
    title = first.removeprefix("# ").strip()
    print(repr(first), first.startswith("# "), repr(title))
```

```text
'# 日志' True '日志'
'无标题' False '无标题'
'  # 标题' False '# 标题'
'#   ' True ''
```

第一行满足两条规则。第二、三行都有文字，但标记没有出现在行首。最后一行标记正确，去掉空格却没有内容。解析器需要同时检查标记和清理后的标题。

接下来让程序处理一批文件。`try` 里只放可能因输入不合规而失败的解析操作。`except ValueError` 处理这类可预期的错误。`else` 仅在解析正常返回时执行，计数也放在这里。这样失败文件不会误用上一轮循环留下的标题。

### 异常日志为什么会多出一行

`logger.exception(...)` 用在 `except` 块里，按 `ERROR` 级别记录消息，同时带上当前异常。默认格式通常会追加 traceback，也就是从函数调用一路指向出错位置的异常堆栈。它可能包含本机路径、源代码和原始异常消息。

下面的完整程序将异常显示限制为异常类型。主线只需看 `parse`、`ingest` 和末尾的两次调用。中间的 `Brief` 负责让输出在不同电脑上保持一致。

- `StreamHandler(sys.stdout)` 决定发到哪里。`setFormatter(...)` 决定显示成什么样。
- `Brief` 继承 `logging.Formatter`，重写 `formatException`。日志库传来的 `info` 包含异常类型、异常对象和堆栈信息，`info[1]` 是异常对象。
- `type(info[1]).__name__` 只取类型名，如 `ValueError`。`%(name)s` 则是记录器名称，直接运行脚本时为 `__main__`。

<<< @/../examples/engineering/e07_entry.py [engineering/e07_entry.py]

```text
INFO __main__ 批次=A17 文件=a.md 标题长度=2
ERROR __main__ 批次=A17 文件=b.md 解析失败
ValueError
成功数 1
ERROR __main__ 批次=A18 文件=b.md 解析失败
ValueError
成功数 2
```

## 怎么读这次输出

**第一批 A17** 有两份输入。`a.md` 返回标题和正文元组，所以走 `else`，记录标题长度，成功数加一。`b.md` 缺少一级标题，走 `except`，错误行下面的 `ValueError` 属于同一条记录。异常已处理，函数仍能返回成功数。

**第二批 A18** 多了 `c.md`。`files | {"c.md": "# 配置"}` 生成一份包含三个文件的新字典。这一批开始前记录器的最低级别变成了 `WARNING`，两条 `INFO` 都被过滤，`ERROR` 仍然可见。成功数是 2。统计发生在业务分支里，所以不受日志显示级别影响。

真实项目的 `logger.exception` 如果没有使用这里的简化格式，通常能看到错误发生的文件和行号。排查时先按批次和文件标识找到一条失败记录，再沿堆栈找到自己的解析代码，最后看异常类型和说明。生产日志里应避免输出完整文档、授权头和令牌。只缩短异常显示也无法遮住手动拼进消息的敏感内容。

<a id="先练一次错误定位"></a>

### 文件明明有标题，为什么还会报错

第三个样本 `"  # 标题"` 很容易被误判。编辑器里能看见标题，解析器却要求标记紧贴行首。用 `repr` 查看前四个字符，两个前导空格就清楚了。

```python
text = "  # 标题"
print(repr(text[:4]))
print(text.startswith("# "))
print(text.lstrip().startswith("# "))
```

```text
'  # '
False
True
```

`lstrip()` 会去掉左侧空白，最后一行因此通过。但允许缩进会改变输入规则。故障原因已经明确，是否放宽规则要看文档规范。后面的 [用 PyCharm 定位导入故障](./debug) 还会介绍怎样在调试器里查看这样的局部变量。

## 两个请求同时导入，怎样保证日志不串号

一批文件共用的批次号可以像上面那样直接传参。Web 服务里，同一个请求可能经过多个函数，常用一个请求编号把所有相关日志串起来。如果每个请求都给同一个全局字符串赋值，请求 A 等待时请求 B 就可能把它覆盖，导致 A 继续执行时读到 B 的编号。

`contextvars` 是 Python 的标准库。`ContextVar` 可以让不同执行上下文为同一个变量保留各自的值。先看一个不需要并发的情况，外层请求又调用了一次内部导入。

- `get()` 读取当前值，还没有设置时使用 `default`。
- `set("inner")` 写入新值并返回一个令牌。这个令牌记录了怎样回到这次设置前的状态。
- `reset(token)` 用令牌恢复旧状态。把它写进 `finally`，正常返回和抛出异常时都会执行。

```python
from contextvars import ContextVar

request_id = ContextVar("request_id", default="-")


def import_one() -> None:
    token = request_id.set("inner")
    try:
        print("导入中", request_id.get())
        raise ValueError("缺少标题")
    finally:
        request_id.reset(token)


outer = request_id.set("outer")
try:
    import_one()
except ValueError:
    print("处理异常时", request_id.get())
finally:
    request_id.reset(outer)

print("结束后", request_id.get())
```

```text
导入中 inner
处理异常时 outer
结束后 -
```

内部调用虽然失败，控制权回到外层时编号已经恢复成 `outer`。如果只在内部写 `set("-")`，外层编号就丢了。恢复原值和统一清空有不同的结果。

### 最后一行是默认值，能证明清理成功吗

未必。假如父任务从来没有设置编号，而 A、B 是两个独立子任务，父任务最后读到 `-` 只能说明自己的编号没有变化。要看到内部调用是否真的恢复了原值，还要看**同一个任务**里，成功和失败返回后能否都读到 `outer`。

::: details 选读 · 并发导入时按请求编号查看 JSON 日志

这一段在 [协程与事件循环](./asyncio) 之后读也很合适。读输出只需了解几处新写法。

- `async def` 声明一个可以暂停的协程函数。`asyncio.run(main())` 启动它。`await asyncio.sleep(0)` 主动让出一次执行机会，模拟导入过程中等待其他操作。
- `asyncio.gather` 接收这里的两个协程，把它们安排成独立任务。创建任务时会复制当前上下文，之后 A、B 分别设置自己的编号。直接 `await index(...)` 则在当前任务里执行，能看出调用返回后有没有恢复编号。
- `JsonLine.format` 把一条日志记录 `record` 转成一行 JSON。`record.getMessage()` 取得业务消息。发生异常时 `record.exc_info` 含异常信息，示例只选取异常类型。
- `StringIO` 是内存里的文本缓冲区。日志在发出时同步格式化并写入缓冲区，最后 `splitlines()` 按行取出，`sorted` 排序后再显示。因此下面的 JSON 顺序便于比较，不代表并发请求的执行顺序。

<<< @/../examples/engineering/e07_ids.py [engineering/e07_ids.py]

```text
父任务 -
成功后 outer
失败后 outer
退出外层后 -
{"request_id": "nested-A", "level": "INFO", "event": "parsed"}
{"request_id": "nested-B", "level": "ERROR", "event": "parse_failed", "error": "ValueError"}
{"request_id": "req-A", "level": "INFO", "event": "parsed"}
{"request_id": "req-B", "level": "ERROR", "event": "parse_failed", "error": "ValueError"}
```

最后两条日志属于并发任务，`req-A` 只有成功事件，`req-B` 关联失败和异常类型。前两条 JSON 属于嵌套调用。回到上面的第二、三行，正常解析和解析失败之后都能看到 `outer`。如果把 `reset` 只放在成功分支，失败后就会残留 `nested-B`。

本例的格式化器在写日志的任务中同步读取编号。若将日志丢进队列，交给另一线程稍后格式化，那个线程可能看到自己的默认值。此时应在入队前就把编号存进日志记录。若确需记录堆栈，也应先决定哪些异常文本可以保留，再作为字段交给 JSON 编码器，这样换行会被转义。
:::

下一页 [Python 网络编程与 HTTP 通信基础](./network) 介绍请求怎样从调用方到达服务端。

参考资料 · [Python 3.12 日志教程](https://docs.python.org/zh-cn/3.12/howto/logging.html) · [日志 API](https://docs.python.org/zh-cn/3.12/library/logging.html) · [上下文变量与 asyncio](https://docs.python.org/zh-cn/3.12/library/contextvars.html)
