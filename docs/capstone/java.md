# 用 Java 实现独立业务查询服务

上游同事说「这个业务系统已有 Java 接口，你们接进去就行」。第一件事是把空回执和失败回执分开。对于一笔尚未到达的数据，成功查询应返回带表头的零行结果。完全没有内容的 HTTP 200 则和约定不符。

## 一次查询的约定

本章的 Java 8 服务读取 Python 在导入后生成的一份只读快照。这让我们能在两个进程里制造旧版本、失联和延迟，而无需额外准备业务数据库。模拟的是查询边界，两侧最终来自相同的教学数据。

```http
GET /business/REC-017?at=10:05 HTTP/1.1
Host: 127.0.0.1:8023
X-Demo-Key: demo-a
X-Snapshot: <由工作台生成的当前批次号>
```

```text [正常查空的完整响应体]
order_id,side,tx_id,cents,occurred,visible
```

仅把时间改为 10:12，就应该多出一行 `REC-017,business,BZ-017,10000,10:01,10:12`。这里的 `/account` 查询扣减，`/business` 查询业务，`/orders` 返回两侧记录。三者都接订单编号和时刻。课堂身份是固定标记，禁止把它当作生产登录凭据。

## 哪个进程提供快照

`LedgerService` 在启动时注册查询地址，收到业务请求才会打开文件。`/health` 返回 `ready` 只表示进程可响应。工作台在开启 Java 模式后写入快照，并为每个批次生成版本号。查询带上这个版本号，避免把刚导入的账户记录和上一批业务记录拼在一起。

::: details 可选环境 · IDEA 和 PyCharm 分别运行什么

[示例包](/workshop.zip)中的 `document-workshop/reconcile/java/pom.xml` 对应 JDK 8 服务。IDEA 的主类是 `lab.LedgerService`，工作目录为包含该 `pom.xml` 的 `java` 目录，默认[健康入口](http://127.0.0.1:8023/health)在 8023 端口。

PyCharm 的入口是同一工程的 `main_reconcile.py`，配置 `RECON_JAVA_URL=http://127.0.0.1:8023` 时，[工作台](http://127.0.0.1:8022/)会生成同日快照并使用 Java 读取业务流水。不填时默认单机运行。两边使用同一个数据目录。
:::

## 从请求里读出约束

<<< @/../examples/reconcile/java/src/main/java/lab/LedgerService.java#select [LedgerService.java]

第一行是当前快照编号，第二行是表头。数据从下标 2 开始。数组的第 6 项 `row[5]` 是首次可见时间。用字符串比较成立的前提是校验通过的同日、零补齐 `HH:MM`。如果允许 `9:05`，它反而会排在 `10:12` 后。

这里使用 `split(",", -1)` 只因为写入源已经限制编号、枚举、整数和时间，六个字段都不含逗号或换行。给用户上传的任意 CSV 必须使用有引号语义的解析器，参见[第 6 章](./import)。

| 现象 | 对应分支 | 该做什么 |
|---|---|---|
| 403 | 缺少课堂身份 | 核对请求身份，不能降级成匿名查询 |
| 409 | 批次号不一致 | 重新获取一致快照再查 |
| 503 | 文件不可读 | 核对 IDEA 工作目录、文件权限和 Python 配置 |
| 200 且只有表头 | 查询成功、当前不可见 | 进入宽限期判定 |

## 日期一变，23:59 还能排在 00:01 前面吗

一笔订单有两份业务回执 A 和 B。两份都发生在 3 月 1 日 23:59，A 立即可见，B 到 3 月 2 日 00:02 才可见。站在 3 月 2 日 00:01，只看 `HH:MM` 会把昨天的 A 错当成今天晚上的记录。

```text [日期版快照的完整内容]
v2:batch01
order_id,side,tx_id,cents,occurred,visible
REC-017,business,A,10000,2026-03-01T23:59:00Z,2026-03-01T23:59:00Z
REC-017,business,B,10000,2026-03-01T23:59:00Z,2026-03-02T00:02:00Z
```

```http
GET /v2/business/REC-017?at=2026-03-02T00:01:00Z HTTP/1.1
Host: 127.0.0.1:8023
X-Demo-Key: demo-a
X-Snapshot: v2:batch01
```

这里明确规定 `Z` 代表 UTC，精度到秒。`instant` 先限定格式，再用 [LocalDateTime.parse](https://docs.oracle.com/javase/8/docs/api/java/time/LocalDateTime.html) 检查日期是否合法，最后按 UTC 转为时间点。`firstSeen.isAfter(cutoff)` 的意思是“第一次能看到它时，查询已经结束了吗”。取反就包含了相等的边界。

<<< @/../examples/reconcile/java/src/main/java/lab/LedgerService.java#instant

| 请求与快照 | HTTP | 响应里有哪些数据行 |
|---|---:|---|
| 同日接口用原快照查 10:05 / 10:12 | 200 | 先只有表头，后来有 BZ-017 |
| 日期接口查 3 月 2 日 00:01 | 200 | A |
| 日期接口查 3 月 2 日 00:02 | 200 | A、B |
| 日期接口只传 00:01，或日期填 2 月 30 日 | 400 | 拒绝无效参数 |
| 日期接口拿到旧快照，即使批次号一致 | 409 | 拒绝混读，不能猜昨天还是今天 |
| 日期快照的一行混入 `00:02` | 503 | 数据源无效，不能当作查空 |

日期查询是独立的契约示例。原工作台、MCP 和 CSV 导入仍使用同日格式。生产迁移还需要同时改变写入方、规则日期和上下游校验。只在读取时补一个“今天”会让历史回放失真。

::: details JDK 8 服务收到的完整对照请求

`check_dates` 使用独立临时快照，`remote` 是 HTTPX 客户端。完整的 `test_java_snapshot` 负责编译并启动服务、检查旧快照被拒绝、最后关闭子进程。

<<< @/../examples/tests/test_reconcile_java.py#dated

:::

延伸阅读 · [JDK 8 HttpServer 接口](https://docs.oracle.com/javase/8/docs/jre/api/net/httpserver/spec/com/sun/net/httpserver/HttpServer.html) · [跨进程联调](./integration)

**Java 与 Python 联调及工作台 · 21 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
