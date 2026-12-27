# 构建可视化异常排查工作台

一次调查会产生三类内容。输入是“我要排查什么”，过程是“已经查过哪些系统”，结果是“证据能支持什么结论”。如果把三者都塞进一个聊天气泡，用户很难分清“调查已结束”和“问题已解决”。这一章把它们放进不同的页面区域，并检查一次网络中断能否让页面误报成功。

## 先认出三种状态

用户在智能排查页输入 `REC-017`、`10:05` 和“已经扣减，为什么还没有到账？”。策略为 Agent 调查，业务查询正常。页面会出现三类信息。

| 区域 | 对应值 | 怎么理解 |
|---|---|---|
| 左侧表单 | `order=REC-017`、`at=10:05` | 确定回放对象和时间。之后修改表单不会改变上一份报告 |
| 执行轨迹 | `business → account → compare:wait → rules → report:offline → DONE` | 离线策略遇到“到账”优先读取业务侧，最终完成这次排查 |
| 排查报告 | `status=wait`、`rule=R02-v1`、`action=10:15 起复查` | 这笔订单仍处于宽限期，需要到时再次查询 |

**任务可以是 DONE，订单仍然是 wait。** 同一输入遇到业务查询超时时，订单状态变为 `unknown`，任务状态变为 `WAITING_REVIEW`，报告将显示复核入口。两次排查各有一个任务编号。

## 从八个页面找到对应接口

先把 `reconcile/ui/index.html` 看作页面骨架，`desk.css` 负责布局，`app.js` 用 Vue 把数据和交互接起来。地址栏里的 `#agent` 只是工作台所选视图，真正读取数据的是下列接口。

| 页面 | 请求 | 阅读重点 |
|---|---|---|
| 数据概览 | `GET /api/batch`、`/api/rows`、`/api/tasks` | 可见流水按条计数，异常按订单计数，待复核按任务计数 |
| 流水管理 | `POST /api/import` | 浏览器把文件放到表单字段 `file`，服务返回新增和重复行数 |
| 异常订单 | `GET /api/batch?at=10:20` | 工作台从结果中筛出 `review=true` 的订单，保留核对时刻 |
| 智能排查 | `POST /api/stream` | 逐步显示事件，收到结果后才展示报告 |
| 规则知识库 | `GET /api/rules`、`POST /api/rules` | 可以按日期切换版本，检索新增条款。新增条款不会自行修改判断逻辑 |
| 人工复核 | `POST /api/tasks/{task_id}/resume` | 按任务编号恢复，提交同时写入复核意见 |
| 评测中心 | `POST /api/evaluate?split=dev` | 在独立的临时库运行同批题，避免污染排查记录 |
| 系统监控 | `GET /api/tasks` | 逐条查看执行轨迹、耗时、模型请求次数和用量 |

有一个容易误读的细节。概览的回放时刻限制流水与订单的可见范围。待复核数字来自所有已保存任务，调早时钟不会撤销刚才的复核。想让多个查询严格对应同一个数据快照，后端还需要提供批次号或快照标识。

## 服务端怎样逐步交付结果

浏览器向 `/api/stream` 发送一次 JSON 请求。示例省略使用默认值的字段。

```json
{"order":"REC-017","at":"10:05","question":"已经扣减，为什么还没有到账？"}
```

服务端返回 NDJSON，每一行都是一个独立 JSON 对象。每个步骤都带任务号，最终报告也携带同一编号。下例把长编号简写为 A，报告只保留与本段相关的字段。

```text [离线响应节选]
{"task_id":"A","step":"business"}
{"task_id":"A","step":"account"}
{"task_id":"A","step":"compare:wait"}
{"task_id":"A","step":"rules"}
{"task_id":"A","step":"report:offline"}
{"task_id":"A","step":"DONE"}
{"result":{"task_id":"A","order":"REC-017","state":"DONE","status":"wait","evidence":["TX-10086"]}}
```

阅读 `reconcile/app.py` 时，把 `work` 看成生产者，`lines` 看成消费者。生产者在图执行期间通过回调投递进度，成功时写入结果，失败时写入错误。最后的 `None` 是进程内部的结束标记，不会发送给浏览器。

<<< @/../examples/reconcile/app.py#stream

FastAPI 的 `StreamingResponse` 负责把迭代器逐次产生的内容发给客户端。这里多加一层队列，是为了让同步调查函数在产出进度的同时继续运行。与 Java 的阻塞队列类似，消费端可以等待下一项。当前实现面向本机练习，队列没有设置容量，浏览器断开后后台任务也可能继续执行。多人服务需要进一步限制并发、队列长度和任务生命周期。[FastAPI 流式响应](https://fastapi.tiangolo.com/zh/advanced/custom-response/)

## 为什么不能对每个网络块直接 JSON.parse

一条事件可能拆成两次读取，一次读取也可能带回多行。假设浏览器依次收到以下三段已经解码的文本，`\n` 代表换行符。

```text
第一段  {"task_id":"A","step":"bus
第二段  iness"}\n{"task_id":"A","step":"account"}\n{"ste
第三段  p":"rules","task_id":"A"}\n
```

第一段结束时没有完整行，先保存。第二段拼接后能取出两条事件，剩下的 `{"ste` 留给第三段。再往下一层，中文的 UTF-8 字节也可能被切开，因此先做增量解码，再做按行拆分。

下面直接读 `reconcile/ui/app.js`。辅助函数 `post(input)` 生成带 JSON 请求体的 POST 配置，`checked` 调用 `fetch` 并将非成功 HTTP 状态转换为异常。函数参数 `onStep` 负责将完整进度事件交给界面。

<<< @/../examples/reconcile/ui/app.js#ndjson

1. `reader.read()` 返回本次的字节块和结束标志。没有新的数据时需要等待。[MDN 读取流](https://developer.mozilla.org/zh-CN/docs/Web/API/ReadableStreamDefaultReader/read)
2. `decoder.decode(value, { stream: !done })` 在后面还有数据时保留未完成的字符，流结束时完成解码。[MDN 增量解码](https://developer.mozilla.org/zh-CN/docs/Web/API/TextDecoder/decode)
3. `pending` 保存上次未拼完的文本。流未结束就把最后一段暂存起来。流结束时也尝试解析最后一行，残缺 JSON 会抛错。
4. `step` 只更新进度。即使看到 DONE，最后没有 `result` 也不能把这次请求当作拿到完整报告。进度和报告还要属于同一任务，报告中的状态要与最后一步相符。若收到 `error`、错配或重复结果，直接进入错误处理。

## 页面只保留必要状态

`ask` 是本次表单，`steps` 记录事件，`result` 保存完整报告，`tasks` 保存历史任务。它们通过 Vue 的 `ref` 创建，在脚本中用 `.value` 读写。外层 `perform` 负责阻止重复点击，统一展示错误并在结束时恢复控件。

<<< @/../examples/reconcile/ui/app.js#investigate

先清空上次报告，再发送请求。否则第二次排查失败时，旧报告可能还显示在新问题下方。收到结果后刷新历史列表，待复核计数也随之变化。[Vue 响应式基础](https://cn.vuejs.org/guide/essentials/reactivity-fundamentals.html)

::: details HTTP 返回 200，最后看到了 DONE，但网络在报告前断开。现在能直接重发吗？
先去系统监控刷新任务列表，按订单号、排查时刻和策略检查是否已经保存。每次新建排查都会生成新任务，直接重发可能创建第二个复核任务。若要保证同一次用户操作在断线重试后仍只有一个任务，需要客户端请求编号和服务端幂等记录。恢复接口对重复意见的处理并不能保护新建接口。
:::

## 半个汉字和半行 JSON 分别怎么处理

“已”在 UTF-8 中占三个字节。假定第一块数据只带了它的第一个字节，单独解码这一块就会失败。浏览器采用增量解码，下面的 Python 示例换一种思路，先把字节积累到换行符再解码。UTF-8 的多字节字符内部不会出现换行字节。

这是一个更严格的日志读取器，只接受每行都有换行的输入。为突出分块问题，例子只保留中文进度和结果状态，实际工作台还核验任务号等字段。

```python
import json

def collect(parts):
    pending = b""
    steps = []
    result = None
    for part in parts:
        pending += part
        while b"\n" in pending:
            line, pending = pending.split(b"\n", 1)
            event = json.loads(line.decode("utf-8"))
            if result is not None:
                raise ValueError("报告后还有事件")
            if "step" in event:
                steps.append(event["step"])
            elif "result" in event:
                result = event["result"]
            else:
                raise ValueError("排查失败")
    if pending or result is None:
        raise ValueError("缺少完整报告")
    return steps, result["status"]

raw = '{"step":"已查账户"}\n{"step":"DONE"}\n{"result":{"status":"wait"}}\n'.encode()
cut = raw.index("已".encode()) + 1
for data in (raw, raw[:-1], raw.split(b'{"result"')[0], raw + raw.splitlines(True)[-1]):
    try:
        print(collect([data[:cut], data[cut:]]))
    except ValueError as error:
        print(error)
```

```text
(['已查账户', 'DONE'], 'wait')
缺少完整报告
缺少完整报告
报告后还有事件
```

| 输入 | 上面的 Python 日志示例 | 工作台浏览器代码 |
|---|---|---|
| 汉字分两块，末行完整且带换行 | 一份报告 | 一份报告 |
| 只少最后的换行 | 拒绝，缓冲区还有字节 | 流结束时再解析一次，接受完整 JSON |
| 只有 DONE，缺结果 | 拒绝 | 拒绝 |
| 最后一条结果重复 | 拒绝 | 拒绝 |

本机还用实际 `readReport` 读取了带任务号的测试流。带换行和不带换行各遍历每个字节边界，共 301 种切分位置。替换任务号、终态错配、缺失和重复报告都被拒绝。两种读取约定可以不同，但都必须拿到一份完整且可信的报告。

::: details 可选的工作台入口

[配套工程](/workshop.zip)中的 `main_reconcile.py` 是 PyCharm 入口。默认使用合成数据和离线模型，[智能排查页](http://127.0.0.1:8022/#agent)由同一个服务提供，不需要另起前端服务器。
:::

**Java 与 Python 联调及工作台 · 23 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
