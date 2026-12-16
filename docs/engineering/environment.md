# venv、pip、uv 与项目配置

同一个项目在同事电脑上导入失败，通常要分开确认三件事。哪个解释器正在执行，包安装到了哪里，项目声明需要什么版本。

## 把四个名字放回工作流

| 名称 | 用途 | 在哪里看 |
|---|---|---|
| venv | 创建隔离环境 | PyCharm 的项目解释器 |
| pip | 向选定环境安装包 | Python Packages 与依赖安装提示 |
| pyproject.toml | 声明项目、直接依赖和工具配置 | 示例工程根目录 |
| uv | 解析依赖、创建环境、按锁文件同步 | 选用 uv 的项目解释器 |

## 按 PyCharm 操作

1. 用 File → Open 打开解压后含 `pyproject.toml` 的工程。进 Settings → Python Interpreter，确认解释器为项目独立的 Python 3.12。
2. 用普通 venv 时，打开 `requirements.txt`，在依赖提示中选 **Install requirements**。遇到 IDE 没显示提示，可在 Python Packages 搜索要用的库，点击版本列表选择与该文件相同的版本。
3. 如果已使用 uv，在 Add Local Interpreter 中选 uv 并关联现有工程，使用项目 `uv.lock` 同步。在安装过程中选择一种方式维护同一个环境即可。
4. 右键运行下面的检查脚本。用部署方式安装和用编辑器安装，最后都应该让这里能看到同一份依赖。

<<< @/../examples/engineering/e02_environment.py [engineering/e02_environment.py]

## 看懂检查结果

`sys.executable` 给出解释器位置。`version` 按分发包名查元数据，不要求你先导入它。若只有某个包缺失，先看当前项目解释器的包列表。若所有包都缺失，先核对运行配置。压缩包只包含源码和依赖清单，首次安装需要访问包源。

## 自己动手

在包列表追加 `"python-multipart"` 和 `"definitely-missing-demo"`。检查程序是否能在缺包时继续。

::: details 展开参考解法与验收结果
前者是处理文件上传用的依赖，完整安装后应显示版本。后者是刻意构造的缺失包，会进入 `PackageNotFoundError` 分支。该异常限于查询元数据失败，别把业务代码所有的 `ImportError` 都归为“需要重装”。
:::

延伸阅读 · [PyCharm 包管理](https://www.jetbrains.com/help/pycharm/installing-uninstalling-and-upgrading-packages.html)
