# Java 开发者如何选择 AI 技术路线

一个 Java 订单系统收到新需求。客服输入“我付款了，怎么还没到账”，系统要检查支付与发放记录，解释规则，必要时提交人工复核。团队有一套跑在 JDK 8 上的业务系统，还有一个用 Python 写好的调查助手。

这句话里有两种不同的责任。客服需要一段解释，工单系统还需要知道谁有权作出决定。沿着一笔 A17 订单，可以看清各自需要的证据。

| 需求 | 能验证它的证据 | 谁来做 |
|---|---|---|
| 判断用户能否查询 A17 | 认证身份与订单归属 | Java 业务服务 |
| 读取支付、发放状态 | 订单系统的读接口 | Java 业务服务 |
| 根据现有证据选择下一步查询 | 工具轨迹和已有评测用例 | 本例沿用 Python 调查流程 |
| 说明为什么还要等 | 适用规则、业务时点和事实 | 先计算结论，再生成文字 |
| 申请人工复核 | 审批决定和唯一工单号 | 用户批准后由 Java 写入 |

表格中只有调查流程用到了已有的 Python 能力。如果需求缩小到“展示该订单的发放状态”，一次授权查询就能完成。先找出项目真正缺少的能力，才能决定在哪一侧补齐。

## 多等一分钟，客服的回答为什么就变了

课堂订单统一在 10:00 扣款。已确认当前用户有权读取，商品是普通商品，适用条款 A1。成功查空且**超过** 15 分钟，才建议复核。只要换一个输入，业务建议就可能不同。

小程序只用 Java 8 标准库。`delivery` 是查到的发放状态，`minute` 是扣款后经过的分钟数。读到 `return`，这一笔就有了答案，后面的判断不会再执行。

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

[第九篇的综合实验](../production/workshop)已经能接受一批任务、保存每单结果、等待审批。它的 Worker 会在本进程创建一个 Python MCP 服务。其中 `mcp_workshop/server.py` 的 `query_delivery` 从课堂样本读取发放事实。

现在设想物流数据只存在于 Java 系统。把“去哪里读数据”移出判定逻辑，保留相同的订单号和有效返回值，就能先小范围替换取数方式。

```text
第九篇    Python 调查 → 本地工具 → 本地样本
第 04 章  Python 读取 → HTTP GET /delivery/A17 → Java 业务服务
第 25 章  Java 接单 → Python 排查 → Java 读取事实 → Python 保存结论
```

联调时给同一身份、同一订单和同一时点，先比对 `order_id` 和 `status`，再看最终建议。若只比较自然语言回答，无法分清问题来自工具返回、规则判定还是模型措辞。

## 这一篇有两条路线，如何衔接

想先接上已有业务，可以顺着第 04 章读到[第 13 章的请求契约](./contract)，再看第 14–17、20–28 章的任务和审批。第 05–12 章用独立的 Java 21 工程讲模型、工具和检索，第 18–19 章再用它提供 MCP 工具。只看第一条路线时，原来的 Java 8 工程无需升级。

以下文件名以下载包解压后的 `document-workshop` 为根。直接看仓库时，同一目录叫 `examples`。

| 你要验证的能力 | 打开方式 | 环境 |
|---|---|---|
| 保持存量服务可用 | IDEA 打开 `hybrid/business` 的 Maven 工程 | JDK 8，[Spring Boot 2.7.18](https://docs.spring.io/spring-boot/docs/2.7.18/reference/html/getting-started.html) 本机教学 |
| 学习 Java 调用模型、工具和 MCP | IDEA 单独打开 `hybrid/ai` | JDK 21 |
| 运行调查、任务与评测 | PyCharm 打开工程根目录 | Python 3.12 |

两个 Java 工程分开导入。AI 工程使用的 [Spring Boot 3.5](https://docs.spring.io/spring-boot/3.5/system-requirements.html) 要求至少 Java 17，[LangChain4j 的入门文档](https://docs.langchain4j.dev/get-started/)也列出了 Java 17 的最低要求。让老系统通过 HTTP 访问新能力，可以把整个业务系统的 JDK 升级和 AI 实验分开验证。不要直接向线上服务复制存量教学依赖。

如果 IDEA 提示 `invalid target release: 21`，先看 Project SDK，再看 Maven Runner 使用的 JRE 和运行配置选择的 JDK。只修改编辑器的 Language level 无法替换执行编译的 JDK。具体启动次序见[实验说明](../reference#hybrid)。

::: details 没有模型密钥，还能验证什么？
可以验证授权、查询结果、超过宽限期的边界、跨服务超时和重复审批。离线模型还可以检查输入如何组装、输出如何校验。真实模型的回答质量、费用和首字延迟要另外测量。
:::

::: details 为什么先接只读查询？
让旧数据源和新数据源针对同一批合成输入返回可比的事实，改错了可以切回。写工单涉及已发生的外部操作，重复请求可能引起重复处理。需要先设计业务键和对账，再迁移写操作。
:::

## 加入预售商品时，判断应放在哪一层

P40 和 A17 都可能查空，但预售商品还要看约定日期。假设两笔都已经付款，时间都是第 20 分钟。

| 发放证据 | 商品 | 下一步 |
|---|---|---|
| empty | 普通 A17 | 看宽限期，已超过 15 分钟，进入复核 |
| empty | 预售 P40 | 查预售条款与约定日期 |
| timeout | 任意商品 | 保留未知，不能断定没有发放 |

顺序很重要。先确认发放查询是否可靠，再决定要查哪条规则。业务系统负责提供可信的发放事实和商品类型，调查程序据此走不同分支。

**Java 与 Python 混合 AI 应用架构** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [LangGraph 的持久化与人工干预](https://docs.langchain.com/oss/python/langgraph/overview) · [第九篇的事实与判定分层](../production/architecture)
