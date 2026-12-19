# Java 开发者如何选择 AI 技术路线

一个 Java 订单系统收到新需求。客服输入“我付款了，怎么还没到账”，系统要检查支付与发放记录，解释规则，必要时提交人工复核。团队有一套跑在 JDK 8 上的业务系统，还有一个用 Python 写好的调查助手。

**你会先改哪一个接口？** 先在纸上把这句话拆成几项可以独立验收的工作。

| 需求 | 能验证它的证据 | 谁来做 |
|---|---|---|
| 判断用户能否查询 A17 | 认证身份与订单归属 | Java 业务服务 |
| 读取支付、发放状态 | 订单系统的读接口 | Java 业务服务 |
| 根据现有证据选择下一步查询 | 工具轨迹和已有评测用例 | 本例沿用 Python 调查流程 |
| 说明为什么还要等 | 适用规则、业务时点和事实 | 先计算结论，再生成文字 |
| 申请人工复核 | 审批决定和唯一工单号 | 用户批准后由 Java 写入 |

表格中只有调查流程用到了已有的 Python 能力。如果需求缩小到“展示该订单的发放状态”，一次授权查询就能完成。先找出项目真正缺少的能力，才能决定在哪一侧补齐。

## 先验证一条会影响客服答复的分支

课堂订单统一在 10:00 扣款。已确认当前用户有权读取，商品是普通商品，适用条款 A1。成功查空且**超过** 15 分钟，才建议复核。只要换一个输入，业务建议就可能不同。

把下面这个类粘到 IntelliJ IDEA 的 `DeliveryCheck.java`，点击 `main` 左边的运行按钮。它只用 Java 8 标准库。

```java [DeliveryCheck.java]
public class DeliveryCheck {
    static String suggest(String delivery, int minute) {
        if ("sent".equals(delivery)) {
            return "delivered";
        }
        if (!"empty".equals(delivery)) {
            return "unknown";
        }
        return minute <= 15 ? "wait" : "review";
    }

    public static void main(String[] args) {
        System.out.println(suggest("empty", 15));
        System.out.println(suggest("empty", 16));
        System.out.println(suggest("timeout", 20));
        System.out.println(suggest("sent", 20));
    }
}
```

```text
wait
review
unknown
delivered
```

第一行恰好到达宽限期末，第二行才越过边界。第三行只知道发放查询超时，不能把“没得到证据”写成“查到的记录为空”。第四行有直接证据，已经不需要计算超期。

这里用 `unknown` 保守地处理其余输入。实际联调还要在适配器中先检查上游枚举。若收到拼错的 `emty`，应记录契约错误并中止这一轮判定，避免故障被归进普通的业务未知。预售、未支付和不可见订单也要走各自的分支。

## 从已有工程找出第一个替换点

[第九篇的综合实验](../production/workshop)已经能接受一批任务、保存每单结果、等待审批。它的 Worker 会在本进程创建一个 Python MCP 服务。假如你在 PyCharm 里给 `examples/mcp_workshop/server.py` 的 `query_delivery` 加断点，调用读取的是课堂样本。

现在设想物流数据只存在于 Java 系统。把“去哪里读数据”移出判定逻辑，保留相同的订单号和有效返回值，就能先小范围替换取数方式。

```text
第九篇    Python 调查 → 本地工具 → 本地样本
第 04 章  Python 读取 → HTTP GET /delivery/A17 → Java 业务服务
第 25 章  Java 接单 → Python 排查 → Java 读取事实 → Python 保存结论
```

联调时给同一身份、同一订单和同一时点，先比对 `order_id` 和 `status`，再看最终建议。若只比较自然语言回答，无法分清问题来自工具返回、规则判定还是模型措辞。

## 打开哪个工程，选择哪个 JDK

| 你要验证的能力 | 打开方式 | 环境 |
|---|---|---|
| 保持存量服务可用 | IDEA 打开 `examples/hybrid/business` 的 Maven 工程 | JDK 8，[Spring Boot 2.7.18](https://docs.spring.io/spring-boot/docs/2.7.18/reference/html/getting-started.html) 本机教学 |
| 学习 Java 调用模型、工具和 MCP | IDEA 单独打开 `examples/hybrid/ai` | JDK 21 |
| 运行调查、任务与评测 | PyCharm 打开 `examples` | Python 3.12 |

两个 Java 工程分开导入。AI 工程使用的 [Spring Boot 3.5](https://docs.spring.io/spring-boot/3.5/system-requirements.html) 要求至少 Java 17，[LangChain4j 的入门文档](https://docs.langchain4j.dev/get-started/)也列出了 Java 17 的最低要求。让老系统通过 HTTP 访问新能力，可以把整个业务系统的 JDK 升级和 AI 实验分开验证。不要直接向线上服务复制存量教学依赖。

如果 IDEA 提示 `invalid target release: 21`，先看 Project SDK，再看 Maven Runner 使用的 JRE 和运行配置选择的 JDK。只修改编辑器的 Language level 无法替换执行编译的 JDK。具体启动次序见[实验说明](../reference#hybrid)。

::: details 自测 · 没有模型密钥，还能验证什么？
可以验证授权、查询结果、超过宽限期的边界、跨服务超时和重复审批。离线模型还可以检查输入如何组装、输出如何校验。真实模型的回答质量、费用和首字延迟要另外测量。
:::

::: details 面试追问 · 为什么先接只读查询？
让旧数据源和新数据源针对同一批合成输入返回可比的事实，改错了可以切回。写工单涉及已发生的外部操作，重复请求可能引起重复处理。需要先设计业务键和对账，再迁移写操作。
:::

## 自己动手

在 IDEA 给上面的 `suggest` 增加一个布尔参数 `presale`。只有已确认查空的预售订单才走 `presale` 分支。先猜一猜“预售且发放超时”会走哪里。

::: details 展开参考解法与验收结果
把方法签名改为 `static String suggest(String delivery, int minute, boolean presale)`。原来的四次调用都在末尾补上 `false`。在两个提前返回之后、计算分钟数之前加入以下代码。

```java
if (presale) {
    return "presale";
}
```

继续在 `main` 末尾添加两行。

```java
System.out.println(suggest("empty", 20, true));
System.out.println(suggest("timeout", 20, true));
```

前四行不变，新两行依次为 `presale`、`unknown`。如果两行都是 `presale`，说明预售判断抢在发放证据检查之前执行了。
:::

**Java 与 Python 混合 AI 应用架构** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [LangGraph 的持久化与人工干预](https://docs.langchain.com/oss/python/langgraph/overview) · [第九篇的事实与判定分层](../production/architecture)
