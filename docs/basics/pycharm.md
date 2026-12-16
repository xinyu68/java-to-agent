# PyCharm、解释器与虚拟环境

PyCharm 负责编辑和调试，真正运行程序的是它选中的解释器。可以把它类比为 IDEA 的 Project SDK，同时还要考虑这个解释器能在哪些目录找到第三方包。

## 验证实际运行环境

<<< @/../examples/basics/b02_pycharm.py [basics/b02_pycharm.py]

假设工程叫 `notes`，用项目里的虚拟环境运行，工作目录选项目根目录。下面省略了路径前缀，版本末位也可能不同。

```text
3.12.13
…/notes/.venv/Scripts/python.exe
True
…/notes
…/notes/basics
```

一次运行由三项选择决定。解释器决定 Python 版本和能导入哪些包，脚本决定从哪份代码开始执行，工作目录决定相对路径从哪里算起。最后两行允许不同。

`sys.prefix` 是当前环境目录，`sys.base_prefix` 是基础 Python 的安装目录。标准 venv 中两者不同，所以第三行是 `True`。这个值只能证明用了虚拟环境。假如第二行显示的是另一个项目的 `.venv`，依赖依然可能找不到。

::: details 自测 · 能导入库，读取 data/guide.md 却报错，先查哪一行？
先查第四行。工作目录如果是 `notes`，程序会寻找 `notes/data/guide.md`，而样本在 `notes/basics/data/guide.md`。用脚本目录拼接路径就能摆脱启动位置的影响。
:::

## 从零配置一次

1. 先确认系统中有 Python 3.12。尚未安装时，在 PyCharm 添加解释器窗口选择可下载的 3.12，或用 [Python 官方安装程序](https://www.python.org/downloads/) 安装有安装器的 3.12 版本。
2. [下载配套工程](/workshop.zip)，解压并打开含 `pyproject.toml` 的目录。在 Settings 搜索 **Python Interpreter**，选 **Add Interpreter → Add Local Interpreter**。不同版本菜单可能写成“添加本地解释器”。
3. 新建 Virtualenv，位置选项目下的 `.venv`，基础解释器选 3.12，保留独立的包目录。已有环境可选 Windows 的 `Scripts/python.exe`，macOS 和 Linux 选 `bin/python`。
4. 右键 `basics/b02_pycharm.py` 选 **Run**。如果已有运行配置，在 **Run → Edit Configurations** 检查该脚本的解释器是否使用 Project Default。

## 在 PyCharm 安装课程依赖

基础篇可以先跳过这步。进入工程化篇前，打开根目录 `requirements.txt`，点击编辑器提示里的 **Install requirements**，确认使用刚才的环境。若没有提示，打开 **Python Packages**，搜索并安装本章需要的包，版本与文件右边的 `==` 一致。已有 uv 的读者也可以选择 PyCharm 的 uv 环境，读取 `pyproject.toml` 和 `uv.lock`。

遇到 `ModuleNotFoundError`，先在报错的运行配置里打印 `sys.executable`，再和安装包的环境比较。重新安装整个 IDE 很少能解决解释器错配。

## 自己动手

右键 `basics/b02_pycharm.py` 选择 **Run**，在 **Run → Edit Configurations** 里找到刚才生成的配置。记下五行输出。

在运行配置里把 Working directory 改为项目根目录，再改成 `basics`，分别 Debug 一次。

::: details 展开参考解法与验收结果
脚本文件的目录保持为 `basics`。只有 `Path.cwd()` 随工作目录改变。读取课程随附文件时，使用 `Path(__file__).resolve().parent` 作基准，在两个配置中都能找到同一份数据。
:::

延伸阅读 · [PyCharm 虚拟环境](https://www.jetbrains.com/help/pycharm/creating-virtual-environment.html)
