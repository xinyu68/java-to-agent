# 代码质量与批量文档导入

四份文档放在同一个目录里。第一份能读，第二份缺标题，第三份连字节都解不开，第四份又是好的。导入结束时，除了知道“成功两份”，还需要知道哪两份成功了，另外两份各自出了什么问题。

这件事适合用来看看代码质量到底怎么判断。格式很整齐的一段程序，也可能在第二份文件出错时就跳出循环，把最后一份好文档漏掉。

## 两个列表，四份文档

`ingest` 表示一次导入。它接收目录，返回两个列表组成的元组。`valid` 保存通过校验的 `Record` 对象，`failures` 保存文件名和错误类型。这样，就算一篇文档真的叫“解码失败”，它也只会出现在成功列表里。

先沿着同一条路径读每个文件。`read_text` 把字节读成文字，`parse` 把文字拆成标题和正文，`Record` 用 [Pydantic](./models) 检查字段。三步都完成，才算一份成功的记录。

| 文件 | 文件内容 | 走到哪一步 | 要保存的结果 |
|---|---|---|---|
| a.md | `# 接口` 换行后是“说明” | 标题、正文都合格 | 标题“接口”，正文“说明” |
| b.md | `缺标题` | 解码成功，`parse` 找不到标题标记 | `ValueError` |
| c.md | 单个字节 `0xff` | 解码失败，还没调用 `parse` | `UnicodeDecodeError` |
| d.md | 开头有字节序标记（BOM），后面是 `# SQL` | [解码器](./debug)去掉开头标记，正文可空 | 标题“SQL”，正文是空字符串 |

下面是完整的普通脚本，只依赖 Pydantic 2。在 PyCharm 里以 **Run** 运行时，`TemporaryDirectory` 会创建一个临时目录，离开 `with` 时清理。第一次导入的是空目录，四份样本是之后才写进去的。

`folder.glob("*.md")` 查找当前目录里名字匹配的条目，`sorted` 让它们按路径排序。`except (OSError, ValueError)` 中的小括号表示可以接住这两类错误及其子类。`else` 里的代码只在本次 `try` 正常结束时执行。

<<< @/../examples/engineering/e15_folder.py [engineering/e15_folder.py]

```text
空目录 ([], [])
成功 [('a.md', '接口', '说明'), ('d.md', 'SQL', '')]
失败 [('b.md', 'ValueError'), ('c.md', 'UnicodeDecodeError')]
再次导入结果相同 True
```

## 为什么 d.md 还能进来

读到 b.md 时，程序从 `parse` 跳到 `except`，追加失败记录，跳过 `else`。这次循环到此结束，下一次循环仍能开始。c.md 同理。因为 `try` 位于 `for` **内部**，每次循环都有自己的错误处理。把 `try` 放在整个循环外面，第一次异常就会让程序离开循环，c.md 和 d.md 都不会再读。

`UnicodeDecodeError` 通过 `UnicodeError` 继承自 `ValueError`，Pydantic 的 `ValidationError` 也属于 `ValueError`。这正是两个捕获类型能处理多种失败的原因。`type(exc).__name__` 保存了异常的具体名字。文件消失或没有读权限可能抛出 `OSError` 的子类，代码里把参数传错产生的 `TypeError` 则会继续向外抛。

这样的处理依赖一个前提，`try` 里只有少量、含义明确的操作。以后加入更多也可能抛 `ValueError` 的逻辑时，就需要收窄捕获范围，避免误把程序错误当作文件问题。生产日志还可以加处理阶段和脱敏后的原因，用来区分同一类异常。

最后一行的 `True` 证明同一批文件重复读取时返回了相同的结果。本例没有写数据库。如果把成功记录直接追加到数据库，两次返回相同也可能插入两份重复记录。写入时还要根据业务标识设置唯一约束或采用可重复提交的写入方式。

## 标题 80 个字，检查的是哪一步

`parse` 判断标题语法，清理首尾空白。`Record` 才检查长度。一个有 81 个字、标记正确的标题会通过解析，随后在模型校验处被拒绝。只想确认长度边界时，直接给模型传字符串就够了。

这是单独的 `test_title_limit.py`，用到 pytest 和 Pydantic 2。`Field(min_length=1, max_length=80)` 包含两个端点。`as error` 保存 pytest 捕获到的异常信息，`error.value` 是异常对象。最后一个断言检查首个问题是否确实来自 `title` 字段。

```python
import pytest
from pydantic import BaseModel, Field, ValidationError


class Record(BaseModel):
    source: str
    title: str = Field(min_length=1, max_length=80)
    body: str


def test_max_length():
    doc = Record(source="a.md", title="长" * 80, body="")
    assert len(doc.title) == 80


def test_too_long():
    with pytest.raises(ValidationError) as error:
        Record(source="a.md", title="长" * 81, body="")
    assert error.value.errors()[0]["loc"] == ("title",)
```

```text
2 passed
```

这两条只覆盖模型。批量导入还要验证中途没有退出。配套工程 `test_e13a_layers.py` 里的混合批次测试会把五个文件写进[独立临时目录](./pytest)，再检查三件事。

| 检查项 | 五份输入对应的期望 | 能发现的错误 |
|---|---|---|
| 成功来源及顺序 | 首份 a.md 是正常标题 API，末份 e.md 是带 BOM 的“示例” | 中途提前退出，或者漏掉最后一份 |
| 每份失败的原因 | b.md 缺标题，c.md 非法字节，d.md 标题长 81 个字，依次对应 `ValueError`、`UnicodeDecodeError`、`ValidationError` | 把几类错误都记成同一个原因 |
| 结果总数 | 成功 2 加失败 3，等于输入 5 | 少记或多记一条结果导致总数变化 |

只看总数也有盲点。漏掉 a.md 同时把 e.md 记两次，总数仍是 5，所以文件名同样值得比较。

## 格式化、Ruff、类型检查、测试分别看什么

同一份代码可以从几个角度检查。在 PyCharm 中，编辑器提示和 **Inspect Code** 能指出许多可疑用法。项目启用了 Ruff 集成时，还能看到对应的规则编号。运行测试则能检查业务结果。

| 工具 | 能回答的问题 | 这里的一个例子 |
|---|---|---|
| 格式化工具 | 排版是否统一 | 调用太长时怎样折行 |
| Ruff 的静态规则 | 有没有符合已知问题模式的代码 | 普通脚本中出现未使用的 `import os`，通常会触发 `F401` |
| 类型检查 | 实际使用方式与注解是否一致 | `parse` 返回二元组，写成 `title: str = parse("# 指南")` 会产生类型不匹配 |
| pytest | 输入和结果是否符合约定 | b.md 出错后，d.md 有没有继续处理 |
| 测试覆盖率 | 测试执行过哪些行或分支 | 是否进入过错误处理分支 |

`title: str` 只是一条类型注解，不会自动把返回的元组转换成字符串。正确的拆包写法是 `title, body = parse("# 指南")`。同样，覆盖率里 `except` 那一行即使已经执行过，也无法证明所有失败原因都分对了类。

## 用 cProfile 定位热点，再决定是否并发

导入速度慢时，先分清时间花在读文件、拆文本，还是校验模型上。标准库的 `cProfile` 可以记录一次运行中每个函数的调用次数和时间。`profiler.runcall(函数, 参数)` 在分析期间调用函数，并把原来的返回值交还给程序。`pstats.Stats` 负责整理统计记录。

下面先只看调用次数，避免机器快慢影响比较。它用内存里的字节代替文件，从 0 到 59 共 60 份。每逢 10 的倍数就放一份缺标题的内容。第二次只把第 0 份换成非法字节。`func_profiles["parse"]` 取出这个小程序中名叫 `parse` 的函数统计，`ncalls` 表示调用次数。

<<< @/../examples/engineering/e15_calls.py [engineering/e15_calls.py]

```text
成功 54 失败 6 解析次数 60
成功 54 失败 6 解析次数 59
```

第 0 份原先就会失败。第二次失败得更早，`raw.decode` 已经抛出异常，外层的 `parse` 少执行了一次。只看成功数和失败数，根本看不出这次差别。

::: details 选读 · 怎样看包含文件读取的耗时表
上面这段程序没有测磁盘。配套工程 `e15a_profile.py` 先在临时目录建好 60 份样本，再用 `profiler.runcall(ingest, root)` 只测实际导入。`sort_stats("cumulative")` 按包含子调用的时间排序。默认样本得到 54 份成功、6 份失败，`parse` 被调用 60 次。

- `ncalls` 是调用次数。一份文档如果被无意间解析两遍，次数会明显偏多。
- `tottime` 是函数本身花的时间，排除它调用的其他函数。
- `cumtime` 包括子调用的耗时。若 `ingest` 的累计耗时高，自身耗时却很少，下一步就看它调用的读取、解析和建模函数。父子函数的累计耗时有重叠，直接相加会重复计算。

性能分析本身也有开销。确定了耗时较大的步骤后，可以关闭分析器，在相同样本和相同输出条件下多次计时，再比较改动效果。当前例子把所有结果放在内存中，大目录还需要评估分批读写，增加并发也无法自动降低内存占用。
:::

本地文件读到一半发现标题缺失，再读一次通常不会有变化。远程文档却可能只是这一次读取超时。下一章[可重放的异步文档导入器](./replay)会把这两种失败分开，只给真正超时的编号再读一次的机会。

延伸阅读 · [Ruff 未使用导入规则](https://docs.astral.sh/ruff/rules/unused-import/) · [Pydantic 字段约束](https://docs.pydantic.dev/latest/concepts/fields/) · [Python 标准库性能分析](https://docs.python.org/zh-cn/3.12/library/profile.html)
