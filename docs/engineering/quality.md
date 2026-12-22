# 代码质量与批量文档导入

把前面练过的路径、校验、异常和测试组装成批量导入器。用两份正确文档和两份损坏文档，检查失败项会不会影响其他文件。

## 先读契约，再看实现

`ingest` 接受样本目录，返回两份列表。第一份包含通过模型校验的记录，第二份只保留源文件名和失败原因。按文件名排序让重复运行的结果稳定。示例在临时目录演示，不会改动你的练习文件。

这里的 `parse` 把形如 `"# 标题\n正文"` 的输入拆成两个字符串。标题缺少一级标题标记或清理后为空时，抛出 `ValueError`。

::: details 查看本页用到的 parse 实现
<<< @/../examples/engineering/importer/parser.py [importer/parser.py]
:::

## 跟着四份输入走完一次循环

| 文件 | 第一个决定结果的步骤 | 去向 |
|---|---|---|
| a.md | 解析出“接口”和“说明”，模型校验通过 | 成功列表第 1 条 |
| b.md | 解码成功，首行不含标题标记 | 记录 ValueError |
| c.md | 字节 `0xff` 无法按 UTF-8 解码 | 记录 UnicodeDecodeError |
| d.md | 解码器消费开头的 BOM，标题为 SQL，正文可为空 | 成功列表第 2 条 |

`UnicodeDecodeError` 经由 `UnicodeError` 继承自 `ValueError`，所以也能被这段 `except` 捕获。记录具体异常名仍然能区分编码和标题错误。

<<< @/../examples/engineering/e15_quality.py [engineering/e15_quality.py]

```text
['接口', 'SQL'] [('b.md', 'ValueError'), ('c.md', 'UnicodeDecodeError')]
```

## 代码审查时检查什么

- `try` 位于循环内。单个文件异常只会结束当次迭代，文件路径错误和内容格式错误分别留有类型。
- `parse` 先检查标题格式，模型再限制标题长度。`ValidationError` 继承自 `ValueError`，在这里会被捕获。`TypeError` 等意外错误仍会暴露出来。
- 当前把整批结果放入内存，适用于小样本。数据很多时应按批写入或改用生成器，并在存储层设置唯一约束避免重试后重复入库。
- 在 PyCharm 的 Inspect Code 中检查未使用导入、遮蔽内置名字和类型错误。工程根目录也提供了 Ruff 配置，已启用对应集成时可直接在编辑器中查看结果。

## 第一次独立验收 · 小目录导入

独立实现一个入口，接收文档目录，输出成功数和失败文件名。先测一份正常、一份空标题、一份编码错误，再尝试同一批运行两次。尝试把入口从文件夹换成直接输入文本，检查哪些逻辑还能复用。

## 分别验证代码规则、类型和业务覆盖

在临时练习文件里试两处改动。加一个没有使用的 `import os`，再把解析结果写成 `title: str = parse("# 指南")`。第一处会触发 Ruff 的 F401。第二处语法正确，运行时变量实际持有二元组，PyCharm 的类型检查可以发现它和 `str` 注解不符。应写成 `title, body = parse("# 指南")`。格式化、静态规则和类型检查各有边界。

接着在 PyCharm 运行 `test_e13a_layers.py` 中的混合批次测试。它使用 pytest 的 `tmp_path` 和 `from e15_quality import ingest`。

<<< @/../examples/engineering/test_e13a_layers.py#batch [test_e13a_layers.py]

这五个文件覆盖正常读取、标题错误、编码错误、长度越界和 BOM。首尾正常文件的列表断言能发现中途退出。总数断言能发现漏记。若有覆盖率视图，可再查未执行的行与条件分支。即使错误处理行全部执行过，也不能推断不同失败原因都已断言。下一组值得加空目录和恰好 80 字的标题。

## 先定位热点，再决定是否并发

<<< @/../examples/engineering/e15a_profile.py [engineering/e15a_profile.py]

直接运行会临时创建 60 份文件，编号 0、10、20、30、40、50 的标题不合规。第一行应为 `处理结果 54 6`。剖析范围只包住 `ingest`，没有把生成样本的时间算进去。

- `ncalls` 看调用次数。本例解码都成功，`parse` 应被调用 60 次。
- `tottime` 是函数自身耗时，排除了子调用。`cumtime` 包含子调用。若入口累计耗时高而自身耗时小，就继续查看它调用的读取、解析和建模函数。
- 测量会引入额外开销，先用同一批样本定位候选热点，改完再关闭剖析、重复计时，并保持输出和测试不变。

::: details 实验 · 把第 0 份文档换成单字节 0xff 会改变什么？
在循环结束后调用 `(folder / "0.md").write_bytes(b"\xff")` 再开始测量。成功和失败数仍为 54、6。第 0 份会在解码时失败，所以 `parse` 只调用 59 次。用例中应把这一项的预期错误从 ValueError 改成 UnicodeDecodeError。
:::

[标准库性能分析](https://docs.python.org/zh-cn/3.12/library/profile.html)

::: details 自测 · 把 try 移到整个 for 循环外，d.md 还会进入成功列表吗？
不会。遇到 b.md 的异常时，控制流直接跳出整个循环。即使外层捕获后能返回已有结果，c.md 和 d.md 也都没有执行。
:::

## 自己动手 · 检查标题上限

在 PyCharm 调试 `e15_quality.py`，在 `return valid, failures` 暂停，展开两个列表核对来源和顺序。继续运行后临时目录会被清理。

在 `with` 作用域中加一份 81 字的标题，要求识别出第三个失败，同时保留两份正常文档。

::: details 展开参考解法与验收结果
在调用 `ingest` 前增加 `(root / "e.md").write_text("# " + "长" * 81, encoding="utf-8")`。正常结果仍是“接口”和“SQL”，新失败项是 `('e.md', 'ValidationError')`。只填 80 个字应通过。
:::

## 第二次独立验收 · 从空目录组装可重放的导入器

本地文件可以顺序读取。现在换成远端已经解码的文档，每个编号只能对应一份文档。读取会超时，读取成功的文档也可能缺标题。**只有超时的编号允许再查一次。** 暂时不碰数据库，不访问网络，用内存中的协程模拟远端返回。

| 编号 | 首次读取 | 再读一次 | 最终归属 |
|---|---|---|---|
| 1 | `"# 甲\n文"` | 禁止 | 通过，正文为“文” |
| 2 | 抛出 `TimeoutError` | `"# 乙"` | 通过，正文为空 |
| 3 | `"缺标题"` | 禁止 | 内容拒绝，原因是 `ValueError` |

在 PyCharm 新建一个使用 Python 3.12 的项目，安装 Pydantic 2，按下图创建目录。先自己写文件，再展开对照。下载包里同名入口放在 `engineering/`。

```text [练习目录]
importer/
  __init__.py
  parser.py
e11a_pipeline.py
e15_quality.py
e15b_replay.py
```

- `parser.py` 用本页开头的 `parse`，输入字符串，返回标题和正文。
- `e15_quality.py` 只需保留 `from pydantic import BaseModel, Field` 和上面的 `Record` 类。
- `e11a_pipeline.py` 复用[有界队列](./queue)中的 `Report` 和 `run_batch`。不熟悉时可直接用下面这份实现，先把精力放在组装和业务判断上。

::: details 缺少队列文件时，在 e11a_pipeline.py 中依次写入这两段
```python
import asyncio
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field
```

<<< @/../examples/engineering/e11a_pipeline.py#batch [e11a_pipeline.py]
:::

### 第一步，定下三种互斥的结果

新建 `e15b_replay.py`。下面第一段是依赖，第二段是结果类型。`accepted` 和 `rejected` 只收已经拿到文本的编号。`retry.failed` 记录第二次仍超时的编号。`first.failed` 属于第一次的观察记录，不能再计入最终失败数。

```python [e15b_replay.py]
import asyncio
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass

from e11a_pipeline import Report, run_batch
from e15_quality import Record
from importer.parser import parse
```

<<< @/../examples/engineering/e15b_replay.py#result [e15b_replay.py]

### 第二步，先写能检查调用次数的输入

把下面一段放在同一个文件末尾。`Counter` 的缺失键读出来是 0。每次进入 `read` 都加一，编号 2 只在第一次触发超时。`samples` 是字典，直接迭代会交出编号。`asyncio.sleep(0)` 会让出执行权，不模拟真实的网络延迟。

<<< @/../examples/engineering/e15b_replay.py#demo [e15b_replay.py]

此时 `import_batch` 还没有定义。先在 `demo` **前面**自己写 `async def import_batch(ids, read)`。按以下顺序完成，每一步都有能在断点上检查的中间值。

1. 新建两个 `Report`，分别记录首次读取和重放。调用 `await run_batch(ids, read, first, workers=2, capacity=2)`。返回时 `first.success` 包含 1、3，`first.failed` 只包含 2。
2. 仅当第一次存在超时时，将失败编号交给第二轮。第二轮只产生一个成功编号 2。用两个成功字典做合并，不覆盖第一次的报告。
3. 逐份调用 `parse` 和 `Record`，在这一份的 `try` 内完成。内容错误单独记录，继续下一份。返回 `BatchResult`。

::: details 对照实现 · 为什么在读取完成后才解析
<<< @/../examples/engineering/e15b_replay.py#pipeline [e15b_replay.py]

`run_batch` 的消费者只捕获内置 `TimeoutError`。如果在 `read` 内直接调用 `parse`，编号 3 的 `ValueError` 会传入 `TaskGroup`，可能取消其他消费者，最后以异常组传播。把读取和内容判断分开，错误归属就明确了。若数据量很大，可以分批执行这套步骤，限制同时驻留内存的文本数。

接入 HTTPX 时还要把约定允许重试的读取超时翻译成 `TimeoutError`，见[适配器测试](./mock)。其他异常仍应单独处理，不能统一冒充超时。
:::

### 第三步，核对总数，再换一种故障

在 PyCharm 右键运行 `e15b_replay.py`，得到以下五行。并发时不假定读取的完成顺序，展示阶段才按编号排序。

```text
首轮超时 {2: 'timeout'}
通过 {1: '甲', 2: '乙'}
内容拒绝 {3: 'ValueError'} 仍超时 {}
读取次数 {1: 1, 2: 2, 3: 1} 总数 4
仍在读取 0 0
```

三个输入必须各有一个去向。只核对总调用 4 次还不够，重读 3 而漏读 2 也可能凑够 4 次。把下列断言放入 `demo`，紧跟在 `result = await import_batch(samples, read)` 后，保持和这行相同的缩进。

```python
assert calls == {1: 1, 2: 2, 3: 1}
assert set(result.accepted) == {1, 2}
assert result.rejected == {3: "ValueError"}
assert not result.retry.failed
assert result.first.active == result.retry.active == 0
```

再将故障条件改为 `if key == 2:`，让它始终超时。先看哪条断言失败，随后为这个新场景写出期望值。

::: details 持续超时和永久坏内容的验收
```python
assert calls == {1: 1, 2: 2, 3: 1}
assert set(result.accepted) == {1}
assert result.rejected == {3: "ValueError"}
assert result.retry.failed == {2: "timeout"}
assert result.first.active == result.retry.active == 0
```

两次超时的编号 2 停在“仍超时”，没有无界重试。把编号 3 换成 `"# " + "长" * 81`，拒绝原因应转为 `ValidationError`，读取次数保持不变。配套 `tests/test_engineering_practice.py` 中的 `test_retry_excludes_bad_content` 验证了恢复与持续超时两种情况，另有用例覆盖标题长度。
:::

到这里，导入器已经可以给出每个编号的结果。下一篇[从 Spring MVC 到 FastAPI](../fastapi/request)会解释如何让 HTTP 请求进入普通 Python 函数。真正接到接口前，先想清楚内容错误应该如何反馈，超时的编号要不要让用户稍后再查。

延伸阅读 · [Ruff 配置](https://docs.astral.sh/ruff/configuration/)
