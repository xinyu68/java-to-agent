# venv、pip、uv 与项目配置

同一个项目在同事电脑上导入失败，通常要分开确认三件事。哪个解释器正在执行，包安装到了哪里，项目声明需要什么版本。

## 把四个名字放回工作流

| 名称 | 用途 | 在哪里看 |
|---|---|---|
| venv | 创建隔离环境 | PyCharm 的项目解释器 |
| pip | 向选定环境安装包 | Python Packages 与依赖安装提示 |
| pyproject.toml | 声明项目、直接依赖和工具配置 | 示例工程根目录 |
| uv | 解析依赖、创建环境、按锁文件同步 | 选用 uv 的项目解释器 |

## 读一份环境报告

假设编辑器里能跳转到 FastAPI 源码，点击运行却报 `ModuleNotFoundError`。安装窗口和运行按钮可能各自指向不同的 Python。先看一份正常报告，第一行只保留路径末尾。

```text
…/.venv/Scripts/python.exe
pydantic 2.14.4
pydantic-settings 2.16.4
fastapi 0.139.2
httpx 0.28.1
pytest 9.2.0
```

假如另一份报告第一行改成了系统解释器，后五行都显示“当前解释器中未安装”，优先把运行配置切回项目环境。若同一解释器下只有一行缺包，再补那个包。可以把前一步类比为检查 IDEA 运行配置的 JDK，下一步才查项目依赖。

## 按 PyCharm 操作

1. 用 File → Open 打开解压后含 `pyproject.toml` 的工程。进 Settings → Python Interpreter，确认解释器为项目独立的 Python 3.12。
2. 用普通 venv 时，打开 `requirements.txt`，在依赖提示中选 **Install requirements**。遇到 IDE 没显示提示，可在 Python Packages 搜索要用的库，点击版本列表选择与该文件相同的版本。
3. 如果已使用 uv，在 Add Local Interpreter 中选 uv 并关联现有工程，使用项目 `uv.lock` 同步。在安装过程中选择一种方式维护同一个环境即可。
4. 右键运行下面的检查脚本。示例中的版本来自本书配套清单，换项目要和自己的清单核对。

<<< @/../examples/engineering/e02_environment.py [engineering/e02_environment.py]

## 看懂检查结果

`sys.executable` 给出解释器位置。`version` 按分发包名查元数据，不要求你先导入它。若只有某个包缺失，先看当前项目解释器的包列表。若所有包都缺失，先核对运行配置。压缩包只包含源码和依赖清单，首次安装需要访问包源。

## 同一个项目，为什么运行测试和启动脚本看到不同的包

PyCharm 有项目解释器，也有针对单个运行配置的选择。先在出错的脚本顶部加一段诊断，再在测试函数里放入同一段。Debug 时可以直接在 Variables 面板里对照，不必把本机路径发给其他人。

```python
import sys
from importlib.util import find_spec

spec = find_spec("httpx")
print(sys.executable)
print(sys.version_info[:2])
print("使用 venv", sys.prefix != sys.base_prefix)
print(spec.origin if spec else "找不到 httpx")
```

对于本项目的 Python 3.12 venv，预期第二行是 `(3, 12)`，第三行显示 `True`。第四行应指向该环境安装的 HTTPX 包。最后两行只说明环境特征和解析位置，不能证明整个依赖树都兼容。

| 观察 | 下一步操作 |
|---|---|
| 脚本运行成功，测试找不到包，两边解释器路径不同 | 在 **Run → Edit Configurations** 分别检查脚本和 pytest 的解释器 |
| 两边解释器一致，导入却指向自己的 `httpx.py` | 给同名文件换名，再启动一个新进程检查 |
| 两边都找不到包 | 确认打开的是含清单的根目录，给这个环境安装或同步依赖 |
| 直接运行可以，作为包导入却失败 | 检查模块查找路径和[源码布局](./layout)，不要在每个文件里手动追加路径 |

## 选一条安装路线并确认结果

用 venv 和 pip 时，普通项目依赖来自 `requirements.txt`，只装一个顶层包容易漏掉其他直接依赖。用 uv 维护项目时，先核对 `pyproject.toml` 的 Python 范围，再按 `uv.lock` 同步环境。同步可能移除环境中未被当前依赖集合选中的包。若同一个环境还借给其他项目使用，换成独立环境再同步。

本书把向量检索的附加依赖放在可选组中，因此基础环境能运行 HTTPX，未必能运行需要额外推理库的实验。先用[锁文件对照](./dependencies)找出差异，再决定是否安装对应的选修组。

::: details 自测 · 两个项目都显示 Python 3.12，为什么只有一个能导入 pytest？
3.12 说明语言版本相同。不同的虚拟环境有各自的安装目录。比较两边 `sys.executable` 的完整路径和 `version("pytest")` 的结果，才能判断是否共用环境。
:::

## 自己动手

先在 PyCharm 运行一次 `e02_environment.py`，保留报告。修改下方包名后，比较前五行依赖是否受到影响。

在包列表追加 `"python-multipart"` 和 `"definitely-missing-demo"`。检查程序是否能在缺包时继续。

::: details 展开参考解法与验收结果
前者是处理文件上传用的依赖，完整安装后应显示版本。后者是刻意构造的缺失包，会进入 `PackageNotFoundError` 分支。该异常限于查询元数据失败，别把业务代码所有的 `ImportError` 都归为“需要重装”。
:::

延伸阅读 · [PyCharm 包管理](https://www.jetbrains.com/help/pycharm/installing-uninstalling-and-upgrading-packages.html)
