# 日志与异常现场

一次导入 500 份文档，用户说“第 17 份没进去”。能回答这句话的日志至少需要批次、来源、结果和原因。只打印 `failed` 很难把错误关联到某一次导入。

## 记录上下文

<<< @/../examples/engineering/e07_logging.py [engineering/e07_logging.py]

`getLogger(__name__)` 以模块名区分来源。由程序入口配置格式和级别，复用模块只获取 logger。`%s` 的占位符和参数分开传，让日志库按级别决定是否格式化。`logger.exception` 在异常处理块里自动附带 traceback。

## 怎么读这次输出

第一份文档成功，INFO 行会显示标题。第二份缺少一级标题，ERROR 行给出批次和文件名，再看异常堆栈中的 `parser.py`。成功数仍然是 1，进程正常退出。PyCharm 可能将标准错误输出染成红色，应结合日志级别和进程退出码判断。

实际系统应避免记录完整文档、Authorization 或模型密钥。生产中可在入口生成 request ID，再传到检索和模型调用日志中。后面会在中间件里完成这一步。

## 自己动手

把日志级别改成 WARNING。再新增一个成功的 `c.md`，比较日志条数和实际成功数。

::: details 展开参考解法与验收结果
INFO 行被过滤，错误记录仍在。成功数变成 2。统计逻辑必须独立于日志过滤。调试时在 `count += 1` 设断点能看到它命中两次。
:::

延伸阅读 · [Python 日志教程](https://docs.python.org/zh-cn/3.12/howto/logging.html)
