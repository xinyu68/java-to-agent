# venv、pip、uv 与项目配置

同一台电脑上，项目 A 能用 `import httpx`，项目 B 却报 `ModuleNotFoundError: No module named 'httpx'`。两个项目明明都显示 Python 3.12，为什么还会不同？

想象 PyCharm 里有两个运行按钮，各自指向一份 Python。两份 Python 的语言版本相同，能找到的第三方包却可以完全不同。**先看是谁在运行，再看它能找到什么。**

## 把四个名字放回工作流

上章用的 `io`、`pathlib` 和 `typing` 随 Python 3.12 提供，这类库叫标准库。后面用来校验数据的 Pydantic、发送请求的 HTTPX 都由其他项目发布，需要安装到当前项目能找到的位置。

| 名字 | 它解决的问题 | 在项目里哪里能看到 |
| --- | --- | --- |
| `venv` | 给一个项目创建独立的 Python 环境，默认有自己的第三方包目录 | PyCharm 解释器列表里常见的 `.venv` |
| `pip` | 把指定的发行包及其依赖装到选定的环境 | 普通虚拟环境的包管理界面，可以按 `requirements.txt` 安装 |
| `pyproject.toml` | 记录项目要求的 Python 版本、直接依赖和工具配置 | 工程根目录的文本文件 |
| `uv` | 可以管理解释器和环境，计算相互兼容的依赖版本，把结果写入 `uv.lock` 并同步到环境 | 使用 uv 的项目解释器和锁文件 |

`.venv` 是常用目录名。一个项目用 `.venv`，另一个也叫 `.venv`，完整位置仍然不同。可以把选择解释器类比为在 IDEA 里选运行用的 JDK，不过这里选择虚拟环境时，也选中了它自己的包目录。

## 在 PyCharm 里看当前解释器

在 **设置 → Python → Interpreter** 里可以看到项目解释器。不同版本设置树的层级略有差异，在设置中搜索 `Interpreter` 也能找到。新项目的 **Add Interpreter → Add Local Interpreter** 可以用本机的 Python 3.12 创建 Virtualenv。已有环境可以直接选它的解释器。

下面这段只用标准库。`sys` 保存了这次运行的信息。`version_info` 的前两项是主、次版本号。`prefix` 是当前环境的安装前缀，`base_prefix` 是基础 Python 的前缀。使用标准 `venv` 时两者不同。

```python
import sys

print(sys.version_info[:2])
print(sys.prefix != sys.base_prefix)
```

```text
(3, 12)
True
```

这是本教程虚拟环境的结果。系统 Python 常见的结果是 `False`。即使两边都是 `True`，也只能说明各自在虚拟环境里。需要分清究竟是哪一份，PyCharm 调试窗口里 `sys.executable` 的值会给出正在运行的解释器完整路径。

## 选一条安装路线并确认结果

**只想复制本篇的例子。** 前两章零额外依赖。在自己的普通虚拟环境里，用 PyCharm 的 **Python Packages** 工具窗口搜索下表的发行包名，版本列表里可选择与书中一致的版本，再点 **Install**。可以读到对应章节再装。包管理器会一并解析它所依赖的库。

| 什么时候用 | 搜索的发行包名 | 本书验证版本 | 代码中的名字 |
| --- | --- | --- | --- |
| 下一章对照依赖、后续发 HTTP 请求 | `httpx` | `0.28.1` | `httpx` |
| 描述和校验文档结构 | `pydantic` | `2.14.4` | `pydantic` |
| 从环境变量读取配置 | `pydantic-settings` | `2.16.4` | `pydantic_settings` |
| 自动比较期望结果 | `pytest` | `9.2.0` | `pytest` |

**运行整套配套工程。** 解压后由 PyCharm 打开同时包含 `pyproject.toml` 和 `requirements.txt` 的目录。压缩包带有源码和清单，首次安装通常还需要访问包源。

- 普通 venv 方式。选中项目的 Python 3.12 虚拟环境，打开 `requirements.txt`，IDE 检测到缺少依赖时，提示栏的 **Install requirements** 会按清单安装。即使没有出现提示，也能在 Python Packages 里查看当前环境和安装所需版本。
- 已经使用 uv 的工程。PyCharm 支持在本地解释器设置中选择 uv，关联项目环境。同步时，uv 根据项目声明和锁文件选择需要的包。默认精确同步可能移除当前项目不需要的包，所以这个环境适合专供一个项目使用。

两条路线分别维护自己的环境就够了。比如在 uv 管理的环境临时手装一个包，未把它写入项目依赖，下一次同步后它可能会消失。

## 读一份环境报告

怎样一次看清哪些包存在？`importlib.metadata.version(name)` 按**发行包名**查询安装记录，找不到时抛出 `PackageNotFoundError`。这个函数本身来自标准库，即使没有安装列表里的任何包也能运行。

最后几行还查了另一件事。`find_spec("httpx")` 询问 Python 会到哪里找这个模块。找不到时通常返回 `None`。找到普通包后，`origin` 指向它的入口文件。这里只打印最后两部分，避免在报告里暴露本机目录。

<<< @/../examples/engineering/e02_report.py [engineering/e02_report.py]

```text
Python (3, 12)
虚拟环境 True
pydantic 2.14.4
pydantic-settings 2.16.4
fastapi 0.139.2
httpx 0.28.1
pytest 9.2.0
python-multipart 0.0.34
definitely-missing-demo 未安装
导入位置 httpx __init__.py
```

这是配套工程的完整环境。`definitely-missing-demo` 是故意放进去的虚构名字，用来说明一个包没装，循环还能继续。只装了 HTTPX 的新项目里，Pydantic、FastAPI 和上传文件用的 `python-multipart` 都可能显示“未安装”。这不影响运行只依赖 HTTPX 的代码。

## 同一个项目，为什么运行测试和启动脚本看到不同的包

假设右键运行脚本能成功，点击测试旁边的绿色箭头却失败。PyCharm 会为这两种启动方式生成不同的运行配置。**Run → Edit Configurations** 里能看到各自使用的解释器，调试时可以再看实际的 `sys.executable`。

| 观察到的差异 | 含义 | 优先查看 |
| --- | --- | --- |
| 脚本用项目环境，测试用另一份 Python | 两份安装目录可能完全不同 | 测试配置的解释器，是否继承项目设置 |
| 同一解释器，`version("httpx")` 查不到 | 当前环境缺安装记录 | 这个解释器对应的 Python Packages 列表 |
| 版本存在，导入位置却以自己的 `httpx.py` 结尾 | 同名文件可能排在第三方包前面 | 当前脚本名、工作目录和源码搜索路径 |
| 版本、文件都正确，报错写着另一个模块的名字 | Python 已经开始加载这个包，内部导入失败 | 异常最后一行写的缺失名字，以及上面是哪次导入触发的 |

配套工程还保留了简版 `engineering/e02_environment.py`，它会直接打印解释器位置，适合本机对照。查到安装记录或找到文件，也不能保证模块内部的代码一定能顺利执行。

下一章从两台机器都“装对了”却表现不同的现象，继续看[版本范围、锁文件和实际安装结果](./dependencies)。

延伸查阅 · [PyCharm 解释器](https://www.jetbrains.com/help/pycharm/configuring-python-interpreter.html) · [包管理](https://www.jetbrains.com/help/pycharm/installing-uninstalling-and-upgrading-packages.html) · [依赖清单](https://www.jetbrains.com/help/pycharm/managing-dependencies.html) · [Python 3.12 虚拟环境](https://docs.python.org/zh-cn/3.12/library/venv.html) · [uv 同步行为](https://docs.astral.sh/uv/concepts/projects/sync/)
