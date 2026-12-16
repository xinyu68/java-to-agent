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
