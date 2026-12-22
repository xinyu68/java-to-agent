# 日志与异常现场

一次导入 500 份文档，用户说“第 17 份没进去”。能回答这句话的日志至少需要批次、来源、结果和原因。只打印 `failed` 很难把错误关联到某一次导入。

## 记录上下文

批次 A17 只有两份输入。`parse("# 日志")` 返回 `("日志", "")`，而 `parse("无标题")` 会因为缺少 `# ` 前缀抛出 `ValueError`。

::: details 查看本页用到的 parse 实现
<<< @/../examples/engineering/importer/parser.py [importer/parser.py]
:::

<<< @/../examples/engineering/e07_logging.py [engineering/e07_logging.py]

`getLogger(__name__)` 以模块名区分来源。由程序入口配置格式和级别，复用模块只获取 logger。`%s` 的占位符和参数分开传，让日志库按级别决定是否格式化。`logger.exception` 在异常处理块里自动附带 traceback。

## 怎么读这次输出

直接运行时，下面保留了两条业务日志、异常堆栈的末行和成功计数。日志和 `print` 走不同输出流，显示先后可能有差异。

```text
INFO __main__ 批次=A17 文件=a.md 标题=日志
ERROR __main__ 批次=A17 文件=b.md 解析失败
…
ValueError: 首行需要一级标题
1
```

第一份文档成功，INFO 行会显示标题。第二份缺少一级标题，ERROR 行给出批次和文件名，再看异常堆栈中的 `parser.py`。成功数仍然是 1，进程正常退出。PyCharm 可能将标准错误输出染成红色，应结合日志级别和进程退出码判断。

实际系统应避免记录完整文档、Authorization 或模型密钥。生产中可在入口生成 request ID，再传到检索和模型调用日志中。后面会在中间件里完成这一步。

## 先练一次错误定位

把 `b.md` 的正文改为 `"  # 标题"`。在调用 `parse` 前设条件断点 `name == "b.md"`，检查 `repr(text[:4])`。你会看到 `'  # '`，空格占了前两个位置。进入 `parse`，比较 `first.startswith("# ")` 与 `title`。即使 `title` 非空，标记位置仍不合法。这里的契约要求标记贴着行首，修样本还是放宽条件取决于输入规范。

排查批量导入时可沿同一路径走。先按失败文件名找到对应的批次，定位异常栈中自己的代码，再用断点观察原始输入。只在本机看必要的字符，日志里保留文件标识和原因即可。

## 两个请求同时导入，怎样保证日志不串号

下面一节会用到 [asyncio](./asyncio)。第一次阅读可先理解编号如何变化，学过协程后再完成调试。

请求 A 带来 `# 指南`，请求 B 带来缺少标题的正文。如果把请求编号存到模块全局变量，A 在等待时让出执行权，B 写入自己的编号，A 恢复后就可能误用 B 的编号。用下面的程序在 PyCharm 观察一次交错执行。

<<< @/../examples/engineering/e07b_context.py [engineering/e07b_context.py]

每条日志都是一个 JSON 对象。下面缩短了堆栈，并按请求分组，断言时不依赖 A、B 谁先输出。

```json
{"request_id":"req-A","level":"INFO","event":"parsed"}
{"request_id":"req-B","level":"ERROR","event":"parse_failed","trace":"Traceback ... ValueError: ..."}
{"request_id":"-","level":"INFO","event":"batch_finished"}
```

1. `gather` 将两个协程调度为独立任务。任务创建时会复制当前上下文。各自的 `set` 返回令牌，`sleep(0)` 之后仍能读到各自的值。
2. 在异常处理分支调用 `logger.exception`，记录携带 `exc_info`。自定义格式化器还要把它转成字符串放入字段。JSON 编码将换行符转义，一次失败仍占一行。
3. `finally` 中用令牌恢复先前的值，嵌套调用时也能恢复外层编号。父任务从未设置编号，汇总行使用默认值。

### 最后一行是默认值，能证明清理成功吗

不能。`gather` 让 A、B 各自运行在子任务里，即使删掉子任务里的清理语句，父任务仍可能打印 `-`。要让这个错误可见，需要在**同一个任务**里先设置外层编号，再连续等待两次导入。这里的直接 `await` 会留在调用方的任务里。

在 PyCharm 打开 `engineering/test_e13a_layers.py`，Debug `test_request_id_is_local`。第一次先看并发日志，再在下面两条断言上暂停。若想独立写实验，把这个函数放在 `e07b_context.py` 的启动块之前，临时把 `asyncio.run(main())` 换成 `asyncio.run(check_nested())`。

<<< @/../examples/engineering/test_e13a_layers.py#nested [test_e13a_layers.py]

| 观察点 | 正常实现读到的编号 | 少恢复一步会怎样 |
|---|---|---|
| A 解析成功，写 INFO | A | 日志本身仍可能正确 |
| A 返回后的断言 | outer | 若成功后未恢复，读到 A |
| B 解析失败，写 ERROR | B | 只有 B 的日志应有异常栈 |
| B 返回后的断言 | outer | 若异常时未恢复，读到 B |

在副本中把 `request_id.reset(token)` 从 `finally` 移到成功的 `else` 末尾，并删掉空的 `finally`。预测两条断言哪条失败，再运行。

::: details 对照结果与检查方法
A 的成功路径执行了恢复，第一条通过。B 的异常被 `index` 自己处理，控制流正常回到调用方，第二条却读到了 B。把清理移回 `finally` 可覆盖两种路径。若直接写 `request_id.set("-")`，也会破坏外层的 `outer`。

配套测试还分别检查并发和顺序两组日志。A 只有成功事件，B 只有失败事件并带 `ValueError`。检查捕获的原始日志时找不到“不要记录文档内容”。这能证明当前固定错误消息没有回显该样本，仍要留心将来换成可能携带原文的异常。
:::

::: details 改造题 · 把日志交给另一个线程输出，编号会丢吗？
如果后台线程格式化时才调用 `request_id.get()`，它可能读到自己的默认值。应在发出日志的任务中把编号写进 LogRecord，再入队。异常消息也可能包含原始文本或令牌，真实服务应限制可记录的字段和异常内容，并用测试检查敏感样本没有出现。
:::

[上下文变量与 asyncio](https://docs.python.org/zh-cn/3.12/library/contextvars.html)

::: details 自测 · 把 continue 删除，第二份失败文档会被记成什么？
在这组输入里，`title` 仍保留上一轮的“日志”。代码会为 b.md 额外记一条成功日志，并把成功数误增到 2。如果第一份就失败，读取还未赋值的局部变量会触发 `UnboundLocalError`。
:::

## 自己动手

调试 `e07_logging.py` 时在 `continue` 处暂停，观察当前的 `name`、`title` 与 `count`。试着把成功路径放到 `try … except … else` 的 `else` 块中，检查输出。

把日志级别改成 WARNING。再新增一个成功的 `c.md`，比较日志条数和实际成功数。

::: details 展开参考解法与验收结果
INFO 行被过滤，错误记录仍在。成功数变成 2。统计逻辑必须独立于日志过滤。调试时在 `count += 1` 设断点能看到它命中两次。
:::

延伸阅读 · [Python 日志教程](https://docs.python.org/zh-cn/3.12/howto/logging.html)
