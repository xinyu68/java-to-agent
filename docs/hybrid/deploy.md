# 跨语言服务测试与部署

Java 直接查询 A17 成功，提交调查却收不到 Python 的响应。如何快速判断问题来自代码、契约，还是部署环境？

## 按最短路径选择验证层次

| 想知道什么 | 入口 | 仍然不能证明什么 |
|---|---|---|
| 错误响应会不会被当成空结果 | PyCharm 中 `test_no_invented_empty` | Java 实际返回的字段是否匹配 |
| 业务入口是否保持请求键、身份和 SSE | IDEA 中 `BusinessTest`，使用可控上游 | Python 图是否真的跑过 |
| Java AI 代码能否按预期调用 | IDEA 中 `hybrid/ai` 的测试目录 | 真实模型的质量、费用与时延 |
| 实际跨进程契约是否相符 | Java 业务服务 + `main_hybrid.py` + `verify_hybrid.py` | Java MCP 连接是否正常 |
| 工具协议能否互通 | 两个 Java 服务 + `verify_hybrid_mcp.py` | 多用户生产授权是否完备 |

先在自己改动的层次运行一条最便宜的验证，再跨过改变过的服务边界。比如把 `order_id` 改成了 `orderId`，Java 测试如果也一起改了字段，也许仍然全绿。原来的 Python 客户端会在结果校验处失败，这正是保留一份旧消费者测试的原因。

::: details 可选复现 · 用 IDE 打开两项服务

1. 用 IDEA 把 `hybrid/business/pom.xml` 当作 Maven 项目打开，选择 JDK 8，等导入成功，运行 `BusinessApplication.main`。看到监听 8021 后保留运行窗口。
2. 用 PyCharm 打开解压后包含 `main_hybrid.py` 的根目录，选择已装配套依赖的 Python 3.12 解释器，右键运行 `main_hybrid.py`。API 和一个后台 Worker 在同一进程中启动。
3. 在 PyCharm 另开运行配置，右键 `verify_hybrid.py`。它会向本机教学服务提交合成订单，写入教学工单，并通过两个身份运行 30 条回归题。无需启动 8022。

默认端口下的脚本输出见[第 28 章](./workshop)。
:::

## 对照两个地址，看清谁在发请求

这里看的是 `hybrid/compose.yaml`。根目录同名文件属于第九篇，服务不同。使用容器时宿主机的 8021 不能同时被 IDEA 里的服务占用。

<<< @/../examples/hybrid/compose.yaml

第一次看这份文件，只跟踪一个去程和一个回程。

```text [两个容器与一个宿主入口]
宿主 PyCharm → 127.0.0.1:8021 → business 容器
business → http://agent:8020/tasks → agent 容器
agent → http://business:8021/delivery/A17 → business 容器
```

容器中的 `127.0.0.1` 指向该容器自己。服务名通过 Compose 网络解析。宿主只暴露回环地址上的 8021。Python 容器不向宿主发布 8020，运行在容器里的 Worker 同样能调用 Java。两套数据库用不同的卷，重建容器和删除数据卷的后果也不同。

`agent` 的健康检查确认 HTTP 已就绪，它没有先去请求 `business`。如果两端都要等到对方健康才肯启动，就会互相等待。Java 启动后，仍需额外做一次受认证的业务读取，才能判断两端何时适合联调。

::: details 查看两个镜像如何把运行依赖与源码放在一起
**Python 镜像**从配套工程根目录构建。`hybrid/Dockerfile.dockerignore` 决定允许进入构建上下文的材料。

<<< @/../examples/hybrid/Dockerfile

**Java 镜像**从 `hybrid/business` 构建，先在 Maven 环境运行测试并生成 jar，再把可执行包交给单独的运行环境。

<<< @/../examples/hybrid/business/Dockerfile
:::

## 健康检查通过，业务为什么仍拿不到结果

保持 Compose 运行，仍可从宿主 PyCharm 直接运行 `verify_hybrid.py`，默认访问本机 8021。若出现连接拒绝，先看 8021 的端口映射。若查询单笔订单成功、提交任务却返回 502，重点看 `HYBRID_PYTHON_URL` 与 Python 容器日志。若任务受理成功却没有有效证据，反向检查 `HYBRID_JAVA_URL`。

课堂为了方便调试，FastAPI 与 Worker 共进程。需要独立调整并发、隔离任务崩溃或滚动发布时，参考[第九篇的独立 Worker](../production/compose)，再处理独立存储、租约和版本兼容。不要直接把单机 SQLite 教学配置扩成多个跨主机副本。

::: details 为什么不把 8022 加进每一次启动？
主线通过业务 REST 取数，MCP 是另一个需要单独验收的适配方案。让不参与此次请求的进程成为强依赖，会增加定位故障的成本。做协议实验时按第 19 章启动它。
:::

::: details 升级接口先发布哪一端？
先让消费者兼容新旧字段和可识别的未知状态，验证旧响应，再发布新生产者。若是添加可选字段而旧消费者禁止额外字段，也要先改消费者。只有确认旧消费者已退出，才能收紧协议或移除兼容处理。
:::

## 同一个 A17，把故障放进不同方向

`verify_hybrid_paths.py` 在临时目录中启动 Java 8 业务服务和 Python API。每个地址都指向本机回环接口，端口按运行情况分配。下面逐次改变一处连接条件。

| 故障点 | 发生了什么 | 对外看到什么 |
|---|---|---|
| Java → Python，地址连到错误服务 | 对方接收请求后直接断开，没有有效 HTTP 响应 | 提交得到 502 |
| Java → Python，读超时 | 对方等待 5 秒，普通请求的读超时为 4 秒 | 提交得到 504 |
| Python → Java，回程地址没有监听 | Java 直接读 A17 成功，Python 也已经受理，Worker 查不到订单事实 | 202 后任务结束，单笔 unavailable |
| 恢复回程，换键发起新的调查 | 业务接口恢复，20 分钟已超过宽限期 | 新任务 review，旧任务仍为 unavailable |

未监听端口不保证一律得到 502。连接被迅速拒绝、等待连接超时和读超时可以走不同的异常分支。在一组 Windows 回环检查中，Java 先到达 1 秒建连超时，实际返回了 504。还得查失败阶段，不能从状态码反推唯一原因。

```text
去程 closed 502
去程 slow 504
直查 empty，回程故障 unavailable，新任务 review，旧报告未改写
```

::: details 回程实测 · 原任务与新任务分开检查

这里由脚本控制 Worker 的调用时机，`wrong` 指向没有监听的端口。`create` 每次生成独立提交键。已经形成的报告保留当时取得的事实。

<<< @/../examples/verify_hybrid_paths.py#reverse [verify_hybrid_paths.py · 先错配再恢复]

复现这组检查时，IDEA Maven 面板在 `hybrid/business` 执行 `package`，确保系统的 Java 命令能运行该包。在 PyCharm 运行根目录的 `verify_hybrid_paths.py`。脚本自己启动和停止临时服务，不依赖已经运行的 8020 或 8021。
:::

上面验证了本机真实 HTTP 方向和故障响应。Compose 已做配置解析，容器内服务名解析和数据卷持久化仍需容器引擎另行验证。

**跨语言系统的生产级工程问题** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [Compose 网络与服务发现](https://docs.docker.com/compose/how-tos/networking/) · [第九篇部署与启动顺序](../production/compose) · [综合实战设计](./design)
