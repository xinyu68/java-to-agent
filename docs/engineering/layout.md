# 包结构与职责划分

单个脚本里，读文件、拼字典、打印结果放在一起很方便。一旦希望同一份逻辑既能批量导入，也能被 HTTP 接口调用，最先要拆开的是 I/O 和业务判断。

## 先定义模块的输入输出

我们先只写一个可复用的解析函数。输入一段文本，返回标题与正文。如果没有合法标题，抛一个带原因的异常。这个函数不用知道文件从哪来，也不需要启动 FastAPI。

<<< @/../examples/engineering/importer/parser.py [importer/parser.py]

先把文件留在一边，拿一行字符串走一遍这个函数。

```python
print(parse("# 接口规范\n\n  返回 JSON。\n"))
```

```text
('接口规范', '返回 JSON。')
```

`partition` 只在第一个换行处分开，得到 `"# 接口规范"`、`"\n"` 和 `"\n  返回 JSON。\n"`。中间的分隔符赋给 `_`，后面不再用它。标题去掉前缀，两端清除空白，正文内部的排版保留。

## 用入口组装流程

<<< @/../examples/engineering/e01_layout.py [engineering/e01_layout.py]

```text
guide.md 接口规范 25
```

这次文件第一行仍是 `# 接口规范`，正文换成了 `使用 HTTP 传输 JSON。接口查询支持分页。` 这段文字。25 是清理后的字符数，包含空格和标点，不含标题。

入口文件承担了类似启动类的工作，决定调用哪个模块、从哪里读数据以及如何展示结果。

`importer/__init__.py` 标识常规包。`parser.py` 只依赖内置字符串操作，入口向内依赖它。将来解析 PDF 时，可以替换读取部分，并保持后续的校验和入库契约。

## 应当在哪一层处理错误

解析层指出“首行需要一级标题”，批处理层才知道是哪个文件。由批处理层把文件名和异常关联起来，未来用 HTTP 上传同一段文本时，接口层就可以选择合适的响应码。把 `print` 写进解析器会让测试和服务都被迫接受相同的输出形式。

## 从平铺脚本到 src 布局

当前示例把 `e01_layout.py` 与 `importer/` 放在同一层。直接运行文件时，入口所在目录参与模块查找。后续如果多个应用都要安装并使用这套业务能力，可以改成如下独立包。这里展示迁移目标，不需要移动配套工程。

```text [一个准备发布的导入库]
pyproject.toml
src/
  importer/
    __init__.py
    parser.py
    service.py
    adapters.py
tests/
  test_parser.py
```

| 文件 | 对应的职责 | 允许依赖谁 |
|---|---|---|
| `parser.py` | 从 Markdown 提取标题 | 字符串规则 |
| `service.py` | 定义读取契约，组织解析和统计 | 解析器、读取契约 |
| `adapters.py` | 从磁盘、对象存储等来源读取 | 对应的 I/O 库 |
| 应用入口 | 从配置选择实现并处理错误 | 服务和具体适配器 |

`src` 是源码目录，导入路径仍从 `importer` 开始。打包工具需要知道包放在 `src` 下面，开发时通常把项目以可编辑方式安装到选定环境，交付前再测试安装后的包。仅在 IDE 中标记源码根目录，可能让本机跳转和运行都正常，却没有检查发布物中是否真的包含这个包。

## 用一个小接口倒过来控制依赖

假设新需求是“既统计文件，也统计 HTTP 上传后已经解码的一段文本”。可以给 `summarize` 传一个实现了 `read() -> str` 的对象。它无需关心输入来自哪里。

<<< @/../examples/engineering/e01a_boundary.py [engineering/e01a_boundary.py]

```text
('规范', 2)
('规范', 2)
```

`Protocol` 让类型检查器按对象的能力判断兼容性。和 Java 的显式接口实现相比，`LocalDocument` 无需写出继承关系，标准库的 `StringIO` 也可以直接传入。它不会在运行时替你验证返回值。这里的两个实现都返回已经解码的文字。若把 `StringIO` 换成 `BytesIO`，解析器会收到字节，错误边界就被推迟到了字符串操作处。

::: details PyCharm 小练习 · 不建文件能不能模拟一次读取失败？
在 `e01a_boundary.py` 末尾追加下面的类和调用，右键 Run。

```python
class Unavailable:
    def read(self) -> str:
        raise TimeoutError("读取超时")

try:
    summarize(Unavailable())
except TimeoutError:
    print("保留失败原因")
```

应输出“保留失败原因”。在 `parse` 的第一行打断点，这次失败不会进入解析器。若只需要处理一段现成文本，直接调用 `parse` 即可。出现多个可互换来源时，再引入读取接口。
:::

延伸阅读 · [Python 打包指南的 src 布局对照](https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/)

::: details 自测 · 只传入 "# 标题" 会抛异常吗？
不会。找不到换行时，`partition` 返回原字符串和两个空串。标题合法，返回 `("标题", "")`。若产品要求正文非空，应给解析器补一条明确的规则。
:::

## 自己动手

在 PyCharm 里调试 `e01_layout.py`，在调用 `parse` 时用 Step Into 进入解析器，返回后对照 `title` 和 `body`。

不创建文件，直接在入口里调用 `parse("# 说明\n正文")` 和 `parse("正文")`。为什么第二个输入必须失败？

::: details 展开参考解法与验收结果
第一个结果为 `('说明', '正文')`。第二个输入没有 `# ` 前缀，解析器抛出 `ValueError`。若上传源允许纯文本，应该单独设计标题来源，避免把第一行正文当标题后丢掉。
:::

延伸阅读 · [Python 包](https://docs.python.org/zh-cn/3.12/tutorial/modules.html#packages)
