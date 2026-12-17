# 锁定依赖与版本排查

“安装最新版”会让昨天跑过的教程今天出现完全不同的行为。以这套课程为例，Pydantic 的主版本会影响模型校验 API，HTTPX 和测试客户端的兼容性会影响集成测试。

## 两台机器都符合版本范围，为什么行为还会不同

项目要求 `pydantic>=2.12,<3`。只看这一行，2.12.5 和 2.14.4 都符合条件。当前安装清单进一步固定了这一组版本，以下是其中三行。

```text [依赖清单]
pydantic==2.14.4
pydantic-core==2.50.5
    # via pydantic
```

第一行是应用直接选用的库，第二行是它用来执行校验的依赖。类似排查 Maven 的传递依赖，先找谁引入了它，再看最终用的是哪个版本。单独改第二行可能让两者不兼容。

## 读项目的依赖声明

<<< @/../examples/pyproject.toml [pyproject.toml]

`>=2.12,<3` 允许解析器在这个范围中选出满足所有依赖约束的版本。`uv.lock` 记录一次具体求解的结果。配套的 `requirements.txt` 是从这次结果导出的安装清单，`==` 后面是完整版本号。把它们类比成“声明约束”和“复现实验环境”会比简单地把三个文件都当成 pom 更准确。

## 验证版本和导入位置

<<< @/../examples/engineering/e03_dependencies.py [engineering/e03_dependencies.py]

```text
pydantic 2.14.4 …/site-packages/pydantic/__init__.py
pydantic-settings 2.16.4 …/site-packages/pydantic_settings/__init__.py
```

这里省略了环境路径前缀。每行有两条独立证据，`version` 从安装记录取版本，`module.__file__` 从已经加载的模块取路径。只有后者能直接告诉你当前导入的代码来自哪里。

同一个库的发行名可能带短横线，Python 导入名则常用下划线。`pydantic-settings` 对应 `pydantic_settings`。如果版本看着正常，`__file__` 却落在自己写的 `pydantic.py`，先重命名冲突文件，再重新运行。

## 升级时的最小实验

先在独立环境重现旧结果。只改一个直接依赖，重新解析并读锁文件差异，再运行校验、接口和上传测试。确认通过后同步安装清单。项目只把实际跑过的 3.12 作为教学基线。换 Python 小版本时先验证依赖能安装。

::: details 自测 · 把声明放宽到允许更高版本，会立即改变已运行服务中的库吗？
不会。声明影响下一次依赖解析。还要核对锁文件、实际安装的版本和服务进程的启动环境。已经导入的模块也不会因编辑清单自动替换。
:::

## 自己动手

用 PyCharm 运行 `e03_dependencies.py`，按住 Ctrl 点击两个导入名，观察跳转目录和报告中的包目录是否一致。

找出当前工程中谁依赖 `pydantic-core`，然后用 `version("pydantic-core")` 查看运行时版本。

::: details 展开参考解法与验收结果
在 `requirements.txt` 中搜索 `pydantic-core==`，紧跟的 `via` 注释显示来源。它是 Pydantic 的底层依赖，升级时让解析器计算兼容组合。若显示的版本和清单不同，先确认解释器再排查安装。
:::

延伸阅读 · [uv 项目与锁文件](https://docs.astral.sh/uv/concepts/projects/layout/)
