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

## 在 IDEA 中运行

1. 从[示例包](/workshop.zip)解压，使用 IntelliJ IDEA 打开 `document-workshop/reconcile/java/pom.xml`。选择项目 SDK 为 JDK 8。
2. 打开 `src/main/java/lab/LedgerService.java`，点击 `main` 左侧绿色运行按钮。运行配置的工作目录选包含这个 `pom.xml` 的 `java` 目录。
3. 打开 [Java 健康入口](http://127.0.0.1:8023/health)，看到 `ready` 表明进程能响应。这个检查没有读取业务文件。
4. 在 PyCharm 打开同一份工程的 `main_reconcile.py` 运行配置，新增环境变量 `RECON_JAVA_URL`，值为 `http://127.0.0.1:8023`，重新启动 Python。只有开启这个选项时，Python 才发布教学快照。
5. 在[工作台](http://127.0.0.1:8022/)运行 REC-017 的两次排查。若只看到 SQLite，检查上一步是否把变量写到了别的运行配置。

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

## PyCharm 动手 · 从外部验证接口

在 `document-workshop` 根目录新建一个练习文件。保持上述两个服务运行，只读取第一行版本号。不要把它写死在代码里。

```python
from pathlib import Path
import httpx

file = Path(__file__).parent / "data" / "reconcile.csv"
with file.open(encoding="utf-8") as source:
    version = source.readline().strip()

headers = {"X-Demo-Key": "demo-a", "X-Snapshot": version}
with httpx.Client(base_url="http://127.0.0.1:8023", trust_env=False) as client:
    for at in ("10:05", "10:12"):
        r = client.get("/business/REC-017", params={"at": at}, headers=headers)
        print(at, r.status_code, len(r.text.splitlines()) - 1)
```

::: details 自测与参考结果 · 怎样让健康检查成功，订单查询却失败
上面的预期是 `10:05 200 0` 和 `10:12 200 1`。把 `headers["X-Snapshot"]` 改成 `"old"`，业务请求返回 409，而健康入口仍返回 ready。此时禁止按响应行数计算业务结果，要先检查状态码。重新运行练习文件恢复真实版本即可。
:::

延伸阅读 · [JDK 8 HttpServer 接口](https://docs.oracle.com/javase/8/docs/jre/api/net/httpserver/spec/com/sun/net/httpserver/HttpServer.html) · [跨进程联调](./integration)

**Java 与 Python 联调及工作台 · 21 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
