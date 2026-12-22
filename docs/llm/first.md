# 第一次调用大模型

这一章要亲眼看到一条问题如何变成 HTTP 请求，再由 Python SDK 读回答案。先用固定数据做两次调用。整个例子无需账号，没有密钥也可以直接运行。

## 在 PyCharm 做好准备

用 Python 3.12 打开[配套工程](/workshop.zip)解压后的 `document-workshop` 目录。使用这个工程自己的解释器，在 `requirements.txt` 顶部提示栏安装依赖。已有旧工程的读者先确认能导入 `openai` 和 `httpx2`。具体操作见[解释器与虚拟环境](../basics/pycharm)。

- **Base URL** 是服务入口。下面的 `demo.invalid` 仅作演示，请求在内存中被截获。
- **API Key** 证明调用方身份。真实密钥只留在后端。示例中的 `offline` 是无效占位符。
- **Model** 指定模型标识。这里的 `demo` 由替身识别，不能提交给真实服务。

## 同一份响应，分别用 HTTPX 和 SDK 读取

先读最下方的 `compare` 调用，再回头看 `reply` 和两个 `with`。上一篇的 HTTPX 客户端与本版 SDK 需要的 HTTPX2 客户端分别使用自己的模拟传输。

<<< @/../examples/labs/l05_first.py [labs/l05_first.py]

```text
POST /v1/responses 接口支持分页吗？
POST /v1/responses 接口支持分页吗？
支持。 支持。
```

第一段手动选择了题目中唯一的消息。第二段用 `**payload` 把字典展开为命名参数，SDK 负责序列化，并提供 `output_text` 读取文本。它是 SDK 的便利属性，在原始 HTTP JSON 中找不到同名顶层字段。遇到工具或拒答，不能靠这一行判断成功。

## 用一个断点看见两次序列化

在已安装依赖的 PyCharm 工程中建一个空文件，先只写 `url`、`reply` 和 HTTPX 那一半，确认手写请求能读出“支持。”。然后再补 SDK 那一半。`MockTransport` 类似 Java 的 HTTP 测试替身，接收客户端已经生成的请求。两个库的请求和响应类不同，所以两个回调传入不同的 `response_type`，共同进入 `record` 做观察。

在 `seen.append` 左侧点击打断点，把最下方问题换成“能排序吗”，选择 Debug。第一次暂停时查看 `body` 中的 `model`、`input` 和 `store`。继续运行，在第二次暂停时比较这三个字段。最后检查以下断言，可以直接放在同一文件的末尾。

```python
sent, manual, sdk = compare("能排序吗")
assert sent == [("POST", "/v1/responses", "能排序吗")] * 2
assert manual == sdk == "支持。"
```

如果只记录到一次，先确认第二个客户端也传入模拟传输。两次记录相同但两次答案都没有随问题改变，说明替身忠实回放了固定的 `reply`。本实验验收的是路径、输入和读取方式，无法证明接口确实支持排序。真实服务只记录必要元数据，别复制这段合成输入日志去打印业务问题。

## 可选的真实模型实验

只想看完整过程，右键工程根目录 `try_model.py`，直接 Run 即可。默认会打印“离线模拟”。如果主动使用自己的模型账号，请先核对服务可用性、数据约定和费用。

1. 在 **Run → Edit Configurations** 选择该脚本对应的 Python 配置。只在个人本机配置中填写环境变量，关闭共享配置。不要将密钥写进源码、截图或提交记录。
2. 设置 `OPENAI_API_KEY` 与 `OPENAI_MODEL`。选择有权限、支持 Responses、指定函数调用及流式输出的模型。**仅为这一个运行配置**增加 `TUTORIAL_LIVE=1`。
3. 核对脚本固定的官方入口和合成样本。正常完成会发起两次模型请求，可能产生费用。结束后移除开关。脚本在临时库里通过同一个 `/ask` 接口提问，不会读取你平时的文档库。`main_llm.py` 启动的本机服务仍用离线替身。

若只想试一次普通文字请求，可以在同样配置下新建文件，使用以下可选片段。它没有绑定模拟传输。

::: warning 仅在准备好真实调用时运行
```python
import os
from openai import OpenAI

if os.getenv("TUTORIAL_LIVE") == "1":
    with OpenAI(base_url="https://api.openai.com/v1", max_retries=0, timeout=20) as client:
        result = client.responses.create(
            model=os.environ["OPENAI_MODEL"], input="用一句话解释分页。", store=False
        )
        print(result.status, result.output_text)
```
:::

遇到 `ModuleNotFoundError` 先查解释器。401 查密钥是否属于当前服务。404 核对路径和模型标识。不要把完整鉴权头打印出来。`store=False` 用于控制响应存储，数据保留政策还要单独核对。

::: details 自测 · 改了 payload 的问题，离线答案为什么没有变化？
替身始终返回 reply。你验证的是请求构造和响应解析。问题理解、回答正确率和真实延迟要另行测量。
:::

::: details 面试追问 · 怎样证明离线实验真的没有访问外网？
指给面试官看客户端使用的传输对象。请求交给内存处理函数，目标地址使用无效演示域名。可以让处理函数记录方法和路径，在禁用外网的测试环境中重复运行。
:::

## SDK 返回空字符串，怎样查到第一处差异

在 PyCharm 给 `labs/l05_first.py` 的模拟处理函数打断点，比较两次请求的方法、路径和反序列化后的 JSON。忽略请求头里的 SDK 版本和追踪值。两次都到达同一测试端点，才能用返回值判断读取逻辑。

| 观察位置 | 看到的现象 | 下一步 |
|---|---|---|
| 请求还没发出 | Python 提示不认识某个关键字 | 核对 PyCharm 解释器、安装版本和调用的方法 |
| 对端收到请求 | 路径是两段 `/v1/v1/` | 分开记录 base URL 与 SDK 拼接的相对路径 |
| HTTP 200 | 第一个输出是工具调用 | 取调用编号和参数，进入[工具循环](./loop) |
| 代理直连结果不同 | 一条链路删掉了终止原因 | 保存脱敏后的字段名和状态，检查网关映射 |

保留一份最小样本时，用合成问题、固定调用 ID 和测试域名。只打印 JSON 字段名、长度和 HTTP 状态也能定位大部分结构差异。切勿把 Bearer 请求头或带签名的图片地址复制进公共问题单。

## 自己动手

在 PyCharm 中运行 `labs/l05_first.py`。给模拟响应多加一个 output_text 内容块，文本为“每页数量未说明。”。比较两次打印的结果。

::: details 展开参考解法与验收结果
在两个客户端执行前加入以下代码。第一段仍打印“支持。”，SDK 会拼接出“支持。每页数量未说明。”。
```python
reply["output"][0]["content"].append(
    {"type": "output_text", "text": "每页数量未说明。", "annotations": []}
)
```
:::

**模型 API 与对话** · [本篇目录](../catalog#llm) · [环境与验证说明](../reference#versions)

延伸阅读 · [OpenAI 快速入门](https://developers.openai.com/api/docs/quickstart) · [OpenAI Python SDK](https://github.com/openai/openai-python) · [SDK 发行记录](https://pypi.org/project/openai/) · [HTTPX 模拟传输](https://www.python-httpx.org/advanced/transports/)
