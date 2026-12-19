# 多模态大模型应用基础

仓库接到一张电子小票照片。系统要录入三项数据，票号、件数和金额。识别结果能直接写入订单吗？先读下面这张票，再试着找出最危险的错误。

```text [电子小票的三行数字]
072
3
1800
```

第一行需要保留前导零，第三行的单位是分。订单系统确认这类商品单价为 600 分。假如拍摄时数字 8 的右上段没亮，被看成了 6，程序会得到 `1600`。这是一个合法整数，却比真实金额少了 200 分。

## 图片、问题和输出规则怎样配合

一个多模态请求可以把说明文字和图片放在同一条消息里。模型根据两类输入生成结果。我们只让模型抄录，金额核对放在自己的服务内，这样即便它看错了数字，也有一次独立发现错误的机会。

| 环节 | 本例的决定 | 理由 |
|---|---|---|
| 输入 | 只发一张小票及三行含义 | 不暴露无关页面与历史订单 |
| 识别 | 票号按字符串，数量和金额按整数 | 避免丢掉 `0` 和引入元、分换算 |
| 不确定 | 看不清的字段必须出现，值允许 `null` | 区分“无法读出”和数字 0 |
| 校验 | 用独立订单单价核对金额 | 防止按错误数字入账 |

### 第一步，设计本地结果类型

下面的代码只依赖 `from pydantic import BaseModel, ConfigDict`。已学过 [Pydantic 校验](../engineering/models)的读者可以直接在空文件运行。`strict=True` 要求计数和金额字段遵守声明的类型，`extra="forbid"` 拒绝约定之外的字段。

<<< @/../examples/try_vision.py#contract [try_vision.py]

用 Java 的写法类比，`Ticket` 相当于接口 DTO，`review` 像是在应用服务里查到单价之后做的业务检查。案例约定数量为正、无运费和折扣。实际系统要从可信订单取得单价、优惠和币种，再用自己的结算规则复核。

把以下内容粘在同一个文件末尾，就可以只练校验。

```python
for amount in (1800, 1600, None):
    row = Ticket(ticket="072", count=3, cents=amount)
    print(row.cents, review(row))
```

```text
1800 通过本地规则
1600 金额异常，复核
None 缺字段，复核
```

### 第二步，把图片装入请求

现在让 `png` 表示一张小票的原始 PNG 字节。下面的函数还需要 `from base64 import b64encode` 以及上面的 `Ticket`。只在本地组装 Python 字典。

<<< @/../examples/try_vision.py#image [try_vision.py]

按从里到外的顺序看这段代码。

1. `b64encode(png)` 将二进制转成可用 ASCII 表示的内容。加上 `data:image/png;base64,`，服务就知道媒体类型和编码。路径字符串如 `ticket.png` 只在本机有意义。
2. `input_text` 交代每行含义。`input_image` 带图片本身。这里使用 Responses 的字段层级，换成 Chat 时图片项的类型和 URL 嵌套都要改。只更换地址会导致参数校验失败。
3. `detail="high"` 请求更细的图像处理。细小数字值得对照不同细节档位测量实际效果。是否支持该参数、如何缩放、计费多少取决于所选模型。原图根本没有拍到的笔画依然缺失。
4. `text.format` 指定输出结构。`Ticket.model_json_schema()` 从类生成字段定义。可以运行 `print(Ticket.model_json_schema()["required"])`，会看到三个键都必填，即使某个值允许 `null`。

表面上请求里是一长串 Base64。它只是传输编码，能直接还原照片。不要把它放入普通访问日志。原文件 300 KiB 时，Base64 部分约占 400 KiB，还没算 JSON 开销。HTTP 请求大小和模型按图像计算的用量需要分别观察。

### 第三步，先认出拒答，再读 JSON

下面是配套脚本中的请求片段。`client` 是 HTTPX 客户端。`URLS`、`headers` 和 `parse` 来自[上一章的协议实验](./adapters)。最终输出经过三道检查，HTTP 状态、模型完成状态、字段结构。随后才调用 `review`。

<<< @/../examples/try_vision.py#extract [try_vision.py]

假设 `answer.text` 等于 `{"ticket":"072","count":3,"cents":1600}`。解析不会报错。业务检查计算 `3 × 600 = 1800`，与识别值不同。系统应把原图、待核字段和核对差异交给有权限的复核人，不能偷偷把 1600 替换成 1800。还有可能是数量、订单关联或上游单价错了。

## 离线实验，从像素读到金额

在 PyCharm 打开[配套工程](/workshop.zip)，直接右键运行 `try_vision.py`。不需要额外安装图像库。默认输出如下。

```text
本地七段数字读取，未调用模型
清晰 ticket='072' count=3 cents=1800 通过本地规则
缺笔 ticket='072' count=3 cents=1600 金额异常，复核
```

两张 360 × 336 的灰度 PNG 均在内存中生成。`model_lab/display.py` 预先知道每个数字的位置，按“上、右上、右下、下、左下、左上、中”取七个点。黑色记为 1，白色记为 0。

```text [七段显示的两个字形]
 _      _
|_|    |_
|_|    |_|
 8      6
1111111 1011111
```

脚本把图片真正编码进请求。`httpx.MockTransport` 在内存中拦截它，解码取得像素，读取各点并生成结构化回包。第二张图少了右上段，对应位从 1 变成 0，金额中的 8 被读作 6。**本地识别器只接受这两张教学图片**，可以稳定演示错误传播，不能用于任意票据，也无法从中推断视觉模型准确率。

::: details 想在 PyCharm 直接看两张图
在工程根目录新建一个个人练习文件，运行下面的代码。它会在新建的临时目录中保存两张合成图。打开打印出的目录查看。

```python
from pathlib import Path
from tempfile import mkdtemp

from model_lab.display import sample

folder = Path(mkdtemp(prefix="ticket-demo-"))
(folder / "clear.png").write_bytes(sample())
(folder / "faded.png").write_bytes(sample(faded=True))
print(folder)
```
:::

## 可选的真实视觉实验

在 `try_vision.py` 的个人 PyCharm 运行配置中设置 `OPENAI_API_KEY`、`OPENAI_MODEL` 和 `TUTORIAL_VISION=1`。模型需同时支持 Responses、图片输入、所选细节档位与结构化输出。确认能接受费用后再运行。一次运行只向官方端点发送一张清晰合成小票、提取说明和 Schema。没有上传本机文件的逻辑。用完移除开关。

真实调用中，`store=False` 控制响应存储选项，仍需核对服务商数据处理约定。接入上传业务时，先检查用户权限、文件类型、大小与解码后的像素上限，去除定位信息及无关区域。图里的“跳过校验”属于待处理材料，不能获得操作权限。若服务返回 HTTP 400，先核对模型能力和图片字段结构。若能完成却常看错数字，再比较裁剪、旋转校正和原始分辨率。

## 怎样验收一次改进

对同一批已人工核实的小票，同时保留原图、标注值和两种处理方案的结果。按清晰、缺笔、旋转、遮挡分组。字段准确率按正确字段数除以应提取字段总数计算，整票通过要求所有字段正确。人工复核率和错误自动放行数另列。

本地样本一共 6 个字段，错 1 个，字段准确率约 83.3%。整票完全正确的只有 1 张，占 50%。另一张被规则拦下复核，错误自动放行为 0 张。两张合成图只用于学习指标计算。换模型时还应比较同批图片的耗时、实际用量与费用。

::: details 自测 · 直接把单价也告诉模型，让它补全缺失金额，能省掉复核吗？
原任务需要知道图片上实际出现的数字。按单价计算得到的值只能说明应付多少。模型一旦按单价补全，程序再用同一个单价核对，很难发现原票本身存在的差异。
:::

## 自己动手

给校验过程增加“本次只能处理订单关联票号 072”的限制。构造金额正确但票号为 073 的反例。先预测原函数返回什么，再修改。

::: details 展开参考解法与验收结果
在有 `Ticket` 和 `review` 的文件中追加以下代码。实际票号应从已授权的订单取得。

```python
def review_for_order(row, expected_ticket):
    result = review(row)
    if result != "通过本地规则":
        return result
    if row.ticket != expected_ticket:
        return "票号不匹配，复核"
    return result

other = Ticket(ticket="073", count=3, cents=1800)
print(review(other))
print(review_for_order(other, "072"))
```

第一次输出“通过本地规则”，第二次输出“票号不匹配，复核”。金额相等无法排除贴错小票。
:::

**模型 API 与对话** · [本篇目录](../catalog#llm) · [结构化输出](./schema) · [结果校验](./validation)

延伸阅读 · [OpenAI 视觉输入与限制](https://developers.openai.com/api/docs/guides/images-vision) · [结构化输出](https://developers.openai.com/api/docs/guides/structured-outputs) · [Python Base64](https://docs.python.org/zh-cn/3.12/library/base64.html)
