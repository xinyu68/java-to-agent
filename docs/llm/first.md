# 第一次调用大模型

这一章要亲眼看到一条问题如何变成 HTTP 请求，再由 Python SDK 读回答案。先用固定数据做两次调用。整个例子无需账号，没有密钥也可以直接运行。

## 先看发出去的内容

对于“接口支持分页吗？”，客户端把一份字典编码成 JSON，发给 `POST /v1/responses`。下面保留了本例的所有请求体字段。

```json
{"model":"demo","input":"接口支持分页吗？","store":false}
```

`input` 就是这次的问题，`store` 控制响应存储选项。这里没有上传文档，固定回包只用来学习通信。真正要根据文档回答，还需要[读取原文](./loop)。

- **Base URL** 是服务入口。下面的 `demo.invalid` 仅作演示，请求在内存中被截获。
- **API Key** 证明调用方身份。真实密钥只留在后端。示例中的 `offline` 是无效占位符。
- **Model** 指定模型标识。这里的 `demo` 由替身识别，不能提交给真实服务。

## 先在普通字典里找到“支持。”

下面省略响应的编号等旁支字段。`output` 是输出列表，示例里只有一条消息。消息的 `content` 也是列表，里面有两个文本块。

```python
reply = {"status": "completed", "output": [
    {"type": "message", "content": [
        {"type": "output_text", "text": "支持。"},
        {"type": "output_text", "text": "每页数量未说明。"}
    ]}
]}
parts = reply["output"][0]["content"]
print(parts[0]["text"])
print("".join(p["text"] for p in parts if p["type"] == "output_text"))
```

```text
支持。
支持。每页数量未说明。
```

只取第 0 项会漏掉第二段。真正的 SDK 还能汇总多条消息里的正文。下一章会解释为什么拿到文字后还得检查状态。

## 同一份响应，分别用 HTTPX 和 SDK 读取

这次使用单段固定回包。函数 `compare` 走两条路径。第一条用 HTTPX 手工提交字典，第二条用 OpenAI Python SDK 的 `responses.create`。两者都把请求交给内存中的 `record` 函数，记录方法、路径、问题，再取回同一份响应。`lambda r: ...` 就是接收请求 `r` 的小函数。

::: details 可选运行 · PyCharm 依赖
[配套工程](/workshop.zip)使用 Python 3.12。本例核对的版本是 `openai 3.72.0`、`httpx 0.28.1` 和 `httpx2 2.18.1`，两种客户端各用自己的 `MockTransport`。在 PyCharm 打开解压后的 `document-workshop`，使用项目解释器安装 `requirements.txt`，右键运行 `labs/l05_first.py` 即可。见[解释器与虚拟环境](../basics/pycharm)。
:::

<<< @/../examples/labs/l05_first.py [labs/l05_first.py]

```text
POST /v1/responses 接口支持分页吗？
POST /v1/responses 接口支持分页吗？
支持。 支持。
```

第一段手动选择了题目中唯一的消息。第二段用 `**payload` 把字典展开为命名参数，SDK 负责序列化，并提供 `output_text` 读取文本。它是 SDK 的便利属性，在原始 HTTP JSON 中找不到同名顶层字段。遇到工具或拒答，不能靠这一行判断成功。

## 问题改变了，为什么回答一样

`compare("能排序吗")` 捕获到以下两条请求。两次 `input` 都随问题变化，`reply` 却始终由程序提供。

```text
POST /v1/responses 能排序吗
POST /v1/responses 能排序吗
支持。 支持。
```

这能证明请求构造和正文解析一致。模型是不是真的懂排序、能不能从文档里找到依据，都需要另外测。

::: details 可选 · 真实模型请求与费用
配套的 `try_model.py` 默认打印“离线模拟”。以下配置会使用个人账户，可能产生费用。

1. 在 **Run → Edit Configurations** 选择该脚本对应的 Python 配置。只在个人本机配置中填写环境变量，关闭共享配置。不要将密钥写进源码、截图或提交记录。
2. 设置 `OPENAI_API_KEY` 与 `OPENAI_MODEL`。选择有权限、支持 Responses、指定函数调用及流式输出的模型。**仅为这一个运行配置**增加 `TUTORIAL_LIVE=1`。
3. 核对脚本固定的官方入口和合成样本。正常完成会发起两次模型请求，可能产生费用。结束后移除开关。脚本在临时库里通过同一个 `/ask` 接口提问，不会读取你平时的文档库。`main_llm.py` 启动的本机服务仍用离线替身。

若只想试一次普通文字请求，可以在同样配置下新建文件，使用以下可选片段。它没有绑定模拟传输。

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

## SDK 返回空字符串，怎样查到第一处差异

上面两行记录给出了排查起点。先比方法、路径和反序列化后的 JSON。SDK 版本和追踪值可能不同。两次都到达同一测试端点，才能用返回值判断读取逻辑。

| 观察位置 | 看到的现象 | 下一步 |
|---|---|---|
| 请求还没发出 | Python 提示不认识某个关键字 | 核对 PyCharm 解释器、安装版本和调用的方法 |
| 对端收到请求 | 路径是两段 `/v1/v1/` | 分开记录 base URL 与 SDK 拼接的相对路径 |
| HTTP 200 | 第一个输出是工具调用 | 取调用编号和参数，进入[工具循环](./loop) |
| 代理直连结果不同 | 一条链路删掉了终止原因 | 保存脱敏后的字段名和状态，检查网关映射 |

保留一份最小样本时，用合成问题、固定调用 ID 和测试域名。只打印 JSON 字段名、长度和 HTTP 状态也能定位大部分结构差异。切勿把 Bearer 请求头或带签名的图片地址复制进公共问题单。

**模型 API 与对话** · [本篇目录](../catalog#llm) · [环境与验证说明](../reference#versions)

延伸阅读 · [OpenAI 快速入门](https://developers.openai.com/api/docs/quickstart) · [OpenAI Python SDK](https://github.com/openai/openai-python) · [SDK 发行记录](https://pypi.org/project/openai/) · [HTTPX 模拟传输](https://www.python-httpx.org/advanced/transports/)
