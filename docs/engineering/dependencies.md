# 锁定依赖与版本排查

“安装最新版”会让昨天跑过的教程今天出现完全不同的行为。以这套课程为例，Pydantic 的主版本会影响模型校验 API，HTTPX 和测试客户端的兼容性会影响集成测试。

## 读项目的依赖声明

<<< @/../examples/pyproject.toml [pyproject.toml]

`>=2.12,<3` 允许解析器在这个范围中选出满足所有依赖约束的版本。`uv.lock` 记录一次具体求解的结果。配套的 `requirements.txt` 是从这次结果导出的安装清单，`==` 后面是完整版本号。把它们类比成“声明约束”和“复现实验环境”会比简单地把三个文件都当成 pom 更准确。

## 验证版本和导入位置

<<< @/../examples/engineering/e03_dependencies.py [engineering/e03_dependencies.py]

同一个库的发行名可能带短横线，Python 导入名则常用下划线。`pydantic-settings` 对应 `pydantic_settings`。如果版本看着正常，`__file__` 却落在自己写的 `pydantic.py`，先重命名冲突文件，再重新运行。

## 升级时的最小实验

先在独立环境重现旧结果。只改一个直接依赖，重新解析并读锁文件差异，再运行校验、接口和上传测试。确认通过后同步安装清单。项目只把实际跑过的 3.12 作为教学基线。换 Python 小版本时先验证依赖能安装。

## 自己动手

找出当前工程中谁依赖 `pydantic-core`，然后用 `version("pydantic-core")` 查看运行时版本。

::: details 展开参考解法与验收结果
在 `requirements.txt` 中搜索 `pydantic-core==`，紧跟的 `via` 注释显示来源。它是 Pydantic 的底层依赖，升级时让解析器计算兼容组合。若显示的版本和清单不同，先确认解释器再排查安装。
:::

延伸阅读 · [uv 项目与锁文件](https://docs.astral.sh/uv/concepts/projects/layout/)
