# PyCharm、解释器与虚拟环境

PyCharm 负责编辑和调试，真正运行程序的是它选中的解释器。可以把它类比为 IDEA 的 Project SDK，同时还要考虑这个解释器能在哪些目录找到第三方包。

## 从零配置一次

1. 先确认系统中有 Python 3.12。尚未安装时，在 PyCharm 添加解释器窗口选择可下载的 3.12，或用 [Python 官方安装程序](https://www.python.org/downloads/) 安装有安装器的 3.12 版本。
2. [下载配套工程](/workshop.zip)，解压并打开含 `pyproject.toml` 的目录。在 Settings 搜索 **Python Interpreter**，选 **Add Interpreter → Add Local Interpreter**。不同版本菜单可能写成“添加本地解释器”。
3. 新建 Virtualenv，位置选项目下的 `.venv`，基础解释器选 3.12，保留独立的包目录。已有环境可选 Windows 的 `Scripts/python.exe`，macOS 和 Linux 选 `bin/python`。
4. 右键下面的文件选 **Run**。如果已有运行配置，在 **Run → Edit Configurations** 检查该脚本的解释器是否使用 Project Default。

## 验证实际运行环境

<<< @/../examples/basics/b02_pycharm.py [basics/b02_pycharm.py]

第一行显示 3.12 的小版本。第二行应该指向你刚选的环境。标准 venv 下第三行是 `True`，因为环境前缀与基础安装不同。最后两行分别是进程工作目录和源文件目录，两者允许不同。

## 在 PyCharm 安装课程依赖

基础篇可以先跳过这步。进入工程化篇前，打开根目录 `requirements.txt`，点击编辑器提示里的 **Install requirements**，确认使用刚才的环境。若没有提示，打开 **Python Packages**，搜索并安装本章需要的包，版本与文件右边的 `==` 一致。已有 uv 的读者也可以选择 PyCharm 的 uv 环境，读取 `pyproject.toml` 和 `uv.lock`。

遇到 `ModuleNotFoundError`，先在报错的运行配置里打印 `sys.executable`，再和安装包的环境比较。重新安装整个 IDE 很少能解决解释器错配。

## 自己动手

在运行配置里把 Working directory 改为项目根目录，再改成 `basics`，分别 Debug 一次。

::: details 展开参考解法与验收结果
脚本文件的目录保持为 `basics`。只有 `Path.cwd()` 随工作目录改变。读取课程随附文件时，使用 `Path(__file__).resolve().parent` 作基准，在两个配置中都能找到同一份数据。
:::

延伸阅读 · [PyCharm 虚拟环境](https://www.jetbrains.com/help/pycharm/creating-virtual-environment.html)
