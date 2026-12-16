# 配置与环境变量

模型地址、超时秒数和批大小都会随环境变化。把它们收拢到一个设置对象，启动时先校验一次，业务函数就可以只接收已经确认过的值。

## 用运行配置覆盖默认值

<<< @/../examples/engineering/e06_settings.py [engineering/e06_settings.py]

第一次运行应看到 `4 3.0 False`。进入 PyCharm 的 Run → Edit Configurations，选本文件，在 Environment variables 编辑窗口新增 `SHELF_BATCH_SIZE`，值为 `8`，重新运行。类中字段名配合 `env_prefix` 会对应到这条环境变量。

## 用文件保存本地设置

想让多个运行配置共享参数，可以在当前示例旁新建 `.env`，保存下面两行。确保是在 `engineering` 目录中，而非根目录。

```dotenv
SHELF_BATCH_SIZE=6
SHELF_TIMEOUT=2.5
```

普通字段默认按构造参数、进程环境、dotenv 文件、字段默认值的顺序读取。因此已有环境变量 8 时，文件里的 6 不会生效。路径从当前源文件推导，不依赖 PyCharm 的工作目录。

`SecretStr` 会隐藏默认展示的密钥内容。调用 `get_secret_value()` 能取得原文，所以不要把解开的值写入日志。本实验没有真实外部调用，无需提供密钥。

## 自己动手

把 `SHELF_BATCH_SIZE` 改成 0，观察脚本还是否会进入打印逻辑。测试后移除该变量。

::: details 展开参考解法与验收结果
实例化时就会触发 `ValidationError`，错误路径包含 `batch_size`。比在第一个请求中才发现批量参数无效更易定位。若修改后没有变化，确认配置属于当前脚本并重新启动进程。
:::

延伸阅读 · [环境变量与设置](https://docs.pydantic.dev/latest/concepts/pydantic_settings/)
