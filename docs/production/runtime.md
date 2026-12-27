# 服务运行与生产运维

部署新版时，一个实例刚领到 8 笔订单，另外两个实例还在处理查询请求。如果直接停止全部进程，调用方可能看到连接中断，旧任务也要重新等待租约。更稳妥的做法是先停止接收新工作，再处理或交还已有任务。

## 两种 Worker 不能混在一起

Uvicorn 的 Worker 是处理 HTTP 的服务进程。第九篇的 Worker 是独立的业务任务消费者。把前者从 1 增加到 4，只会增加接收 HTTP 的进程，不会自动多出 3 个订单调查消费者。两个进程各自创建的内存字典、缓存和连接池也相互独立。

假设单个连接池最多允许 5 个并发连接，4 个 API 进程加 2 个任务消费者，每个进程各自持有一个这样的池，就要按最多 30 个连接估算。这只是练习数字，实际还要纳入池的额外连接、迁移任务、管理连接和数据库余量。

## 活着、就绪和有能力完成任务

- **存活**表示进程能处理基本请求。不要把所有下游的短暂异常都变成反复重启的理由。
- **就绪**表示当前实例还愿意接收某类工作。数据库不可写时，依赖数据库受理任务的 API 需要考虑停止接收新请求。
- **业务可用**还要检查真实任务能否被领取，依赖是否正常，队列有没有持续积压。仅靠 HTTP 200 无法证明三单调查能跑完。

这里用 TestClient 进入和退出 FastAPI 生命周期。程序在同一个进程里切换到维护状态。每行左边是存活响应，右边是就绪响应。

<<< @/../examples/production_labs/p22_runtime.py [production_labs/p22_runtime.py]

```text
200 200
200 503
释放资源
```

`with TestClient(app)` 会在进入时启动应用并在离开时结束生命周期。这里没有发送真实操作系统信号，503 是练习程序主动返回的结果。综合项目用 `/health/live` 和 `/health/ready`，其中 ready 验证任务表可读。它不承诺数据库可写，也不验证每个模型供应商。

## Kubernetes 如何处理第二行的 200 和 503

假设应用在两个 Pod 里运行。Pod 是运行容器的单元。上面的脚本测到的是 HTTP 状态，下图按 Kubernetes 默认的就绪路由规则推演控制面和流量的变化。

```text
Deployment → ReplicaSet → Pod A   live 200   ready 200
                       ↘ Pod B   live 200   ready 503

新请求 → Service → 已就绪的 Pod A
                    Pod B 暂时退出常规流量
```

Deployment 管理版本和期望副本数，ReplicaSet 维持副本。节点上的 kubelet 负责探测。B 的就绪探测失败达到阈值，路由信息更新后，Service 的常规新流量避开它。已有连接可能还在继续。单凭这个 503 不会重启容器。

B 恢复就绪后能重新接流量。若失败的是存活探测并达到阈值，kubelet 才会按相关策略终止并重启容器。对于主动从数据库领任务的 Worker，摘掉 HTTP 流量仍挡不住下一次轮询。

具体规则见 [Kubernetes 探针](https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/)与 [Pod 终止过程](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)。

## 按这个顺序停止任务进程

| 阶段 | 做什么 | 失败后怎么办 |
|---|---|---|
| 收到停止信号 | 设置停止标记 | 若进程已经被强制结束，靠租约超时接管 |
| 当前批次执行中 | 继续按单保存已完成的结果 | 已保存的订单可以跳过 |
| 到达停止窗口 | 不领取下一批，关闭连接 | 未完成的只读操作可以在接管后重放 |
| 新实例接管 | 核对尝试代次，再写结果 | 拒绝旧实例迟到的写入 |

综合项目从收到停止信号起不再主动领取下一批。容器给了 25 秒正常退出窗口，单笔调查的等待上限为 15 秒，租期为 30 秒。8 笔串行执行可能远超 25 秒，因此必须保留接管方案。超时限制也不能保证阻塞的库函数立刻结束。

::: details 展开进程入口和停止逻辑
<<< @/../examples/main_production.py [main_production.py]
:::

### 同时排了两批订单，停在哪一笔

本例把停止标志放在外层领取循环。正常退出时，停止信号会设置这个标志。测试直接设置同一个标志，精确卡在第一批写完 D20 的位置，不依赖操作系统何时调度信号。

| 时刻 | 第一批 D20、T30 | 第二批 |
|---|---|---|
| 首次领取 | RUNNING | QUEUED |
| D20 已保存，停止标志置位 | 当前批次继续查 T30 | 仍未领取 |
| 第一批正常收尾 | SUCCEEDED | 仍为 QUEUED |
| 新实例开始领取 | 无需重复处理 | 领到第二批 |

::: details 这三项状态怎样得到验证

这里的 `storage` 提供临时任务库和测试时钟。`after_save` 在保存一笔结果后调用，`stop.set()` 重复执行也维持停止状态。

<<< @/../examples/tests/test_production_paths.py#graceful [test_production_paths.py · 停止领取]
:::

## 资源限制还需要测什么

用一组固定任务记录 CPU、内存峰值、连接池等待和队列最老任务年龄。在相同负载下逐个调整并发、CPU 和内存上限。若排队增加而模型供应商已经限流，优先处理下游配额。运行多个容器时要分别计算每个进程的缓存、模型权重、线程和连接开销。

::: details Worker 打印启动成功，是否能关闭队列告警？
不能。看它是否持续领取并完成任务、是否能访问下游，以及积压能否逐渐下降。进程存在却没有执行资格、连错数据库或一直被限流，都可能让积压持续。
:::

::: details 为什么租期要长于正常处理间隔？
租期太短会让旧实例仍在工作时新实例开始重复调查。租期太长会推迟故障接管。应按最长续租间隔、调度停顿和时钟误差设计，并用尝试代次约束写入。跨主机系统通常还需要统一可信时间源。
:::

## 服务在流式输出，为什么用户要等到最后

第三篇的[流式响应](../fastapi/sse)把内容分成 `chunk` 和 `done` 两个事件。中间多了代理，服务端写出去的时间和客户端读到的时间就有可能相差很大。

`verify_production_proxy.py` 先直接连接，再经本机 Nginx 转发。服务端发出首段后等客户端确认，收到确认才生成结束事件。这样可以区分“客户端确实先看到首段”和“等到结束才一次读到两段”。下方摘录两次运行的事件记录。

```text
直连
chunk 已生成结束事件 False
done 已生成结束事件 True
经过 Nginx
chunk 已生成结束事件 False
done 已生成结束事件 True
```

最关键的是两行 `False`。客户端读到首段时，结束事件还没生成。这里用 `proxy_buffering off` 关闭该路径的响应缓冲，`proxy_read_timeout` 约束两次读取上游响应之间的等待。两条路径都通过了顺序检查，没有据此比较吞吐量或推断其他代理一定延迟。[Nginx 代理配置说明](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_buffering)

::: details 可选复现 · 临时 Nginx 配置从哪里来

脚本需要本机有 Nginx。如果可执行文件不在 PATH 中，PyCharm 的运行配置可用 `NGINX_BIN` 指向该文件。脚本只监听回环地址，配置、日志和 PID 都放在单独的临时目录。

下方是完整脚本，依赖下载包中的 `web.f17_live`。`proxy(url)` 取得临时目录和空闲端口，再用 f 字符串生成配置。`{port}` 和 `{url}` 会被实际端口、上游地址替换，双写的花括号生成 Nginx 配置里的一层花括号。

<<< @/../examples/verify_production_proxy.py [verify_production_proxy.py]
:::

**部署、发布与生产实战** · [本篇目录](../catalog#production) · [实验环境与复现](../reference#production)

延伸阅读 · [FastAPI 多进程部署](https://fastapi.tiangolo.com/deployment/server-workers/) · [Uvicorn 资源和超时配置](https://uvicorn.dev/settings/) · [Compose 停止与清理](https://docs.docker.com/reference/cli/docker/compose/down/)
