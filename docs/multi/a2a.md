# A2A 协议与跨服务 Agent 协作

订单助手已经确认 P40 属于预售，已扣款，发放系统成功返回空记录。规则团队另有一个助手。它需要知道约定发货日，才能判断是否应转人工。用户还没回答就离开页面，一小时后发来“2026-05-31”。这句话该交给哪一个任务？如果用户在另一台设备上已经取消了调查呢？

这一章把[角色交接](./handoff)移到两个独立进程里。读完应能讲清三件事。谁发现并验证对方的能力，交接时如何解决两个请求争抢，以及完成和取消最终以哪份记录为准。

## 先把通信边界画在纸上

- **主进程**代表课堂用户，持有 Alice 和 Bob 各自的临时凭据。它负责启动、发送请求、核对结果和回收两个服务。
- **交易助手 trade** 能看见合成快照中的 P40。用户只与它直接对话。它保存父任务，并负责在收到许可后委派。
- **规则助手 policy** 在另一个服务中独立建子任务。它只接收商品类别“预售”和后续约定日期，不接收订单号、支付流水或用户令牌。

两个服务各有自己的 SQLite 文件。它们通过回环 HTTP 通信。主进程在测试结束前单独查库核对交接次数。业务代码不跨库读取。没有调用语言模型，选路和规则判断由可重复的 Python 函数完成。

| 真实需求 | 适合的起点 |
|---|---|
| 同一进程查一个确定字段 | 普通函数或已有 Java 接口 |
| 助手想按统一方式发现并调用订单工具 | [MCP 工具](../mcp/tools) |
| 对方独立负责一次调查，会追问、保留进度并交付材料 | A2A 的消息和任务 |

A2A 定义交换方式。谁有权把任务交给谁、什么证据算有效、同一次交接如何去重，仍由业务系统决定。

## 没有电脑时先走一遍

约定课堂核对日为 2026 年 6 月 1 日。商品承诺在约定日结束前发货。这个日期判断只用于本章合成案例，不代表真实店铺政策。

| 顺序 | 从哪里到哪里 | 内容与状态 |
|---|---|---|
| 1 | 用户 → trade | 发送 P40，创建父任务 T，服务问“转交规则专员吗？” |
| 2 | 用户 → trade | 两个页面同时回复“转交”，只有一个请求取得转交资格 |
| 3 | trade → policy | 发送“预售”，创建子任务 S，规则端追问约定发货日 |
| 4 | trade → 用户 | 父任务 T 再次等待输入，这次缺的是日期 |
| 5 | 用户 → trade → policy | 用原任务继续，规则端收到日期 2026-05-31 |
| 6 | policy → trade → 用户 | 子任务交付“A2 转人工核查”，交易助手校对后交付父任务 |

第 1 步和第 4 步在协议里都是 `TASK_STATE_INPUT_REQUIRED`。本地还要区分 `confirm` 和 `date`。只看协议状态就让两个页面都能转交，会漏掉这个区别。

::: details 停下来预测 · 如果输入 2026-06-01，允许直接判定超期吗？
当天还没结束。按本章约定，5 月 31 日已经过期，6 月 1 日和 6 月 2 日均需等到约定日结束。若用户只写“明天”，程序拒绝模糊日期，原任务仍可补充。真实系统还需明确时区和业务日历。
:::

## 第一步，读取 Agent Card

本章固定使用 A2A **1.0** 的 **HTTP+JSON** 绑定。服务先从可信配置取得对方的回环地址，访问 `GET /.well-known/agent-card.json`，再按版本、绑定和技能选择接口。下面摘出选择时要读的字段，示例域名只供阅读。

```json [规则助手卡片节选]
{
  "name": "policy",
  "version": "1.0.0",
  "supportedInterfaces": [
    {"url": "https://policy.example.org", "protocolBinding": "HTTP+JSON", "protocolVersion": "1.0"}
  ],
  "skills": [{"id": "policy", "name": "核对预售日期", "description": "核对预售日期", "tags": ["order"]}]
}
```

`version` 是助手自身版本。接口里 `protocolVersion` 才是协商用的协议版本。A2A 1.0 客户端在操作请求中发送 `A2A-Version: 1.0`。规范把缺失的版本头按 0.3 处理，本例只接受 1.0。遇到旧例子的 JSON-RPC 方法名，先核对版本和绑定，再决定要迁移什么。

<<< @/../examples/a2a_lab/protocol.py#discover [a2a_lab/protocol.py · 服务发现]

这里的 http 是不跟随跳转、不读取环境代理且没有默认凭据的 HTTPX 客户端。交易助手查找 policy，规则助手在接收委派前也读取 trade 卡片。读卡时不发送令牌，业务操作单独使用面向目标服务的凭据。卡片说明对方声称自己能做什么。生产环境还需 HTTPS、可信注册来源、服务身份和授权策略。

## 第二步，建立消息与任务的关联

交易助手向规则助手发送 `POST /message:send`，媒体类型为 `application/a2a+json`。下面固定演示编号，脚本执行时会生成新值。

```json [首次委派]
{
  "message": {
    "messageId": "m1",
    "role": "ROLE_USER",
    "parts": [{"text": "预售"}]
  }
}
```

规则服务为任务生成自己的 `id` 和 `contextId`。下面只展示响应中与继续对话有关的字段。

```json [需要补充日期]
{
  "task": {
    "id": "S",
    "contextId": "C",
    "status": {
      "state": "TASK_STATE_INPUT_REQUIRED",
      "message": {
        "messageId": "q1",
        "role": "ROLE_AGENT",
        "parts": [{"text": "请补充约定发货日 YYYY-MM-DD"}]
      }
    }
  }
}
```

后续仍调用相同接口，但用新的 `messageId` 标识新的输入，把之前返回的 `id` 放进 `taskId`。若发送超时，需要保留原消息编号并核对接收端的去重约定。本例仅对相同主体的首条建任务消息按编号去重。后续消息重放可能被拒绝，先查询任务状态。

```json [回复日期]
{
  "message": {
    "messageId": "m2",
    "role": "ROLE_USER",
    "taskId": "S",
    "contextId": "C",
    "parts": [{"text": "2026-05-31"}]
  }
}
```

<<< @/../examples/a2a_lab/protocol.py#send [a2a_lab/protocol.py · 新建和继续使用同一个入口]

| 关联字段 | 什么时候换 | 容易犯的错 |
|---|---|---|
| messageId | 每一条新消息 | 把补充日期误当成首次委派的重试 |
| contextId | 由会话范围决定 | 把会话编号当成具体待办的主键 |
| taskId | 服务接受新任务时生成 | 把交易服务的父任务 T 发给只认识 S 的规则服务 |
| artifactId | 同一任务内每份交付件独立编号 | 只拿交付编号跨任务去重，丢掉另一份报告 |

只有 taskId 时，本例按库中记录继续。若同时传入 contextId，必须一致。交易服务保存父任务到子任务的映射。它接收的是 T，再构造一条发给 S 的新消息。

## 第三步，处理竞争和取消

两个线程都读到同一份 `confirm` 和版本 0。谁能把它原子地改成 `inflight`，谁才可以发送远端委派。两条请求使用不同的消息编号，所以即使对首条消息做了去重，也需要[交接版本检查](./handoff)。

<<< @/../examples/a2a_lab/service.py#advance [a2a_lab/service.py · 确认、日期与迟到消息]

收到日期时先做输入校验。转交成功后，另一个迟到的“转交”无法被当成日期。在 PyCharm 打开 `a2a_lab/service.py`，对照父任务怎样记录子任务编号。

::: details 展开出站流程 · 远端超时后会发生什么
<<< @/../examples/a2a_lab/service.py#delegate [a2a_lab/service.py · 交接、交付与取消]

本地数据库更新先提交，网络请求随后发送。若读取回包超时，子任务可能已经创建。实验把父任务标为失败、内部记为 uncertain，不自动重试。生产环境需在发送前持久化出站消息、关联编号和原始请求摘要，配合接收端幂等与人工对账。进程在本地提交后崩溃也可能留下 inflight，需要恢复扫描。一个条件更新无法保证跨服务的副作用恰好执行一次。
:::

再新建一条调查，在等待日期时执行 `POST /tasks/T:cancel`。trade 找到 S，调用规则服务的取消接口，核对任务和 `TASK_STATE_CANCELED` 后才取消 T。在这个实验里，远端正在等输入，没有正在执行的退款动作。若已完成，服务返回 HTTP 400 和 `TASK_NOT_CANCELABLE`。如果用户不具备查看权限，返回 404 和 `TASK_NOT_FOUND`。

**交付时读哪里？** `POST /message:send` 对本例返回带 task 的外层对象。`GET /tasks/T` 则直接返回 Task。完成后读取 `artifacts[0].parts[0].text`，追问语句来自 `status.message`，不能把追问当作答案。读到超时或拿到错误码时，先查已有任务，别盲目新建。

## 在 PyCharm 验收

1. 打开[配套工程](/workshop.zip)解压后的 document-workshop，使用基础依赖和 Python 3.12。右键运行 `verify_a2a.py`，无需手动启动服务器、安装 A2A SDK 或填写密钥。
2. 启动器按操作系统分配的两个空闲端口启动 Uvicorn，分配本次运行的临时凭据。全部使用合成数据。等待两次调查与三道日期对照题跑完。
3. 想跟代码时，主进程在 `compete` 的返回处看两份 HTTP 响应。服务端代码跑在子进程里，调试器需要开启子进程自动附加。调试时注意客户端超时。
4. 打开 `tests/test_a2a_lab.py`。先运行 test_visibility_and_context，再运行 test_cancel_propagates，观察无权读取、错会话、取消后迟到结果分别在哪一步被拒绝。

```text [Python 3.12 · 本机运行结果]
发现 trade、policy
转交规则专员吗？
两次争抢，子任务 1
请补充约定发货日 YYYY-MM-DD
交付 A2 转人工核查
取消 父子均已停止
单角色 3/3，跨服务 3/3
```

**实验边界。** 这里按官方字段手写了固定文本请求、任务查询和取消子集。只覆盖一种订单、一段纯文本、阻塞等待到待补充或终态。未做完整 SDK 互操作、任务列表、流式订阅、推送、外部身份提供商或分布式事务验证。HTTP 明文仅限回环教学。

::: details 自测 · 关闭浏览器后，任务算已取消吗？
断开 HTTP 只能说明客户端不再等待。需要显式发起取消并核实服务端任务终态。若另一个设备先完成，取消可能失败，此时重新查询现有结果。
:::

::: details 动手 · 让一次补充回复故意带错上下文
在 test_visibility_and_context 里定位 mismatch。按原样运行，期望 HTTP 400，原任务仍在等待。删除 mismatch 里 message 的 contextId，保留 taskId。按协议应允许补充。把请求的断言改为 200，下一行将“状态等于 first”改为核对回复中的 contextId 与原会话相同、问题已换成约定日期。后续取消会传播给子任务。最后撤销练习改动再跑全套用例。
:::

**评测、优化与综合实战** · [本篇目录](../catalog#multi) · [实验环境与复现](../reference#multi)

延伸阅读 · [A2A 规范与 HTTP+JSON 绑定](https://a2a-protocol.org/latest/specification/) · [Agent Discovery](https://a2a-protocol.org/latest/topics/agent-discovery/) · [任务生命周期](https://a2a-protocol.org/latest/topics/life-of-a-task/) · [官方协议数据结构](https://github.com/a2aproject/A2A/blob/main/specification/a2a.proto)
