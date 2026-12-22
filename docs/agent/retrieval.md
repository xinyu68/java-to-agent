# 让 Agent 使用知识库

“只要用户提到订单，就检索到账说明”看似省心。可发放服务超时时，即使查到一百条规则，也无法证明这笔订单从未发放。把检索做成可选择的动作，可以在不适合的地方跳过它。

## 将第五篇变成一个只读工具

1. 业务侧给出状态。仅当发放查询成功且没有记录，才需要判断宽限期。
2. 用商品类型组织检索词。身份和观察日期由应用提供。
3. 从可见文档中用 BM25 取前三条，再核对是否包含经业务确认的条款。
4. 给回答层返回规则编号与原文。找不到适用条款时明确停止。

`DOCS` 包含普通规则 A1、预售例外 A2、未来版本 V2 和其他用户的 B1。`DAY` 固定在 2026 年 6 月 1 日。`visible` 按用户和日期过滤，`bm25` 计算关键词分数，`ordered` 返回按得分排序的编号。实现见[第五篇 BM25](../rag/bm25)。

## 实验一，先把单独的规则工具做对

先只问一件事。已经核实付款，发放服务也成功查空，现在能引用哪条规则？`source` 是文档集合，`owner` 和 `day` 必须来自服务端。`lookup` 的三个出口分别表示不用查、资料不足、拿到带编号的原文。没接模型也能测完这三个出口。

<<< @/../examples/agent_labs/a08_retrieval.py [agent_labs/a08_retrieval.py]

```text
跳过检索
{'id': 'A1', 'text': '普通商品自扣款成功起允许延迟 15 分钟。超过宽限期仍未到账才登记异常。'}
{'id': 'A2', 'text': '预售商品不适用普通商品的宽限期。请按商品页约定的发货日核对。'}
证据不足
证据不足
```

第二份返回允许等 15 分钟，第三份明确排除这条规则。仅凭“到账”两字选择第一条，可能把预售订单误判为异常。这里将商品类型与条款编号的对应关系写在代码里，便于检查检索是否命中。正式系统可以用审核过的规则表维护映射。

`CUT` 是 7 月 1 日。普通商品的新版本 V2 当天已可见，但当前代码只批准了 A1 和 A2。不能因 V2 排名靠前就继续套旧的 15 分钟，也不能擅自换成 30 分钟。切到 Bob 时可见 B1，却无权引用 Alice 的 A1。最后两次返回相同，对维护人员则要分别记录“版本未配置”和“作用域不符”，避免向终端用户泄露其他租户的内容。

在 PyCharm 把断点放在 `visible` 和 `return {"id": ...}`。第一例连 `visible` 都不会进入。再把第三例的类型改为 `"赠品"`，也不会进入检索，却应得到“证据不足”。这正是“现在不需要查”和“现在缺少适用规则”的区别。

## 哪些选择适合交给模型

模型可以把“东西没来”改写成更明确的检索词，或判断是否需要补问商品类型。能否访问文档、生效时间、何时可以建工单仍由业务层决定。若检索失败，可以有限次改写，不能反复重试直到搜到一条支持预设结论的文字。

## 实验二，用程序限制每轮的候选

把上一节的受控循环和这里的检索连起来。下面用普通 Python 编排，不需要 LangChain 或 LangGraph。先看 `investigate`，再看模型适配器。

| 进入这一轮时已有的事实 | 服务端允许选择的工具 | 脚本选中后新增什么 |
|---|---|---|
| 空 | query_order | 普通商品 |
| 订单可见 | query_payment、query_delivery | 扣款成功 |
| 已扣款 | query_delivery | 成功但为空 |
| 仍未见发放 | search_rules | A1，有 15 分钟宽限期 |

`agent.domain` 中的 `choices` 按上表生成可用动作，`execute` 在程序内固定身份与订单并读回合成事实，`verdict` 对照条款和经过时间判定。它们的实现可以在[完整工具源码](./workshop#按一条任务读源码)展开。T30 超时就跳过最后一轮，U50 没有扣款就停在第二轮。允许支付和发放换序，程序不会让同一个工具重复执行。

<<< @/../examples/agent_native.py#investigate [agent_native.py · 从外部接收选择器]

`pick` 接受候选列表和事实快照，返回一个名字。只要实现这个签名，就能把 `lambda allowed, facts: allowed[0]` 换成别的决策方式。每次只把执行器的真实返回值写进 `facts`。`len(READS)` 是四个工具的总数，这个上限成立的前提是每项只允许读一次。在 PyCharm 直接运行 `agent_native.py`，默认使用取首项的策略。

这里用的 `agent.domain.search_rules` 是为完整课堂订单写的同类工具，使用固定日期和两种已知商品类型。前面的 `lookup` 是可替换日期、身份和语料的独立练习。把它接入同一套判断时，记得把“证据不足”映射成空字典，`verdict` 只从字典取 `id`。查到 A1 也要检查时间，扣款后 5 分钟得到下面的结果，16 分钟才转入复核。

```text
离线策略
['query_order', 'query_payment', 'query_delivery', 'search_rules']
wait A1
```

默认 `policy` 总取第一个合法动作。每次循环只处理一个工具，事实齐全后由程序判定。这里把模型当作单步路由器，每轮发起独立的新请求，用 evidence 携带已核实的事实。若想保留供应商同一会话中的调用上下文，则应像[第四篇](../llm/loop)那样按原编号回填结果。

## 实验三，换成 SDK 选工具，保留执行器

`model_policy(client, model)` 先返回一个函数。类比 Java，它创建一个捕获客户端和模型名的 Lambda。只有循环真正调用 `pick(allowed, facts)` 时才有 HTTP 请求。`PURPOSE` 是工具名到用途说明的映射，例如 `query_delivery` 表示“核实发放状态，timeout 表示未知”。

<<< @/../examples/agent_native.py#policy [agent_native.py · 每轮独立请求]

聚焦第二轮。问题固定为“这笔订单为什么还没到账？”，订单号从入口直接绑定到 `execute`。请求的 `input` 是序列化后的问题和 `{"query_order":"普通"}`。此时模型只会看到付款和发放两个零参数工具。`tool_choice="required"` 要求选择工具，`parallel_tool_calls=False` 关闭并行，客户端仍需核对响应。

<<< @/../examples/agent/selection.py [agent/selection.py · 收到响应以后做什么]

若模型选 `query_payment` 且参数是字符串 `"{}"`，解析后得到空字典，返回工具名。若参数是 `'{"owner":"alice"}'`，即使猜对了当前身份，参数也不再为空。`select_read` 返回 `stop`，它不属于候选，因此 `investigate` 在执行付款查询之前就返回 `blocked`。

### 不配密钥也能观察第二次请求

右键运行 `try_order_messages.py`。跳过第一行的历史回填实验。这里沿用第四篇真实 SDK、内存 HTTP 响应和 `envelope` 响应外壳。`reply` 读取已经序列化的请求，`action` 合成一个带编号的工具提议。`extra=True` 只改第二轮的参数。

<<< @/../examples/try_order_messages.py#separate [try_order_messages.py · 一次正常，一次多传身份]

```text
['query_order'] 已知 []
['query_payment', 'query_delivery'] 已知 ['query_order']
['query_delivery'] 已知 ['query_order', 'query_payment']
['search_rules'] 已知 ['query_order', 'query_payment', 'query_delivery']
wait A1 ['query_order', 'query_payment', 'query_delivery', 'search_rules']
['query_order'] 已知 []
['query_payment', 'query_delivery'] 已知 ['query_order']
blocked None ['query_order']
```

把断点放在 `facts[name] = execute(...)`。第一次会进入四次，第二次只进入一次。不要把最后一行的 `None` 理解成检索没命中。第二次连付款都没读，根本没到检索。再将 `offered[0]` 改成 `offered[-1]`，正常轨迹会先查发放，结论仍应为 `wait A1`。

::: details 选修 · 切换真实模型时怎样控制范围？
只给 `agent_native.py` 的 PyCharm 运行配置设置 `TUTORIAL_LIVE=1`、`OPENAI_MODEL`、`OPENAI_API_KEY`。这会将合成问题与本轮证据发给支持工具调用的模型，最多请求四次，可能产生费用。只允许选择已注册的只读动作。默认实验和测试使用脚本与接口替身，没有实测在线决策质量。只有一个候选时也请求模型是为了观察完整流程，[最终实战](./workshop)会省略这种没有选择空间的请求。
:::

::: details 自测 · 已发放时需要查宽限期吗？
核实是否发放这个问题不需要。若用户另问补偿政策，则要开启新的检索意图，不能沿用此分支。
:::

::: details 面试追问 · 直接检索与 Agentic RAG 怎么选？
问题总是需要查同一知识库时，固定检索更容易回归。需要在多种数据源、追问和检索之间选择时，可引入受限的动态路由，并比较误查率与成本。
:::

## 把证据不足分成可以处理的原因

订单接口偶尔返回没有类型的旧记录。若在 `lookup` 里简单写“预售用 A2，其余用 A1”，就会让未识别的类型悄悄走普通规则。前面的映射已拒绝未知类型。用户还想知道下一步怎么做时，可以单独给出补问。

```python [独立运行 · 在检索前分流]
def missing(delivery, kind):
    if delivery != "empty":
        return "不适用到账宽限期判断"
    if kind not in {"普通", "预售"}:
        return "请先确认订单及商品类型"
    return "查找相应的有效规则"

print(missing("empty", None))
print(missing("empty", "预售"))
```

再区分三种取回结果。候选为空时，可尝试一次换词。候选里只有普通条款而订单为预售时，定向寻找例外。资料已经过期或无权查看时，先回到版本与权限判断，改写关键词不能改变访问范围。

下一节用[两次真实 BM25 检索](./agentic-rag)观察用户的口语问法先命中 A3，补充类型后才命中 A1。找到了依据仍要把原文交给上层核对，尤其要确认条款的时间起点。

## 自己动手

在 PyCharm 中运行 `agent_labs/a08_retrieval.py`。过滤掉 A2 后再次运行预售样本，保留普通订单样本。

::: details 展开参考解法与验收结果
将 `docs` 再过滤为 `[c for c in docs if c.key != "A2"]`。预售返回“证据不足”，普通订单仍返回 A1。若预售退回普通规则，说明适用性检查有缺口。
:::

**从零实现一个 Agent** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [Agentic RAG](https://docs.langchain.com/oss/python/langgraph/agentic-rag) · [工具定义](https://docs.langchain.com/oss/python/langchain/tools)
