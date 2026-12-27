# 跨语言 API 契约设计

Java 调试器里看见 `minute=20`，Python 日志中也有 `20`，接口却返回 422。把序列化后的请求体打印到本机，才发现一分钟有两种写法，`20` 和 `"20"`。**写接口契约时要描述线上实际传输的 JSON 类型，不能只列出两边的类名。**

## 一份可以核对的请求

下面是 Java 入口接受的课堂请求。订单 A17 和 T30 以 10:00 为共同起点，`minute` 表示调查时点为 10:20。这里只用合成身份与模拟时钟。

```http
POST /tasks HTTP/1.1
Host: 127.0.0.1:8021
Content-Type: application/json
X-Demo-Key: demo-a
Idempotency-Key: lesson13-a

{"orders":["A17","T30"],"minute":20}
```

- 身份和幂等键放在请求头里。`Idempotency-Key` 允许 1 至 80 个英文字母、数字、下划线或短横线。同一身份下，原键要和原请求体一起重放。
- `orders` 有 1 到 8 项，每项是一个大写英文字母加两位数字。`B01` 中的前导零属于标识的一部分。
- `minute` 是 0 到 59 之间的整数。实际业务应当使用经过核实的业务时点，不能让用户决定何时算超期。
- 请求体只收这两个字段。多余的 `owner` 不会改变任务身份。

响应为 202 时拿到了任务快照。新提交可见 `task_id`、`status`、`results`、`receipts` 等字段。重放时可能已经有结果了。只看到 202 就直接读取第一条结果，容易在空数组上越界。

## 20 和字符串里的 20 在哪一步分开

<HybridLab mode="contract" />

先只看 Python 收到请求体后的处理。用 `model_validate_json` 可以控制输入字面量，不需要启动服务。`strict=True` 限制类型转换，`extra="forbid"` 负责拒绝意外字段，两项各自解决不同的问题。

```python [batch_contract.py]
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError

OrderID = Annotated[str, Field(pattern=r"^[A-Z][0-9]{2}$")]


class Batch(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    orders: list[OrderID] = Field(min_length=1, max_length=8)
    minute: int = Field(ge=0, le=59)


def inspect(raw: str):
    try:
        print(Batch.model_validate_json(raw).model_dump())
    except ValidationError as exc:
        for err in exc.errors():
            print(err["loc"], err["type"])


inspect('{"orders":["A17","T30"],"minute":20}')
inspect('{"orders":["A17"],"minute":"20"}')
inspect('{"orders":["A17","17"],"minute":20}')
inspect('{"orders":["A17"],"minute":20,"owner":"bob"}')
```

```text
{'orders': ['A17', 'T30'], 'minute': 20}
('minute',) int_type
('orders', 1) string_pattern_mismatch
('owner',) extra_forbidden
```

`loc` 是字段位置，数组下标从 0 开始。第三行指向第二个订单号。经 FastAPI 处理后，错误位置还可能多出 `body` 或 `header` 前缀，方便区分要修复哪一层。

## Java 这一侧为什么保留原始字节

本例 Java 的 `TaskController.submit` 使用 `@RequestBody byte[] body`。入口先校验课堂身份，再把原始 JSON 交给 FastAPI 的 `Batch` 处理。这样在联调阶段，Python 仍能看到字符串分钟数。若先把数据反序列化到 Java DTO，再重新序列化，宽松的类型转换可能在传输前就抹平了错误。

如果 Java 也负责拒绝无效业务请求，可以在独立服务中按相同规则定义 DTO。下面是 Java 8 搭配 `javax.validation` 的字段示意。需要支持[容器元素约束的 Bean Validation 2.0](https://beanvalidation.org/2.0/spec/) 实现，并在 [MVC 的请求体参数](https://docs.spring.io/spring-framework/reference/web/webmvc/mvc-controller/ann-methods/requestbody.html)中启用校验。此段只说明约束如何对齐，课堂转发工程没有引入这项依赖。

```java [BatchRequest.java]
import java.util.List;
import javax.validation.constraints.Max;
import javax.validation.constraints.Min;
import javax.validation.constraints.NotNull;
import javax.validation.constraints.Pattern;
import javax.validation.constraints.Size;

public class BatchRequest {
    @NotNull
    @Size(min = 1, max = 8)
    public List<@NotNull @Pattern(regexp = "[A-Z][0-9]{2}") String> orders;

    @NotNull
    @Min(0)
    @Max(59)
    public Integer minute;
}
```

这里选 `Integer` 可以区分“没传分钟”和“传了 0”。注解检查的是转换后的对象。要拒绝字符串数字和未知字段，还需要约束 JSON 解析器并编写原始请求测试。Spring Boot 3 新项目使用 `jakarta.validation` 命名空间，不要照搬旧模块的导包。

## 除了订单号，哪些类型最容易出错

| Java / Python | 建议的网络表示 | 联调反例 |
|---|---|---|
| `Long` / `int` 标识 | 可能超出前端安全整数范围的 ID 用十进制字符串 | `9007199254740993` 经普通 JS 数字解析可能变值 |
| `BigDecimal` / `Decimal` | 约定币种、精度和舍入，传小单位整数或十进制字符串 | 二进制浮点直接计算金额 |
| `OffsetDateTime` / 带时区的 `datetime` | 保留 UTC 偏移，例如 `2026-01-01T10:20:00+08:00` | Java 裸时间被另一端当成 UTC |
| 枚举 | 稳定的字符串代码，约定未知值处理 | 新增 `timeout` 被旧客户端当成 `empty` |
| `List` / `list` | 分别约定缺字段、`null` 和空数组 | 字段丢失被自动填为默认列表 |

## 契约文件和实际请求分别能证明什么

FastAPI 在 [本机 OpenAPI 描述](http://127.0.0.1:8020/openapi.json)中用 `$ref` 指向 `components.schemas.Batch`。沿 `POST /tasks` 的 `requestBody` 找过去，可以确认订单必须是 1 到 8 个字符串、分钟数必须是 0 到 59 的整数，且不收额外字段。

如果有人把上限放宽到 9，而调用侧仍按最多 8 单分批，检查文档结构就能发现分歧。`drift` 在内存里改动一份副本，原文件不变。

::: details 从实际接口的文档中定位这次变化

<<< @/../examples/verify_hybrid_paths.py#schema [verify_hybrid_paths.py · OpenAPI 对照]

```text
原版 1–8，漂移到 9 已检出
```
:::

但 `20.0` 的数学值也是整数。要知道解析后能不能通过严格校验，需要把原始 JSON 真正送过两端。下面是经 Java 8 入口转发给 FastAPI 的记录。每一行都用 Bob 的合法身份和新的提交键，排除了鉴权及重放冲突。

```text
{"orders":["B01"],"minute":20.0} 422 int_type
{"orders":["B01"],"minute":"20"} 422 int_type
{"orders":["B01"],"minute":20} 202 B01
```

前两行依次解析为浮点数和字符串，失败位置都在 `body → minute`。第三行才是整数。读取实际任务表，订单仍是字符串 `B01`。若 Java 在转发前把三条都转成整数，这个差别就消失了。

::: details 发送原始字节与核对存储结果

<<< @/../examples/verify_hybrid_paths.py#samples [verify_hybrid_paths.py · 三份请求]
:::

::: details 给严格请求增加一个可选字段，先升级谁？
先让接收端接受新增字段，确认新旧请求都能处理，再让发送端写入。若旧服务还在接流量，`extra="forbid"` 会拒绝旧版本不认识的字段。还要考虑用旧幂等键重放时，新增字段是否改变了请求含义。
:::

::: details 为什么某次请求返回 409，改成随机键后却成功了？
在本例，提交时同一身份和键已经绑定不同请求体，会产生 409。随机键表示另一个业务意图，可能导致重复任务。先核对调用者、原键和请求体，确认确实是新操作才换键。审批阶段的 409 还可能来自任务状态冲突。
:::

## 0、空值和缺字段也有区别

第 0 分钟表示刚扣款，满足 `ge=0`。`null` 是显式给了一个空值，严格整数校验返回 `int_type`。整个 `minute` 字段没出现时，没有默认值可用，报的是 `missing`。这也是 Java 示例用 `Integer` 保留缺值信息的原因。

**Java 与 Python 混合 AI 应用架构** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [Pydantic 严格模式](https://docs.pydantic.dev/latest/concepts/strict_mode/) · [FastAPI 请求体](https://fastapi.tiangolo.com/tutorial/body/) · [OpenAPI 3.1.1](https://spec.openapis.org/oas/v3.1.1.html) · [JSON 数值互操作性](https://www.rfc-editor.org/rfc/rfc8259.html#section-6)
