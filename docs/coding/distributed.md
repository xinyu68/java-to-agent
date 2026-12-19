# AI 辅助分布式系统故障排查

已经知道按位置绑定会错配。助手提交了一个两行修复，把订单号和票号分别排序后再 `zip`。在 A17 对应 T-1001、A18 对应 T-1002 的课堂数据上，这个补丁竟然通过了。你愿意让它上线吗？

## 先推翻“排序就能恢复关系”

```python [sort_is_not_identity.py]
ledger = {"A17": "T-9000", "A18": "T-1000"}
orders = sorted(ledger)
tickets = sorted(ledger.values())
guess = dict(zip(orders, tickets, strict=True))
print(guess)
print(guess == ledger)
```

```text
{'A17': 'T-1000', 'A18': 'T-9000'}
False
```

两个订单号和两个票号，在没有额外约束的情况下至少有两种一一对应关系。只知道两个集合无法推导哪种是真的。更换排序规则、重试请求、让模型猜测，都不能恢复已经丢失的信息。

## 沿 Java 和 Python 边界找证据

回到[第十篇工单流程](../hybrid/business)。Java 先拿到审批权，然后按待复核订单顺序写入工单，最后提交一个票号列表。Python 在确认时检查回执数量和票号唯一性，重放时比较原来的回执。第十篇的 Java 实现按循环顺序构造列表。本题假设未来的批量来源换成了乱序结果，又出现一个按位置关联的消费者。**这是构造的协议演进风险。**

```text [可以交给 AI 的只读排障任务]
沿第十篇的 TaskController.approve、Tickets.issue 和 HybridStore.approve
追踪订单号、业务唯一键和票号何时被读写，引用实际方法与字段。
分别分析写完后 504、回执乱序、同一订单不同任务三种情况。
说明哪种能由主键解决，哪种需要变更接口。不要修改旧工程。
```

| 场景 | 现有机制能证明什么 | 仍然缺什么 |
|---|---|---|
| Java 已写入，确认响应丢失 | 同一所有者、任务与订单可以重用原票号 | 需要按原业务键取回并补确认 |
| 订单没变，回执顺序变化 | 数量与票号集合可能完全正确 | 每个票号的订单归属 |
| 同一 A17 参与 J1 和 J2 两次调查 | 两个任务可以拥有不同工单 | 必须带当前任务范围核实票号 |
| 明细出现两个相同订单 | 转成字典后可能只剩一个 | 转换前后的条目数与目标清单都要检查 |

## 发送方把关系保留在每一项里

课堂把下面的协议称为 v2。订单的展示顺序可以另行决定，每一项中的两个字段要一起传输。

```json
{
  "version": 2,
  "items": [
    {"order_id":"A18","ticket_id":"T-1002"},
    {"order_id":"A17","ticket_id":"T-1001"}
  ]
}
```

在 IDEA 单独打开 `coding/receipts/java/pom.xml`，以 JDK 8 导入，运行 `lab.receipts.ReceiptWriter.main`。控制台会打印上述 JSON 的紧凑形式。示例读取的是已经存在的合成账本，不会新增工单。

<<< @/../examples/coding/receipts/java/src/main/java/lab/receipts/ReceiptWriter.java

先检查清单长度和重复订单，再逐项向同一用户、同一任务的账本查询。`Ledger.find` 在演示程序中是本地函数。真正把它接到另一服务时，要核对调用者身份、受限的访问范围和超时行为，还可以改成[第 22 章的批量核验](./performance)。

## 消费方独立核对范围和归属

有人可能把两个票号交换，仍然保留正确的订单集合和合法的字符串。只靠 Pydantic 验证字段类型查不出这个问题。消费端还要对照两份独立可信的材料，待复核清单决定哪些订单应该出现，工单账本决定每一条匹配的票号。

<<< @/../examples/coding/receipts/contract.py

分四步读 `confirm`。

1. `owner` 与 `task` 在调用方确定。查不到该范围的待审记录就拒绝。回执无权指定另一个 owner。
2. `normalize` 限制输入形状，验证重复、缺项与多项。旧的 `{"receipts":["T-2001"]}` 只允许在待审清单也只有一笔、且能核实票号时使用。
3. 按整个映射与该任务的账本比较，哪怕同一个用户的同一订单也不能跨任务借用票号。
4. 规范化后的 JSON 按订单号排序保存。重放时即使数组顺序变化，映射相同就可以复用。若已有确认的内容不同，拒绝覆盖。

第 4 步只为同一份已建立的映射选择稳定表示，没有对两个互不关联的数组分别排序。

::: tip 这次实验的边界
独立练习使用内存 SQLite 模拟服务端待审清单、可信账本快照和本地确认表，输入各用课堂固定身份。它演示序列化契约与重放，未替换第十篇的 HTTP 接口或实现跨库事务。真实系统要通过经授权的业务服务取得可信证据，在确认时校验审批状态和报告版本，明确过期快照如何处理。
:::

## 自己动手

将 Java 程序输出的一整行粘贴到下方脚本运行时的输入提示处，保持数组逆序。在解压工程根目录新建练习文件并用 PyCharm 运行。

```python [read_receipt.py]
import json
from contextlib import closing
from coding.receipts.contract import classroom, confirm

payload = json.loads(input("粘贴 Java 输出的一行 JSON ").strip())
with closing(classroom()) as db:
    print(confirm(db, "alice", "J1", payload))
```

::: details 参考解法与验收
正常结果为 `{'A17': 'T-1001', 'A18': 'T-1002'}`。交换两整项后结果相同。只交换票号再运行，应因“票号归属未经核实”失败。用 `bob` 查询 J1 应先得到“任务不可见”。如果粘贴时提示 JSON 解析失败，检查是否连同 IDE 的启动命令或进程退出信息一起复制了。
:::

::: details 自测 · 旧客户端发送两张票，服务端能否按列表顺序凑合接收？
本练习的 v1 回执没有可靠的多单绑定信息，直接拒绝并保留待核验状态。可以让旧客户端在升级前只提交合规单笔，或由服务端根据业务键重新拿到可信映射，再走明确的新确认流程。
:::

::: details 面试追问 · 账本接口超时后，是重开工单还是重查账本？
先保留未知状态。已有业务写入可能成功，重开新任务会越过原先的唯一范围。用相同业务键查询可核实的结果，根据重试预算补确认或转人工对账。错误关联不能当成网络抖动反复重试。
:::

**AI 辅助故障排查与性能优化** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [Pydantic 模型与额外字段](https://docs.pydantic.dev/latest/concepts/models/) · [HTTP 幂等语义](https://www.rfc-editor.org/rfc/rfc9110.html#name-idempotent-methods) · [第十篇的幂等审批](../hybrid/consistency)
