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

## 进入 API 篇前的验收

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

## 自己动手

在 PyCharm 调试 `e15_quality.py`，在 `return valid, failures` 暂停，展开两个列表核对来源和顺序。继续运行后临时目录会被清理。

在 `with` 作用域中加一份 81 字的标题，要求识别出第三个失败，同时保留两份正常文档。

::: details 展开参考解法与验收结果
在调用 `ingest` 前增加 `(root / "e.md").write_text("# " + "长" * 81, encoding="utf-8")`。正常结果仍是“接口”和“SQL”，新失败项是 `('e.md', 'ValidationError')`。只填 80 个字应通过。
:::

延伸阅读 · [Ruff 配置](https://docs.astral.sh/ruff/configuration/)
