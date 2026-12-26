# 在 PyCharm 中运行 Python

只阅读网页时，可以直接进入[变量、类型与基本运算](./objects)。本页介绍有电脑时，怎样让 PyCharm 运行网页里的一段代码。基础篇使用 Python 3.12，运行开头的例子不需要下载配套工程，也不需要安装第三方包。

## 已经有 Python 项目

在 PyCharm 左侧的 **Project（项目）** 窗口，右键项目目录，选择 **New → Python File**，名称填 `hello`。PyCharm 会创建 `hello.py`。`.py` 是 Python 源文件的扩展名。

下面是这个文件的全部内容。

```python [hello.py]
print("你好")
print("2 + 3")
print(2 + 3)
```

右键代码所在的编辑区域，选择 **Run 'hello'（运行）**。下方的 **Run（运行）** 窗口会显示这三行。

```text
你好
2 + 3
5
```

有时上方还有一行很长的文件路径，下方还有 `Process finished with exit code 0`。它们是 PyCharm 显示的启动信息和退出状态。`0` 表示这次进程正常结束。上面三行才是 `print` 输出的内容。

**怎样确认运行的是当前文件？** 右键菜单中的 `hello` 与文件名对应。工具栏的绿色三角有时仍指向上次运行的文件，所以打开新文件后，从编辑区右键运行最直观。

<a id="从零配置一次"></a>

## 第一次使用 PyCharm

PyCharm 是编辑器和开发环境，真正执行 `.py` 文件的是 **Python 解释器**。同一台电脑可以有多个 Python 版本，一个项目通常选其中一个。熟悉 IntelliJ IDEA 的话，这一步类似于给项目选 JDK。

| 位置 | 选择 | 作用 |
|---|---|---|
| 欢迎页 | **New Project**。已有项目时入口在 **File → New Project** | 新建一个存放代码的目录 |
| 项目类型 | **Pure Python** | 创建普通 Python 项目 |
| 环境 | **Project venv** | 给这个项目单独准备一个环境 |
| Python 版本或基础解释器 | **Python 3.12** | 选择实际运行代码的版本 |
| 创建 | **Create** | 创建完成后，左侧能看到项目目录 |

不同版本的 PyCharm 菜单文字略有差异。环境一栏可能预选了 `uv`，上表采用 `Project venv`。已经安装 Python 3.12 但没有被发现时，可在下面的解释器设置里选择本机已有的 Python。

::: details 版本列表里找不到 Python 3.12
优先使用当前系统或环境管理工具提供的较新 3.12 补丁版。如果创建窗口提供下载选项，先看清版本号。Python 官网首页的默认下载可能属于其他版本。

Windows 上可从[官方发行列表](https://www.python.org/downloads/windows/)查找对应版本。`Windows installer (64-bit)` 适用于常见的 x64 电脑。3.12 系列中，[3.12.10 的 Files 区域](https://www.python.org/downloads/release/python-31210/#files)仍提供传统安装程序。后续的安全修复版可能只提供源码，`3.12.10` 并非最新补丁版。已有更新的 3.12 环境可以直接使用。
:::

项目创建好之后，文件的创建位置、运行按钮和输出窗口都和[上面的 hello.py](#已经有-python-项目)相同。

## 虚拟环境解决什么问题

假设同一台电脑上有两个项目。旧项目依赖某个库的第 1 版，新项目要用第 2 版。把它们装到同一个地方，升级一个项目用的库，另一个项目可能就无法启动了。

**虚拟环境**让每个项目有自己安装第三方库的位置。PyCharm 通常把它放在项目中的 `.venv` 目录里。代码文件放在项目目录，和 `.venv` 平级即可。

```text [项目目录示意]
notes/
├── .venv/
└── hello.py
```

上面的 `notes` 只是项目名。即使两个项目都显示 Python 3.12，只要所选的 `.venv` 不同，其中安装的库就可能不同。前面的 `print` 是 Python 自带的，选好解释器就能运行。

## 已有项目如何选择解释器

在 **Settings（设置）** 里搜索 **Python Interpreter**。当前选项会显示 Python 版本和解释器位置。

- **项目已有虚拟环境**。通过 **Add Interpreter → Add Local Interpreter** 选择已有环境。Windows 上通常指向 `.venv/Scripts/python.exe`，macOS 和 Linux 通常指向 `.venv/bin/python`。
- **项目没有虚拟环境**。在同一个入口选择新建 **Virtualenv**，基础解释器选 Python 3.12，环境目录放在项目的 `.venv` 下。
- **项目设置正确，运行时版本却不对**。在 **Run → Edit Configurations** 查看该文件的运行配置。若它单独指定了其他解释器，选择项目默认解释器或选回相同的环境。

这三个入口分别对应“选已有环境”“建新环境”和“纠正某次运行”。只要当前文件能按预期运行，就可以接着读[下一章](./objects)。

## 打开配套工程时再看

[下载示例工程](/workshop.zip)后解压，在 **File → Open** 里打开 `document-workshop`。如果拿到的是教程源码，对应的是 `examples` 目录。正确的项目目录里能直接看到 `basics` 和 `requirements.txt`。

网页代码窗口上方如有 `basics/b01_first.py`，就是相对于项目目录的文件名。一页可能分段介绍同一文件。右键运行完整文件时，各段结果会按文件顺序连续出现。

<a id="在-pycharm-安装课程依赖"></a>

::: details 进入工程化篇后，怎样安装 requirements.txt 中的依赖？
`requirements.txt` 列出配套工程用到的第三方库及版本。确认解释器属于当前项目后，在编辑器中打开这个文件。如果出现 **Install requirements**，点击即可安装到当前环境。没有出现提示时，可在 **Python Packages** 窗口按章节需要搜索包名、选择清单中 `==` 后面的版本并安装。

遇到 `ModuleNotFoundError`，说明这次运行没能找到所需模块。若是已安装的第三方库，先核对安装位置和实际运行的解释器是否一致。更完整的说明见[依赖管理](../engineering/dependencies)。
:::

<a id="验证实际运行环境"></a>

::: details 已经有工程，怎样看懂 b02_pycharm.py 的五行输出？
`basics/b02_pycharm.py` 是一个现成的诊断脚本。它只显示环境信息，下表可以直接用来对照。下面假设工程名为 `notes`，运行配置把工作目录设在工程根目录，路径省略了前缀。

```text [Windows 环境示例，具体路径和补丁版本会不同]
3.12.13
…/notes/.venv/Scripts/python.exe
True
…/notes
…/notes/basics
```

| 行 | 含义 | 排查时看什么 |
|---|---|---|
| 1 | Python 版本 | 前两段是否为 3.12 |
| 2 | `sys.executable`，正在执行代码的解释器路径 | 是否与安装第三方包的项目环境一致 |
| 3 | 当前环境与基础环境的位置是否不同 | 标准 venv 中通常为 `True`，它不能说明选对了项目 |
| 4 | 工作目录 | 用相对路径读取文件时，从这里开始找 |
| 5 | 脚本目录 | 当前 `.py` 文件实际放在哪里 |

例如，工作目录为 `notes` 时，相对路径 `data/guide.md` 会指向 `notes/data/guide.md`。如果工作目录是 `notes/basics`，相同写法就指向 `notes/basics/data/guide.md`。两次启动运行的脚本可以完全相同。详见[路径与文件](./files)。
:::

延伸阅读 · [PyCharm 创建并运行项目](https://www.jetbrains.com/help/pycharm/creating-and-running-your-first-python-project.html) · [解释器设置](https://www.jetbrains.com/help/pycharm/configuring-python-interpreter.html) · [虚拟环境](https://www.jetbrains.com/help/pycharm/creating-virtual-environment.html)
