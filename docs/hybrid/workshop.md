# 全链路联调、故障演练与架构复盘

最后一次演练，从一个用户问题开始。

> 我已经付款 20 分钟了，为什么还没到账？你能帮我处理吗？

先写下你愿意向用户承诺的内容。查空并不证明最终失败，工单创建也不代表商品已经发放。比较可信的回答是“已确认付款，暂未查到发放记录，已超过普通商品的等待时间。可以提交人工复核”。只有拿到真实回执后，才告诉用户工单已创建。

## 第一轮，把服务接通

从[配套工程](/workshop.zip)解压出 `document-workshop`。默认使用合成订单、课堂规则和离线选择器。首次导入与安装依赖需要联网，运行案例不需要购买模型服务。

| 顺序 | 打开位置 | 点击运行 | 成功信号 |
|---|---|---|---|
| 1 | IDEA，`hybrid/business/pom.xml`，JDK 8 | `lab.business.BusinessApplication` | 8021 开始监听 |
| 2 | PyCharm，工程根目录，Python 3.12 | `main_hybrid.py` | 8020 启动完成 |
| 3 | 保留两个服务，另开 PyCharm 运行窗口 | `verify_hybrid.py` | 出现下方五行关键信息 |

```text [示例输出，追踪号和票号已缩写]
调查 WAITING_APPROVAL review unknown presale trace_id 9593…
写入后中断 504 → APPROVING → SUCCEEDED，相同票号 T-a1c3…
取消后拒绝审批
开发 状态与证据 20/20
预留 状态与证据 10/10
```

第一行从 Java 的 `POST /tasks` 进入，经过 Python 建任务、Worker 调查、Java 查询、Python 规则检索、SSE 和 GET 回读。第二行触发实际 H2 写入，并人为切断后续确认。第三行另起一份任务，验证取消会阻止批准。

最后两行是**单独的图回归**。20 道开发题和 10 道预留题通过 Java 的真实只读接口取证，Python 逐项检查结论、规则证据、角色权限与读取顺序。它们没有逐题写入工单，也没有评测在线模型回答质量。

## 第二轮，在失败处停住

在 IDEA 的 `TaskController.approve` 中，给 `X-Demo-Lose-Reply` 的分支加断点。若要长时间停留，请单步执行请求，避免验证脚本先达到客户端超时。真实写入和模拟断点的位置如下。

```text [同一次审批]
Python 已把任务改为 APPROVING
    ↓
Java 写入 H2 工单 T-7
    ↓
故障开关返回 504，Python 尚无回执
    ↓
客户端对同一任务重放 approve，去掉故障开关
    ↓
Java 用原业务键读回 T-7，Python 确认成功
```

在 PyCharm 运行下面的短脚本可以逐步观察中间状态。把 `uid` 换成你刚刚通过[第 16 章](./async)创建的待审批任务号。用已经成功的任务号会直接读到已有回执。

```python [recover_ticket.py]
import httpx

uid = input("待审批任务号 ").strip()
path = f"/tasks/{uid}"
with httpx.Client(base_url="http://127.0.0.1:8021", trust_env=False,
                  headers={"X-Demo-Key": "demo-a"}, timeout=10) as api:
    before = api.get(path).raise_for_status().json()
    assert before["status"] == "WAITING_APPROVAL"
    failed = api.post(path + "/approve", headers={"X-Demo-Lose-Reply": "1"})
    print(failed.status_code, api.get(path).json()["status"])
    first = api.post(path + "/approve").raise_for_status().json()
    second = api.post(path + "/approve").raise_for_status().json()
    print(first["status"], len(first["receipts"]), first["receipts"] == second["receipts"])
```

```text
504 APPROVING
SUCCEEDED 1 True
```

相同回执还不够证明数据库里只有一行。再运行 IDEA 里的 `BusinessTest.approvalReusesCommittedTicket`，观察故障后恢复和数据库计数断言。一个检查外部行为，一个检查内部不变量。

## 第三轮，验证故障边界

| 要推翻的错误假设 | 如何复现 | 应该观察到 |
|---|---|---|
| 同一键能提交不同内容 | 保持键不变，改 minute | 409 |
| 知道任务号就能拿到结果 | 用 demo-b 查看 demo-a 的任务和事件流 | 404 |
| 上游报错可以当作查空 | 运行 `test_no_invented_empty` | 非法结果被拦截 |
| 已批准的写入还可以随时撤销 | 在 APPROVING 时取消 | 409，保留恢复入口 |
| Worker 接管必须从头开始 | 运行 `test_resume_and_propagate` | 模拟中断，第二次领取跳过已保存订单 |
| 可以提前批准未完成的报告 | 运行 `test_early_reservation_cannot_approve_new_results` | 409，保留待审报告 |

::: details 展开跨服务验收脚本，逐项核对请求、验证和结果
<<< @/../examples/verify_hybrid.py
:::

::: details 展开故障测试，区分模拟时钟、替身网络和真实临时库
<<< @/../examples/tests/test_hybrid.py
:::

## 第四轮，换一个工具入口

保留 8021，在另一个 IDEA 项目中以 JDK 21 运行 `hybrid/ai` 的 `AiApplication`。再用 PyCharm 运行 `verify_hybrid_mcp.py`。除了四笔订单状态，还要看到 `LangGraph + Java MCP review unknown`。最后一行检验两笔订单确实在图中走过 Java MCP。若只看到工具列表，继续查[第 19 章的联调步骤](./mcp-client)。

## 架构复盘

如果从头再做一次，只有一个 Java 团队、两次查询、一条固定规则，可以先让 Java 直接完成判断。加入 Python 的原因应当是已有可复用的图、检索、评测或模型工程积累。引入 MCP 的理由可以是多个客户端需要复用同一工具契约。这两项选择彼此独立。

当前练习没有实现真实登录、自动对账、多机数据库高可用或在线模型效果评估。若准备把它发展成个人项目，可以挑一项补齐，并准备好改动前后对照与失败样本。面试时明确区分实际做过的验证和未来设计。

::: details 自测 · 哪几个结果不能写成“成功率 100%”？
30 条合成题通过，只反映固定策略在这组样本的状态与证据契约。它无法代表线上流量、供应商可用性、长尾权限策略和真实用户满意度。工单场景还需独立核实副作用数量。
:::

::: details 面试追问 · 如果只能保留一个最能说明工程能力的演示呢？
演示“业务写入成功但上游未收到确认”。画出两个数据库的状态，现场注入 504，再重放请求，最后展示唯一约束和 SQL 计数。补充说明跨任务重复开单、报告版本与人工对账仍需业务规则约束。
:::

## 自己动手

在独立练习副本给回归集新增两道边界题。不要修改原预留集，新增一组即可。两道题都查询 A17 两次和 T30 一次，时间分别为 15 与 16 分钟。

::: details 参考解法与验收
在 `verify_hybrid.py` 的 `regression` 中增加一组 cases，把它也交给同一段评分循环。

```python
extra = [
    ("alice", 15, "A17 A17 T30", "wait unknown"),
    ("alice", 16, "A17 A17 T30", "review unknown"),
]
```

把遍历列表改为 `[("开发", DEV), ("新增", extra), ("预留", HOLDOUT)]`。预期新增 2/2。解释为什么 A17 的相邻时点会变、T30 不变、每批只有两份结果，再试着故意写错其中一行，确认验证能捕获错误。
:::

**Java + Python 企业 AI 应用综合实战** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [回到本篇第一章](./intro) · [跨语言服务部署](./deploy) · [Java 审批与工单](./business)
