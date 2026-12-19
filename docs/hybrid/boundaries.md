# Java 与 Python 的职责边界

客服用自己的账号调查 A17。模型返回了一条格式完全正确的 JSON，要求以另一位用户的身份查询 B01。**格式校验成功，能执行吗？**

判断之前，先把一次工具调用里混在一起的三类数据分开。

| 数据 | 来源 | 允许的用途 |
|---|---|---|
| `order_id` | 用户输入或模型提议 | 校验后作为待查对象 |
| 访问身份、可见范围 | 接入层认证结果和服务端策略 | 约束这次查询能读哪些行 |
| 支付、发放、审批状态 | 对应系统的持久记录 | 支撑结论和约束写操作 |

一个典型错误是让模型同时生成 `order_id` 和 `owner`，然后执行 `WHERE owner = :owner AND id = :order_id`。即使使用预编译 SQL，两个参数仍然全由提议方提供。查询过滤条件写对了，身份来源却错了。

## 做一个只允许传订单号的工具

下面的例子用一个函数模拟 Java 返回的视图。`bind_reader` 在处理一次已认证请求时执行，返回的函数只接受工具参数。这里假设外层已经校验过身份，故意把拒绝结果打印出来，便于观察控制流。

```python [scope.py]
import re

records = {
    "A17": ("alice", "empty"),
    "B01": ("bob", "empty"),
}


def bind_reader(owner: str):
    def read(args: dict) -> str:
        if set(args) != {"order_id"}:
            return "invalid_args"
        key = args["order_id"]
        if not isinstance(key, str) or not re.fullmatch(r"[A-Z][0-9]{2}", key):
            return "invalid_args"
        row = records.get(key)
        if row is None or row[0] != owner:
            return "not_found"
        return row[1]
    return read


query = bind_reader("alice")
print(query({"order_id": "A17"}))
print(query({"order_id": "B01", "owner": "bob"}))
print(query({"order_id": "B01"}))
print(query({"order_id": "Z99"}))
```

```text
empty
invalid_args
not_found
not_found
```

- 第一行允许读取 A17，`empty` 表示当前查不到发放记录。
- 第二行多传了字段，在访问记录前就被拒绝。
- 第三行参数合法，服务端仍然要检查这笔订单是否属于当前身份。
- 第四行订单不存在。对调用者返回同样的可见性结果，减少对他人订单是否存在的泄漏。

Java 可以用构造器注入只读依赖，再将认证主体作为当前请求的独立上下文。尤其注意 Spring 单例对象的生命周期。把最近一次用户身份写到单例字段里，下一次并发请求就可能把它覆盖。Python 进程里长期复用的全局工具对象也有同样的问题。

## 跨一次网络，谁还要检查

在课堂系统中，Java `8021` 接收请求，Python `8020` 将认证后的身份与任务绑定。Worker 领取任务时按任务所属身份访问 Java 读取接口。**即使 Python 已筛选过工具参数，Java 也要重新检查其权限。**

| 调用 | 课堂行为 |
|---|---|
| Alice 查 `GET /order/B01` | 订单工具输出 `not_found`，结束调查 |
| Alice 直接查 `GET /delivery/B01` | 返回 HTTP 404，不交付发放数据 |
| Alice 查 `GET /delivery/T30` | 请求成功，业务结果为 `timeout`，建议保留未知 |
| Java 服务完全无响应 | 没有可信业务返回，按调用失败处理 |

上面的小函数把可见性表现简化为字符串。接入真实 HTTP 后，先识别状态码，再解释业务字段。连请求都没成功时，不应该拼出 `{"status":"empty"}` 交给模型。

课堂上的 `demo-a`、`demo-b` 和内部回调标记都是固定教学值，只能在隔离的本机环境使用。真实业务要独立验证服务身份、调用者权限和对象归属。异步任务可能跨过用户权限变更，执行敏感动作前还要依据最新授权重新检查。具体控制点可参照 [OWASP 的授权检查建议](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html)。

## 判定、审批与写入分开看

Python 返回 `review` 说明调查发现了待复核项。Java 收到人工批准后，再核实审批是否仍然有效、订单是否仍允许申请、同一业务动作是否已经写过。三个判断依赖的记录不同。

比如调查在 10:20 得到 `empty`，10:21 商品到账，10:22 客服才点击批准。只看两分钟前的模型回答会创建无效工单。应当在业务写入时检查最新事实和版本。课堂订单是固定样本，不能据此声称已经处理了真实支付系统与物流系统的并发更新。

::: details 自测 · 工具只开放只读方法，还要做对象级权限检查吗？
需要。读操作也可能泄露订单、支付或个人信息。对每个对象检查可见范围，返回结果时也只包含调用所需字段。
:::

::: details 面试追问 · 把身份写进 Prompt，让模型遵守可行吗？
可以向模型说明允许处理的任务范围，决定权限的证据仍由服务端维护。历史对话、用户文本和检索文档都可能影响模型输出。即使输出要求切换身份，工具参数也没有这个入口，业务服务还会再核实订单归属。
:::

## 自己动手

在 PyCharm 新建 `scope.py`，把示例运行一遍。再创建 Bob 的查询函数，交替调用两个函数。目标是证明建立 Bob 的上下文没有改变先前 Alice 的读取范围。

::: details 展开参考解法与验收结果
把下面几行放在示例末尾。

```python
other = bind_reader("bob")
assert other({"order_id": "B01"}) == "empty"
assert query({"order_id": "B01"}) == "not_found"
assert other({"order_id": "A17"}) == "not_found"
assert query({"order_id": "A17"}) == "empty"
```

四条断言应全部通过。若最后一条失败，检查 `read` 是否引用了模块级可变身份。真实服务还需要用两个并发请求验证隔离。
:::

**Java 与 Python 混合 AI 应用架构** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [FastAPI 的依赖注入](https://fastapi.tiangolo.com/tutorial/dependencies/) · [第九篇多租户隔离](../production/tenants)
