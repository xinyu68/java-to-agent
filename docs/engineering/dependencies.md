# 锁定依赖与版本排查

同事装了 HTTPX 0.28.0，你的环境是 0.28.1。两台电脑都显示安装成功，出了问题却很难复现。项目里写的是 `httpx>=0.28,<0.29`，到底哪台装错了？

单看这一行，两个版本都符合条件。要回答“我们这次约定运行哪个版本”，还得看锁文件。要回答“出错的进程到底用了什么”，还得看运行环境。

## 两台机器都符合版本范围，为什么行为还会不同

| 信息 | HTTPX 的例子 | 能回答的问题 |
| --- | --- | --- |
| `pyproject.toml` | `httpx>=0.28,<0.29` | 项目允许哪些版本 |
| `uv.lock` | `0.28.1` | 解析依赖后，这份锁文件为示例环境选中了什么 |
| `requirements.txt` | `httpx==0.28.1` | 本书用普通 pip 安装时指定哪个版本 |
| 当前解释器的安装记录 | 可能是 `0.28.0` | 运行时环境是否已经跟上清单 |

版本范围里的逗号表示两个条件同时成立。`0.28.0` 到了下限，`0.28.1` 也小于 `0.29`，两者都允许。`0.29.0` 则不在范围内。即使代码没变，重新解析依赖的时间不同，也可能选中不同的补丁版本。提交了新清单，并不会自动修改已经建好的环境。

## 读项目的依赖声明

`TOML` 是一种配置文件格式。`[project]` 开始一个分组，下面的 `名字 = 值` 属于这个分组。引号里是字符串，方括号也能用来列出一组值。下面是配套工程声明的节选。

```toml
[project]
name = "document-workshop"
version = "0.1.0"
requires-python = ">=3.12,<3.13"
dependencies = [
  "pydantic>=2.12,<3",
  "pydantic-settings>=2.10,<3",
  "httpx>=0.28,<0.29",
]
```

`version` 描述这个项目自身的版本。`requires-python` 限定执行它的解释器属于 3.12 系列。`dependencies` 列的是项目直接使用的第三方库。安装 Pydantic 时，还会带上它所需要的 `pydantic-core`，这类间接引入的库叫**传递依赖**。本书环境里两者的版本分别为 2.14.4 和 2.50.5，各有自己的版本号。

::: details 配套工程的完整声明和可选依赖

<<< @/../examples/pyproject.toml [pyproject.toml]

`[project.optional-dependencies]` 下面的 `retrieval` 和 `adapter` 分别用于后续检索与适配示例。选择对应附加依赖时才需要安装。`[tool.pytest.ini_options]` 里的是测试工具的配置，比如去哪儿找测试文件。

锁文件可以同时记录多个可选依赖和适用不同平台的候选版本。只有满足当前 Python 版本、系统和所选功能条件的那部分需要安装。看到某个名字出现在锁文件里，不能直接断定这个环境缺包。
:::

## 对照一次完整的结果

下面的程序已经把两段配置放进了字符串，独立运行只需安装[上章的 HTTPX](./environment)。Python 3.12 自带的 `tomllib.loads` 把 TOML 文本读成字典。三引号允许字符串本身跨行。

- 单层 `[project]` 读出来是一个字典，`["dependencies"][0]` 取出第一条依赖。
- 双层 `[[package]]` 表示给 `package` 列表追加一条记录。例子只留下一条，`[0]` 取到这一条的字典。
- `version("httpx")` 去当前解释器查安装记录。最后一行比较两个版本字符串。

<<< @/../examples/engineering/e03_compare.py [engineering/e03_compare.py]

```text
>=3.12,<3.13
httpx>=0.28,<0.29
0.28.1
0.28.1
True
```

第三行来自锁文件，第四行来自本机。如果本机是 `0.28.0`，前面三行完全不变，最后两行就会变成 `0.28.0` 和 `False`。这只说明版本字符串未与示例对齐，不能说明它违反了项目范围。也不要靠字符串的大小来比较版本，比如字符串 `"2.9"` 按字典序会排在 `"2.10"` 后面。

::: details 配套工程怎样读取真实锁文件

`engineering/e03a_lock.py` 根据脚本位置找到上一级工程目录，读取 `pyproject.toml` 和 `uv.lock`。同一名字可能出现多次，所以先把匹配到的版本去重，再列出来。脚本还单独处理了没有安装记录的情况。以下是这份工程中两行真实输出。

```text
pydantic >=3.12,<3.13 ['2.14.4'] 2.14.4
httpx >=3.12,<3.13 ['0.28.1'] 0.28.1
```

这里第二列是项目对 Python 的要求。第三列是锁文件中该包所有候选版本，最后一列才是已安装的版本。这个只读脚本不负责判断复杂的平台条件或求解依赖。
:::

## 验证版本和导入位置

如果第四行明明是 `0.28.1`，运行 `httpx.Client` 仍报属性不存在，还可以看看导入了哪个文件。`__file__` 是这个模块的来源，下面用 `Path` 只显示最后两部分。

```python
from importlib.metadata import version
from pathlib import Path

import httpx

location = Path(httpx.__file__)
print(version("httpx"))
print(location.parent.name, location.name)
print(hasattr(httpx, "Client"))
```

```text
0.28.1
httpx __init__.py
True
```

`hasattr` 检查对象有没有指定名称的属性。假如误把自己的脚本命名为 `httpx.py`，它有机会先被找到。安装记录仍指向原来的发行包，`location.name` 却可能变为 `httpx.py`。这种情况应该先看重名和搜索顺序。

发行包名和导入名也可能不同。配套的 `engineering/e03_dependencies.py` 同时展示了 `version("pydantic-settings")` 和 `pydantic_settings.__file__`，前者带连字符，后者用下划线。

## 看懂冲突发生在哪一层

假设一个应用和另一个组件都依赖 Pydantic。安装工具需要找一个**同时满足所有要求**的版本。仅看下面这两条限制，情况就可能完全不同。

| 应用要求 | 组件要求 | 结果 |
| --- | --- | --- |
| `>=2.12,<3` | `>=2.13,<2.15` | 交集是 `>=2.13,<2.15`，例如 2.14.4 |
| `>=2.12,<3` | `>=1.10,<2` | 没有交集，反复重装也无法同时满足 |
| Python `>=3.12,<3.13` | 当前 Python 是 3.11 | 在选择库版本前，解释器就不符合要求了 |

第一种有交集，仍要考虑其余依赖与平台。第二种通常要找支持同一主版本的组件，或隔离不同应用的环境。强行覆盖安装，可能把安装时清晰的冲突拖到运行时才暴露。

## 升级时怎样缩小排查范围

比如升级后，同一份空标题文档忽然被接受了。先用旧清单在独立环境保留原来的处理结果，再用新清单运行同一份输入。对照锁文件，除了直接升级的库，还要留意一同变化的传递依赖。正常文档、缺字段、类型不对这三类输入能分别检验成功结果和失败方式。

若升级需要暂缓，恢复对应的项目声明、锁文件和安装清单后，还要让环境重新与清单一致。只回退业务代码，已经装进解释器的包仍然是新版。

接下来就在同一套环境里，看 [Pydantic 如何把普通字典变成带有字段约定的对象](./models)。

延伸查阅 · [uv 的项目文件](https://docs.astral.sh/uv/concepts/projects/layout/) · [依赖锁定与同步](https://docs.astral.sh/uv/concepts/projects/sync/) · [发行包元数据](https://docs.python.org/zh-cn/3.12/library/importlib.metadata.html) · [TOML 解析](https://docs.python.org/zh-cn/3.12/library/tomllib.html)
