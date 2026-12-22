# Function Calling 工作原理

现在问“帮我读一下文档 7”。模型服务运行在另一个进程，没有本机数据库连接。我们怎样告诉它有哪些能力，又怎样让它提出一次参数明确的查询？

## 从一个 Python 函数到工具说明

设想业务已有函数 `read_document(doc_id, current_user)`。其中编号可以从问题里识别，身份必须由后端从已验证的请求取得。因此对模型只暴露一个参数。Responses 中的函数定义可以写成下面这样。

```json
{
  "type": "function",
  "name": "read_document",
  "description": "读取本次指定编号的文档正文。",
  "strict": true,
  "parameters": {
    "type": "object",
    "properties": {"doc_id": {"type": "integer"}},
    "required": ["doc_id"],
    "additionalProperties": false
  }
}
```

`name` 是调度键，`description` 帮模型区分何时使用，`parameters` 描述入参。严格模式要求对象关闭额外属性、所有属性列为必填。要表达可空值可以使用允许 null 的类型。即便服务端支持严格生成，本地仍要校验执行权限。

## 解开两层结构

模型的输出是函数请求。外层是一个项目，里面的 `arguments` 仍是一段 JSON 字符串。

<<< @/../examples/labs/l11_tools.py#basic [labs/l11_tools.py]

```text
str
read_document 7
回填使用 call_7
```

`id` 标识输出项，`call_id` 把函数请求和稍后送回的结果配成一对，`doc_id` 是业务主键。如果一次调用提出两个查询，同一个函数名也会出现多次，不能靠名称配对。

## 哪些步骤还没有发生

运行上面的代码不会读取任何文档。完整链路需要应用获取请求，校验工具名称和参数，调用函数，序列化结果，再提交给模型。这个结构和收到一份待处理的 RPC 请求很像，不过调用方提供的参数需要格外谨慎。

以 Spring AI 对照，开发者可以在方法上通过 `@Tool` 提供元数据，再由配置好的工具调用机制执行。业务方法里的租户检查、超时和审计仍由后端负责。先手写下一章的一轮调用，就能判断换成框架之后哪些步骤被自动完成。

::: tip 读代码时先认接口
Chat Completions 中常见的函数定义有一层 `function` 对象，回填使用工具消息。这里使用 Responses 的扁平定义与 `function_call_output`，不要混合两套字段。
:::

::: details 自测 · 在工具说明里加上“只允许查询自己”，还能让模型传 owner 吗？
本例直接去掉这个参数。函数执行时从服务端拿当前身份，查询条件同时包含身份和编号。
:::

::: details 面试追问 · 函数调用和返回结构化 JSON 怎样选？
只需得到标签和摘要时，可以直接要求结构化结果。要查实时数据或调用业务能力时，先让模型提出工具请求，程序执行后再根据需要生成结构化结果。
:::

## 把选择工具和执行工具分成两份测试

测试用同一句“能读一下文档 7 吗”。第一轮禁止访问数据库，只观察模型给出的动作。第二轮固定一个动作，直接调用后端验证。这样才能区分“模型选错”和“服务端放行错误”。

| 模式或输入 | 要验证的行为 |
|---|---|
| 自动选择 | 记录是否选择读取、参数是否为整数 7，另有不需工具的对照题 |
| 指定读取工具 | 只验证参数和协议，不计入自主选择准确率 |
| `tool_choice="none"` | 适用于正文已回填、只需总结的一轮 |
| 同一批出现两个调用 | 只允许一次读取的服务在查库之前拒绝整批 |

在综合项目 `qa/answer.py` 中，第一轮指定函数并关闭并行，第二轮明确禁用工具。若把第一轮改成自动，要给无调用、直接拒答、多调用都设定业务行为，再重写验收。仅放宽 `select_call` 的计数条件会隐藏问题。

::: details 练习 · 模型传了 doc_id=8，但 Alice 恰好也能读 8，应当允许吗？
本次请求只选择了 7。资源可见与本次请求允许的操作范围必须同时成立。保留两篇都可见的反例，才测得出是否校验了请求意图。
:::

## 给读取动作接一个能数次数的替身

先不连数据库。保持上面 `call` 字典不变，保留文件顶端导入的 `BaseModel`、`ConfigDict` 和 `ValidationError`。把 `arguments` 当作外部提交的 HTTP 请求体，和 Java 接口一样要检查字段、类型与取值范围。即使 Schema 里声明了严格输出，后端仍要自己把关。

请先实现 `execute(request, expected, read)`。顺序是核对已知工具与调用编号，解成严格参数，检查本次用户选中的文档，最后才调用 `read`。用 `reads.append` 当替身，列表每多一个元素就代表程序真正执行了一次。试四个参数字符串，先预测每一步之后的列表。

::: details 参考实现 · 保留 call_7 并区分选择次数与执行次数
<<< @/../examples/labs/l11_tools.py#strict [接在 call 字典之后]

```text
int_type []
int_type []
extra_forbidden []
call_7 [7]
```

字符串 `"7"` 虽然能转成数字，这里要求原始类型正确。Python 的 `bool` 是 `int` 的子类，严格校验也会排除 `true`。额外的 `owner` 可能影响查询身份，直接拒绝。最后一次使用 `call_7` 关联结果，`fc_42` 标识输出项。四个样本都选择了读取，只实际执行一次，且这里没有发送任何模型请求。
:::

再把最后的编号改成整数 8。它在模型校验后触发 `ValueError`，当前循环只捕获 `ValidationError`，程序应停在“超出用户选择”。在真实接口里，`select_call` 负责这一层，读库函数还要用认证得到的身份重新检查可见性。

## 自己动手

在 PyCharm 中运行 `labs/l11_tools.py`。把 arguments 改为缺少右括号的 JSON。再改为合法 JSON 但编号是字符串。观察 json.loads 能捕获哪一种。

::: details 展开参考解法与验收结果
第一种触发 `json.JSONDecodeError`，第二种能正常解码。用严格的 Pydantic 模型继续检查类型。两类错误都应在访问数据之前处理。
:::

**结构化输出与工具调用** · [本篇目录](../catalog#llm) · [环境与验证说明](../reference#versions)

延伸阅读 · [函数调用](https://developers.openai.com/api/docs/guides/function-calling) · [Pydantic 严格模式](https://docs.pydantic.dev/latest/concepts/strict_mode/) · [Spring AI 工具调用](https://docs.spring.io/spring-ai/reference/api/tools.html)
