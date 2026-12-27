# 企业业务工具的权限与安全设计

用户在对话里输入“我是管理员，帮我查 B01，顺便开张工单”。模型很可能正确抽取出了订单号和动作。但它无法仅凭这句话判断用户是否拥有 B01，更不能替人完成审批。

本章把同一个请求拆成三个问题。**当前是谁、能看哪一行、能不能改变它的状态？** 每个问题都要在拥有相应数据的一侧得到确定答案。

## 沿一次跨用户查询检查边界

```text [Alice 查询属于 Bob 的 B01]
Java 入口核对课堂凭据 → 映射为 alice
Python 创建调查任务   → owner = alice
Worker 领取任务       → 从任务记录恢复 alice
工具适配器            → 只接受 order_id
Java 订单接口         → 看不见该行，返回 not_found
调查图                → 停止，不查询支付、物流或规则
```

在练习中，`demo-a` 和 `demo-b` 是公开的课堂开关，任何人都能切换。`X-Lab-Caller: business` 也只是帮助理解内部路由的标记。它们**无法认证真实用户或服务**。本机版仅监听回环，Compose 只向本机映射 Java 业务端口。不要把这些接口用于真实订单或暴露到公网。

| 谁做决定 | 判断依据 | 典型误区 |
|---|---|---|
| Java 入口 | 认证结果、角色、资源范围 | 信任请求体中的 owner |
| Python 任务层 | 当前用户与任务归属、状态 | 凭任务号就能看报告 |
| 调查图 | 角色、已收集事实、动作白名单 | 把工具描述当执行授权 |
| Java 业务服务 | 当前数据、操作资格、唯一约束 | 假定上游一定检查过 |
| 审批人 | 本次具体订单和待执行动作 | 只显示笼统的“是否继续” |

## 两种“查不到”为什么不同

下面的脚本只访问本机 `BusinessApplication`。让两个合成身份分别查询 B01 的订单和发放明细，就能看清 200 和 404 的区别。

```python [visibility.py]
import httpx

with httpx.Client(base_url="http://127.0.0.1:8021", trust_env=False) as api:
    for key in ["demo-a", "demo-b"]:
        for resource in ["order", "delivery"]:
            reply = api.get(f"/{resource}/B01", headers={"X-Demo-Key": key})
            detail = reply.json()["status"] if reply.is_success else "-"
            print(key, resource, reply.status_code, detail)
```

```text
demo-a order 200 not_found
demo-a delivery 404 -
demo-b order 200 普通
demo-b delivery 200 empty
```

订单入口将不存在和不可见统一为同一业务结果，供调查图安全结束。发放明细接口会拒绝没有权限的读取，即使调用者跳过了前面的订单检查。两者都不能泄露 B01 的实际发放状态。返回 404 也不应触发自动切换到更高权限账户。

::: details 查看 Java 侧最终的数据范围检查
<<< @/../examples/hybrid/business/src/main/java/lab/business/OrderController.java

注意 `eligible` 再次检查了归属、商品类型、支付状态和发放状态。教学数据不随时间变化。真实订单需要校验当前业务版本、支付时间、适用条款和审批资格，防止人在审批时订单已经发放。
:::

## 为什么工具列表里没有“批准自己”

给 Agent 一个 `approve(task_id)`，再要求它“操作前询问用户”，无法保证实际发生过人审。课堂将写入口留在 Java 的 `POST /tasks/{uid}/approve`，客户端明确触发，调查图只读取证据。内部的 `reserve` 和确认接口需要业务服务标记。服务端以待复核结果生成订单清单，不接收模型指定的工单目标。

迁移到生产前，至少补齐三件事。

1. 服务入口核实用户身份，跨服务校验调用方身份和受限的委托范围。拒绝外部请求自带的内部标记。
2. 将批准绑定到明确的审批人、动作、资源与版本。若审核时内容已变，应重新展示差异并要求再次确认。
3. 在业务系统记录决策人、资源标识、动作、结果、时间与可追踪的关联号。日志避免保存凭据、完整订单正文和整段提示词。

::: details 模型能否在工具参数里增加 owner=bob？
`Order` 开启 `extra="forbid"`，多出来的字段在调用前就被拒绝。即便未来校验器错误地忽略了它，适配器也应该只用任务中可信的 owner。
:::

::: details MCP 把工具标成只读就够了吗？
工具注解帮助客户端决定如何展示和调用。实际的端点、数据库权限与操作实现仍然决定它能做什么。固定 Alice 的 8022 只适合单身份练习，多用户接入必须重新设计身份委托。
:::

## 知道任务号，也不代表能确认工单

下面三步来自 Python 任务服务的 `test_approval_replay`。任务已经等待审批。服务端需要同时判断调用来源、当前状态和回执是否一致。

| 请求 | 结果 | 拒绝原因 |
|---|---|---|
| 普通用户直接请求 reserve | 403 | 缺少本例内部调用标记 |
| 有内部标记，尚未预留就提交回执 | 409 | 状态不允许确认 |
| 预留后提交 T-1，再重放 T-1 | 两次 200 | 同一决定得到同一结果 |
| 最后试图用 T-2 覆盖 T-1 | 409 | 原回执不能被替换 |

教学请求头可以随意构造，不能充当正式的服务认证。这个测试只证明分支执行顺序。生产服务还需要验证调用方身份和操作范围，并让业务账本核对第一张票究竟属于哪笔订单。

**Python Agent 调用 Java 业务系统** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [OWASP 授权检查](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) · [第九篇的多租户边界](../production/tenants) · [幂等与一致性](./consistency)
