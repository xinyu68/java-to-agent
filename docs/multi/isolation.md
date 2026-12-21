# 多智能体通信与上下文隔离

订单 A17 的内部状态可能包含用户身份、支付流水、历史对话和排查记录。规则专员要回答的问题只有一个，普通商品适用哪条规则？即使提示词写了“请忽略用户身份”，把整份对象发过去仍然会扩大数据可见范围。

## 先写一次真实的交接

应用为当前批次的子任务分配关联号 J7。约定只有发放系统确认查空时才进入这一步，示例限定为一套已经选定的教学规则版本。

| 位置 | 内容 | 用途 |
|---|---|---|
| 主流程私有 | owner、order、delivery、job、kind | 认证、查询、路由、关联 |
| 专员请求 | `{"ref":"J7","kind":"普通"}` | 识别任务和适用范围 |
| 专员答复 | `{"ref":"J7","rule":"A1"}` | 提交候选条款 |
| 应用接收处 | 本地原始请求和候选答复 | 检查编号、条款和任务的对应关系 |

这里的 ref 类似 Java 系统中一次异步 RPC 的关联号。它只能把回复对回请求，不能充当访问凭证。真实应用应将其绑定到服务端的用户、批次和尝试次数，过期后不能再接收旧结果。

## 在两个方向都检查

<<< @/../examples/multi_labs/u18_isolation.py [multi_labs/u18_isolation.py]

```text
{'ref': 'J7', 'kind': '普通'}
A1
任务不匹配
规则不适用
extra_forbidden
```

按顺序拆开四条结果。

1. J7 收到普通订单的 A1，允许继续。
2. J8 的内容看起来正确，却属于另一个任务。不能写入 J7。
3. 编号一致，A2 也在合法枚举内，但它只适用于预售。字段格式检查无法识别这种矛盾。
4. 对方附带 owner。`extra="forbid"` 让多出的字段直接触发校验错误，应用不会按它切换身份。

`project` 主动选择可传递字段。即使未来主流程增加了手机号或备注，原有请求也不会跟着扩大。用 `dict(state)` 再删除几个敏感字段很难维持这个保证。嵌套对象需要逐层选取，浅拷贝不能隔离嵌套引用。

## 身份、数据和工具是三道独立检查

上例只处理数据。接入 [MCP 权限控制](../mcp/auth) 时，服务端还要根据可信身份过滤可见规则。即使调用者只传商品类型，也不能默认所有店铺都适用同一个版本。工具的允许列表由宿主维护，专员不应拥有建单权限。

综合项目里，专员选择器只看到商品类型和候选条款，底层读取函数用受控的订单编号访问第七篇的服务。二者的输入可以不同。需要排查某个角色到底看见了什么时，重点检查构造模型请求的那一行。

::: details 自测 · 只要 ref 正确，能接收格式合法的任何条款吗？
不能。还要核对商品类型、有效期、适用主体以及真实检索到的原文。这里的映射表只覆盖单一版本的两个教学条款。
:::

::: details 面试追问 · 同一笔订单重试后，第一次的回复晚到了怎么办？
为每次尝试分配独立标识。接收结果时对照当前仍在等待的尝试，使用条件更新，避免先读后写的竞争。迟到回复可以记录为诊断事件，不能覆盖已经采信的结论。
:::

## 返回结构合法，为什么还要查当前版本

设第一次派发 J7，专员只看到“普通”。随后用户取消，重新发起的 J8 也恰好命中 A1。迟到的 J7 回信带着正确条款编号，仍然不能挂到 J8。更隐蔽的情况是同一个任务号 J7 被重新打开，授权已经从第 3 版变成第 4 版。

```python [可独立运行 · 已验签回包与本地派发记录的比对示意]
def current(saved, active):
    return saved == active and active[-1] == "waiting"

issued = ("J7", 3, "waiting")
print(current(issued, ("J8", 3, "waiting")))
print(current(issued, ("J7", 4, "waiting")))
print(current(issued, ("J7", 3, "canceled")))
```

三个结果都是 False。issued 和 active 均来自服务端记录。回包中的 ref 负责查找派发记录，不让发送方自报“现在仍有权限”。如果确认结果要写入正式报告，用带版本和当前状态的原子更新完成最后一步，避免前一行查到可用、后一行已经撤权。

在[A2A 实验](./a2a)中，先核对远端任务 ID 与 contextId，再检查预期状态与交付件。跨服务调用采用规则端专用凭据，Alice 的凭据不能直接访问规则服务。

## 自己动手

在 PyCharm 运行 `multi_labs/u18_isolation.py`。尝试在主流程新增 `debug_note`，再让专员返回一个不存在的条款 A9。先预测哪些信息能出现在请求中。

::: details 展开参考解法与验收结果
把下面的代码加到主程序中，放在 state 完成初始化之后。

```python
state["debug_note"] = "仅主流程可见"
query = project(state)
assert set(query.model_dump()) == {"ref", "kind"}
try:
    accept(query, {"ref": query.ref, "rule": "A9"})
except ValidationError as exc:
    print(exc.errors()[0]["type"])
```

断言通过，输出 literal_error。接着把 delivery 改成 timeout，确认 project 在发送请求前拒绝该任务。
:::

**LangGraph 多智能体工程实践** · [本篇目录](../catalog#multi) · [实验环境与复现](../reference#multi)

延伸阅读 · [Pydantic 模型与额外字段](https://docs.pydantic.dev/latest/concepts/models/) · [子智能体的上下文设计](https://docs.langchain.com/oss/python/langchain/multi-agent/subagents) · [第七篇的参数校验](../mcp/schema)
