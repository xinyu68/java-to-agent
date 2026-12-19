# 配置与环境变量

模型地址、超时秒数和批大小都会随环境变化。把它们收拢到一个设置对象，启动时先校验一次，业务函数就可以只接收已经确认过的值。

## 用运行配置覆盖默认值

<<< @/../examples/engineering/e06_settings.py [engineering/e06_settings.py]

没有外部配置时会打印 `4 3.0 False`。三列分别是批大小、超时秒数和是否提供了令牌。`env_prefix` 与字段名组合后，`batch_size` 对应环境变量 `SHELF_BATCH_SIZE`。

## 用文件保存本地设置

想让多个运行配置共享参数，可以在当前示例旁新建 `.env`，保存下面两行。确保是在 `engineering` 目录中，而非根目录。

```dotenv
SHELF_BATCH_SIZE=6
SHELF_TIMEOUT=2.5
```

普通字段默认按构造参数、进程环境、dotenv 文件、字段默认值的顺序读取。因此已有环境变量 8 时，文件里的 6 不会生效。路径从当前源文件推导，不依赖 PyCharm 的工作目录。

`SecretStr` 会隐藏默认展示的密钥内容。调用 `get_secret_value()` 能取得原文，所以不要把解开的值写入日志。本实验没有真实外部调用，无需提供密钥。

## 哪个值最后生效

假设始终没有配置令牌。按行逐步增加来源，每次都重新创建一个设置对象。

| 可用的配置 | 打印结果 |
|---|---|
| 只有类中的默认值 | `4 3.0 False` |
| 加入上面两行文件配置 | `6 2.5 False` |
| 再设置进程变量 `SHELF_BATCH_SIZE=8` | `8 2.5 False` |
| 最后用 `Settings(batch_size=12)` 创建对象 | `12 2.5 False` |

优先级逐个字段计算。最后一行即使构造参数赢得了批大小，超时仍从文件读取。

## 同一段代码在开发、测试环境为什么读到不同值

给 `batch_size` 安排五个候选值。下面采用 BaseSettings 默认来源顺序，没有自定义来源或启用命令行解析。每一行都在上一行基础上移除一个来源，重新创建 `Settings` 实例。

| 操作 | 最终值 | 来源 |
|---|---:|---|
| 显式传 `batch_size=2`，其余来源全在 | 2 | 构造参数 |
| 去掉构造参数，PyCharm 运行配置里有 `SHELF_BATCH_SIZE=6` | 6 | 进程环境 |
| 去掉环境变量，测试文件里有 `SHELF_BATCH_SIZE=8` | 8 | dotenv 文件 |
| 关闭文件读取，另有配置好的 secrets 目录，文件内容为 10 | 10 | secrets 文件 |
| 不配置 secrets 目录 | 4 | 字段默认值 |

在脚本旁创建 `.env.test`，写入 `SHELF_BATCH_SIZE=8`。把以下代码加到配置类之后。在 PyCharm 中分别设置、移除运行配置中的变量，再各运行一次。不要在真实项目里放入测试密钥。

```python
test_file = Path(__file__).with_name(".env.test")
if not test_file.is_file():
    raise FileNotFoundError(test_file.name)
print(Settings(_env_file=test_file).batch_size)
print(Settings(_env_file=None).batch_size)
```

假设没有其他来源，设置环境变量时得到 `6、6`，移除后得到 `8、4`。显式选择文件会替代类中配置的文件。若生产环境只接受平台注入，可以传 `_env_file=None`，同时检查必填项，不要在环境名拼错时偷偷回退到开发环境。

::: details 故障推演 · 测试文件里是 8，为什么仍报超过 32？
先看进程是否继承了值为 64 的同名环境变量。优先级高的值被选中后，校验失败会抛错，不会再找下一个较小的值。排查时只记录环境名、文件名及非敏感字段。SecretStr 能遮蔽常规显示，无法保护已调用 `get_secret_value()` 的明文。避免打印整个环境或把实际密钥写入仓库。
:::

[配置来源优先级与定制](https://docs.pydantic.dev/latest/concepts/pydantic_settings/)

::: details 自测 · 进程里的批大小是 40，文件里是合法的 6，会自动回退吗？
不会。先按优先级选中 40，再校验它是否在 1 到 32 之间。校验失败会阻止创建对象，这能让部署时的错误尽早暴露。
:::

## 自己动手

用 PyCharm 运行 `e06_settings.py`，再按上表添加文件。进入 Run → Edit Configurations，选中这个脚本，在 Environment variables 里填入 `SHELF_BATCH_SIZE` 和值 `8`，重新运行。

把 `SHELF_BATCH_SIZE` 改成 0，观察脚本还是否会进入打印逻辑。测试后移除该变量。

::: details 展开参考解法与验收结果
实例化时就会触发 `ValidationError`，错误路径包含 `batch_size`。比在第一个请求中才发现批量参数无效更易定位。若修改后没有变化，确认配置属于当前脚本并重新启动进程。
:::

延伸阅读 · [环境变量与设置](https://docs.pydantic.dev/latest/concepts/pydantic_settings/)
