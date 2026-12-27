# 配置与环境变量

导入服务一次处理 4 份文档，等待外部服务最多 3 秒。测试环境希望批量调到 8，超时改成 2.5 秒。算法一样，只有这两个参数不同。把它们集中写成一份**配置**，启动时决定取值，业务代码就可以只关心如何导入。

## 进程收到的其实是字符串

进程是正在运行的程序。操作系统可以在程序启动时给它一组按名字查找的字符串，叫作**环境变量**。Python 标准库的 `os.environ` 就像一份可按键取值的字典。以下用普通字典展示程序收到的内容，不读取本机环境。

```python
env = {"SHELF_BATCH_SIZE": "8", "SHELF_TIMEOUT": "2.5"}

raw = env["SHELF_BATCH_SIZE"]
print(repr(raw), raw * 2)
print(int(raw) * 2)
print(float(env["SHELF_TIMEOUT"]) + 1)
```

```text
'8' 88
16
3.5
```

如果把这些转换放在业务函数中，每个使用批大小的地方都得知道变量名、类型、默认值和允许范围。更合适的位置是应用启动的入口，读取成功后只向后传递整数和浮点数。

## 用运行配置覆盖默认值

Pydantic 2 把读取设置的能力放在单独的第三方包 `pydantic-settings` 里。项目依赖中使用连字符，Python 导入名是带下划线的 `pydantic_settings`。

- `BaseSettings` 在模型能力之外增加了读取配置来源的功能。创建 `Settings()` 时，字段可以从进程环境取值。
- `SettingsConfigDict(env_prefix="SHELF_")` 给变量名加上前缀。按这里默认的不区分大小写的匹配方式，`batch_size` 对应 `SHELF_BATCH_SIZE`。前缀能减少与其他应用撞名的机会。
- `Field(default=4, ge=1, le=32)` 表示默认值 4，允许 1 到 32，包含两个端点。`gt=0` 只接受大于 0 的数。

示例里还有一行专门用来模拟环境。`patch` 取自标准库 `unittest.mock`，`with patch("os.environ", 字典)` 让这个代码块中的配置读取看到指定的字典，退出时恢复原来的引用。它只用于独立演示，实际应用直接创建 `Settings()` 即可。

```python
from unittest.mock import patch

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SHELF_")
    batch_size: int = Field(default=4, ge=1, le=32)
    timeout: float = Field(default=3.0, gt=0)


with patch("os.environ", {}) as env:
    first = Settings()
    print(first.batch_size, first.timeout)

    env["SHELF_BATCH_SIZE"] = "8"
    second = Settings()
    print(second.batch_size, second.timeout)
    print(first.batch_size)
```

```text
4 3.0
8 3.0
4
```

第一份设置读取时没有环境变量，第二份读取时多了一个字符串 `"8"`，Pydantic 将它转成整数。没有提供超时值，两次都得到 `3.0`。最后一行说明已经创建的对象仍然保留原来的值。

在 PyCharm 中，当前脚本的 **Run → Edit Configurations → Environment variables** 就是可以传入 `SHELF_BATCH_SIZE=8` 的地方。它影响下一次按这个配置启动的进程。上面的示例固定模拟了两种环境，因此无论电脑怎样设置，读到的输出都一样。

## 用文件保存本地设置

一个应用有多项配置时，经常把它们放在一个叫 `.env` 的纯文本文件中。每一行写一个变量名和它的值。下面就是完整的示例文件内容。

```text [.env 示例]
SHELF_BATCH_SIZE=6
SHELF_TIMEOUT=2.5
```

文件放在哪里也属于配置的一部分。相对路径 `".env"` 是相对于程序的工作目录查找的。工作目录可以随着 PyCharm 的运行配置而改变。如果约定文件在配置模块旁边，`Path(__file__).with_name(".env")` 就能从当前脚本的文件路径推导出同目录下的文件名。

有两种常用的指定方式。

| 写法 | 影响范围 |
| --- | --- |
| 在 `SettingsConfigDict` 中写 `env_file=Path(__file__).with_name(".env")` | 同一个类的实例默认使用这份文件 |
| 创建对象时写 `Settings(_env_file=test_file)` | 这次创建选择测试文件，替代类中指定的文件 |
| 创建对象时写 `Settings(_env_file=None)` | 这次关闭 dotenv 文件读取，进程环境等来源仍然生效 |

`_env_file` 参数开头的下划线是这个设置库约定的写法，用来区分读取选项和实际配置字段。下面用临时文件来对比。`TemporaryDirectory()` 进入 `with` 时提供一个临时目录路径，退出时清理。本例不会查找项目里的 `.env`。

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SHELF_", env_file_encoding="utf-8")
    batch_size: int = 4
    timeout: float = 3.0


with TemporaryDirectory() as folder, patch("os.environ", {}):
    test_file = Path(folder) / ".env.test"
    test_file.write_text("SHELF_BATCH_SIZE=6\nSHELF_TIMEOUT=2.5\n", encoding="utf-8")
    test = Settings(_env_file=test_file)
    plain = Settings(_env_file=None)
    print(test.batch_size, test.timeout)
    print(plain.batch_size, plain.timeout)
```

```text
6 2.5
4 3.0
```

`with` 后面用逗号把两个上下文管理器放在一起，等价于嵌套两层 `with`。`\n` 在写入时变成换行，临时文件实际含有两行。第一次读取找到了它们，第二次关闭文件读取，又回到了类里的默认值。

## 哪个值最后生效

假设文件里写着批大小 6、超时 2.5，进程环境只传了批大小 8，代码又显式写了 `Settings(batch_size=12)`。结果是 `12` 和 `2.5`。高优先级的来源只覆盖它提供的字段，所以文件中的超时依然有效。

使用 `BaseSettings` 的默认来源顺序、没有开启命令行解析、没有定制来源时，本例这些普通字段的优先级从高到低如下。

| 顺序 | 来源 | 批大小的候选值 |
| --- | --- | --- |
| 1 | 创建对象时传入的参数 | `12` |
| 2 | 当前进程的环境变量 | `"8"` |
| 3 | 指定的 dotenv 文件 | `"6"` |
| 4 | 指定的 secrets 目录 | 文件内容 `"10"` |
| 5 | 字段默认值 | `4` |

secrets 目录是一种把配置拆成多个小文件的做法。文件名表示变量名，文件内容表示值。这里用普通数字 10 就能看出它的优先级，无需任何真实凭据。

## 同一段代码在开发、测试环境为什么读到不同值

下面这份程序从最低优先级的默认值开始，逐步增加来源。`_secrets_dir` 指出刚才提到的目录。程序每次都重新创建设置对象，`show` 只输出来源标签、批大小和超时。末尾专门模拟一次高优先级输入不合法的情况。

<<< @/../examples/engineering/e06_priority.py [engineering/e06_priority.py]

```text
默认 4 3.0
目录 10 3.0
文件 6 2.5
环境 8 2.5
参数 12 2.5
关闭文件 8 3.0
('batch_size',) less_than_equal
```

前五行里批大小依次变化，超时只在加入文件时变成 `2.5`。第六行关闭文件读取，环境里的 `8` 依然存在，超时又变回 `3.0`。

最后一行为什么报错？文件里明明有合法的 6，但环境变量给了 64。程序先选中优先级更高的 64，再检查是否小于或等于 32。失败时直接抛出 `ValidationError`，不会自动回退到 6。这让错误在启动时就暴露出来了。

排查时可以沿表格从上往下看。先确认创建对象时有没有直接传值，再核对**当前进程**使用的运行配置，然后确认实际选择的文件及工作目录。只记录必要的非敏感字段，不需要打印整个环境。

## 令牌应该怎样展示

访问外部服务可能需要令牌。Pydantic 的 `SecretStr` 能让非空令牌在常规字符串展示时变成星号。下面只使用虚构的占位文本。

```python
from pydantic import SecretStr

token = SecretStr("example-only")
print(str(token))
print(token is not None)
```

```text
**********
True
```

真实设置类里可以声明 `token: SecretStr | None = None`，用 `settings.token is not None` 判断是否提供。星号只是显示时的遮蔽。`get_secret_value()` 仍然能取到原文，使用它的地方应限制在确实需要凭据的调用处。真实令牌、含令牌的配置文件、原始环境和完整异常输入都不应进入仓库或日志。

下一页 [日志与异常现场](./logging) 从一次失败的批量导入开始，看看哪些信息对定位问题真正有帮助。

参考资料 · [Pydantic Settings 的配置来源与优先级](https://docs.pydantic.dev/latest/concepts/pydantic_settings/) · [Python 3.12 的 patch](https://docs.python.org/zh-cn/3.12/library/unittest.mock.html#unittest.mock.patch) · [临时目录](https://docs.python.org/zh-cn/3.12/library/tempfile.html#tempfile.TemporaryDirectory)
