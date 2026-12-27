<script setup>
import RagLab from '../.vitepress/theme/RagLab.vue'
</script>

# 实战 · 企业知识库问答服务

第四篇的问答接口需要用户先选文档。现在问“查询支持分页吗？”，系统要在可见文档里自己找证据，返回具体片段，再在有条件时接入生成模型。我们先让整个流程在本机可复现，逐步加上向量、重排与生成。

## 三条入口分别验证什么

| PyCharm 入口 | 运行条件 | 可以观察的结果 |
|---|---|---|
| `verify_rag.py` | 普通依赖 | 临时数据库、BM25、原文、SSE、权限与评测 |
| `main_rag.py` | 普通依赖，可开启本机模型 | 持久化文档柜、索引、检索接口、引用与流式传输 |
| `try_rag.py` | 默认离线，可独立选择模型开关 | 用两份合成文档比较本机检索与可选的真实生成 |

可选复现使用[配套工程](/workshop.zip)和[第五篇实验说明](../reference#rag)，无需运行前三篇的服务。下面的代码在临时目录创建两个文档。一条谈接口分页，另一条只谈 CSV 导出。

## 一次上传、检索和跨用户查询

<<< @/../examples/verify_rag.py [verify_rag.py]

```text
候选原文：接口查询支持分页。每页最多 50 条。
['sources', 'chunk', 'chunk', 'done']
Bob 资料不足。
{'bm25': {'top1': 5, 'hit3': 5, 'all3': 5, 'n': 7}}
```

第一行是直接摘录，可看到系统找到的原文。第二行先给来源，之后两次发送文字，最后确认完成。Bob 的问题与 Alice 一样，但看不到她的两份文档。最后一行来自固定题集，与本次上传的两份文档分开计算。脚本关闭后临时库自动清理。

## 接口收到的两份请求

第一份请求发给 `POST /documents`，返回文档编号。文档入库后还需要建立索引，服务才知道有哪些段落可供检索。第二份请求既能送给关键词检索接口看候选，也能送给问答接口看答案和来源。

```json [创建文档]
{"title":"接口规范","body":"接口查询支持分页。每页最多 50 条。"}
```

```json [检索与提问]
{"question":"查询支持分页吗？","limit":3}
```

`1@0` 表示编号 1 的文档从字符 0 开始的片段。手动开启的数据库保存在工程的 data 子目录，和原文档柜分开。重复创建文档会得到新的编号。不要使用个人资料或公司数据。

::: details 可选 · 从浏览器看同一组请求

在 PyCharm 运行 `main_rag.py` 后，[本机接口文档](http://127.0.0.1:8000/docs) 的 Authorize 接受演示令牌 `demo-a`。创建文档后，`POST /documents/{doc_id}/index` 中的编号来自创建响应，请求体 `{}` 表示默认当天生效。响应中的 `count` 是片段数，`vector` 表示是否保存了向量。`GET /documents/{doc_id}/chunks` 可以查看原文和偏移。

`POST /search/keyword`、`POST /rag/ask` 和 `POST /rag/stream` 共用第二份请求。切换成 `demo-b` 后看不到 Alice 的片段，直接读取她的文档返回 404。上传入口只接受 UTF-8 的 TXT 和 Markdown，PDF 与 Word 见[文件解析](./loaders)。
:::

## 可选 · 本机模型怎样改变检索结果

按[本地模型实验](./models)准备权重。在 PyCharm 的 Run → Edit Configurations 中只为 `main_rag.py` 设置 `RAG_MODELS=1`，重启后重新索引当前账号下的文档。依次选择 keyword、vector、hybrid 和 rerank。四种模式对应 BM25、向量、RRF、重排。在神经检索模式下，为了方便观察，本实现会计算完整的候选链路，再返回所选阶段的排名，不能直接用这几个接口的响应时间比较算法性能。

| 现象 | 排查位置 |
|---|---|
| 向量查询返回 503 | 检查启动时是否开启本机模型 |
| 返回 409 | 有片段缺少向量或编码版本不一致，重新索引 |
| 文档能下载却搜不到 | 检查是否已经建立索引、生效日期和当前身份 |
| 建索引或检索返回 413 | 本机演示限制单篇 8000 字符、可见候选 500 段 |
| 结果里有文字，用户仍然没有得到答案 | extract 只展示候选。判断证据是否充分仍是独立步骤 |

`POST /evaluation/run` 只对固定教学资料算 BM25。`run_retrieval.py` 提供四路实测，`verify_pg.py` 提供 PostgreSQL 执行计划。主服务使用 SQLite 保存原文和片段，以 NumPy 比较向量。这样学生能在无数据库服务的环境中做第一轮练习。

## 把一条规则验收到删除为止

以“海盐券的退款周期？”为例，标准材料只有一条“退款周期：6天”。把成功、越权、删除放在同一次临时服务里重放。下面的 `build` 来自 `rag.service`，`TestClient` 来自 `fastapi.testclient`，`tmp_path` 是 pytest 为本用例创建的独立目录。

<<< @/../examples/tests/test_rag_eval.py#service [tests/test_rag_eval.py]

`tests/test_rag_eval.py` 中的 `test_service_trace` 可在 PyCharm 单独运行。整个过程在测试进程内执行，不需要启动本机端口。

| 观察点 | 预期 | 出错先查哪里 |
|---|---|---|
| 刚上传，还没建索引 | 空来源 | 是否误用了上一次的缓存 |
| 建索引后 Alice 查询 | 来源是本次文档的起点，原文包含 6 天 | 查看分块、日期、来源键 |
| 改成 Bob 的凭据 | 空来源 | 身份过滤是否在排序前执行 |
| 删除后重新搜索 | 空列表 | 事务、片段删除、检索副本刷新 |

服务返回 `文档号@偏移`，评测集使用 `P03-b`。要把百题直接送进数据库服务，需要先记录每次入库产生的映射和观察日。把错误的编号空间混在一起，召回可能变成零。服务还要返回实际传入生成器的上下文，才能区分检索漏掉与拼接时截断。

## 一个问题有两个数字，分别该引用哪一篇？

这次的临时库有两份独立条款。一篇写「查询分页默认返回 12 条。」，另一篇写「每页最多 60 条。」。用户问「接口查询分页默认返回多少条？每页最多多少条？」。如果只展示排名第一的片段，一定会漏掉一个字段。若把两个数字放在一起却只给一个链接，读者也无法分别复核。

同一句话问四次，先换身份，再删一篇，再换身份。表中的 1 和 2 是这个临时库返回的编号，代码始终从创建响应中读取实际值。

| 请求 | 预期文字 | 可用的引用 |
|---|---|---|
| Alice 建好两篇索引后提问 | 默认 12 条，上限 60 条 | 默认引用 1@0，上限引用 2@0 |
| Bob 同问 | 资料不足 | 空 |
| 删除默认篇，Alice 重问 | 默认未知，上限 60 条 | 只保留 2@0 |
| 删除后 Bob 再问 | 资料不足 | 空 |

### 从两次写入到四次回答

这段完整示例使用配套工程提供的 `build` 和 `page_limits`。`TestClient` 让请求经过实际路由、身份判断和 SQLite 查询，整个过程都在本机进程内，不占用端口。

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from rag.limits import QUESTION, page_limits
from rag.service import build


def add(client, body):
    doc = client.post("/documents", json={"title": "接口分页", "body": body})
    doc.raise_for_status()
    doc_id = doc.json()["id"]
    client.post(f"/documents/{doc_id}/index", json={}).raise_for_status()
    return doc_id


def ask(client, token):
    response = client.post("/rag/ask", json={"question": QUESTION},
                           headers={"Authorization": f"Bearer {token}"})
    response.raise_for_status()
    result = response.json()
    print(result["answer"], [s["key"] for s in result["sources"]])


with TemporaryDirectory() as folder:
    app = build(Path(folder) / "limits.db", generator=page_limits)
    with TestClient(app, headers={"Authorization": "Bearer demo-a"}) as client:
        first = add(client, "查询分页默认返回 12 条。")
        add(client, "每页最多 60 条。")
        ask(client, "demo-a")
        ask(client, "demo-b")
        client.delete(f"/documents/{first}").raise_for_status()
        ask(client, "demo-a")
        ask(client, "demo-b")
```

```text
默认 12 条 [1@0]，上限 60 条 [2@0] ['1@0', '2@0']
资料不足。 []
默认未知，上限 60 条 [2@0] ['2@0']
资料不足。 []
```

1. `add` 先创建文档，再用返回的编号建立索引。`first` 留住了第一份文档的编号，稍后只删除它。
2. `ask` 为每次提问指定身份。每行前半是给用户看的回答，末尾的列表取自独立返回的 `sources`，可以逐项核对。
3. `generator=page_limits` 指定了本地的答案生成函数。BM25 找到可见片段后，函数分别收集默认值和上限。每项只有一个有效数字时才引用它，没有就说未知，多个不同数字则报告冲突。
4. Bob 连一份材料也看不到，服务直接返回“资料不足”，此时没有调用 `page_limits`。Alice 删除一篇后还能看到另一篇，因此第三行和第四行有明显区别。

::: details 核对实现与适用边界
<<< @/../examples/rag/limits.py [rag/limits.py]

`re.split(r"(?<=。)", ...)` 在句号之后切分，保留句号。`fullmatch` 要求整句符合模板，避免把「已废止每页最多 80 条。」中的半句当成生效规则。`values` 按数值去重，相同数字只保留首个来源。每轮重新创建它，防止默认和上限串在一起。

这段摘录逻辑只适合题内固定问法、空格与句式。它不理解其他句子中的例外条件，也不能发现检索候选之外的冲突。测试使用本地回调，默认 `main_rag.py` 仍是单条摘录。若换成语言模型，仍需在服务端按字段验证编号、原句、值和单位。
:::

### 删除之后仍然出现 12，错误可能在哪里？

`rag/service.py` 中的 `respond` 收到的 `items` 是分界点。如果里面仍有第一篇的编号，问题发生在检索或清理阶段。如果只剩上限篇，生成函数或答案缓存可能沿用了上次的值。

::: details 完整接口回归与预期结果
<<< @/../examples/tests/test_rag_practice.py#limits [tests/test_rag_practice.py]

`tests/test_rag_practice.py` 中的 `test_limits` 覆盖了这四次请求。另一个 `test_conflict` 同时给出两条仍有效的上限 50 和 80，预期显示“上限有冲突”。

:::

## 从接口回归扩展到效果回归

[百题评测](./dataset)用工程根目录的 `try_rag_eval.py`，无需启动 HTTP 服务。它复用实际 BM25 排序，基于合成数据按字段抽取，按[统一口径](./metrics)分开评价检索、证据、答值和拒答。若要替换检索器，参考 [LangChain 的接口约定](./langchain)。需要独立校核时，再选择 [Ragas 的 ID 指标](./ragas)。

`test_service_trace` 与百题评测覆盖不同故障。前者能拦截“删除后仍可搜索”，后者能定位“退款资格被错当成退款时效”。两者通过都不足以证明真实大模型能在生产环境正确回应。生产验证还需要脱敏人工标注题，覆盖两份规则互相冲突、资料刚撤回与用户中途切换账号等情形。

## 可选的真实生成与引用校验

默认入口不会外发你上传的文档。`try_rag.py` 通过临时库仅使用上面两篇合成资料。要真实生成，按[第四篇的配置说明](../llm/first)只为该脚本设置 `TUTORIAL_LIVE=1`、`OPENAI_API_KEY` 和 `OPENAI_MODEL`，选择支持 Responses 结构化输出的模型。发出一次请求可能计费。可同时开启 RAG_MODELS 做完整实验。完成后移除运行配置里的真实调用开关。

::: details 查看真实模型适配器与引用检查
<<< @/../examples/try_rag.py [try_rag.py]
:::

生成器只接受本次授权范围的候选。模型返回来源键和原句，程序验证原句确实存在。若没有足够依据，应当拒答。该校验无法判断所有语义错误，仍需保留[评测集](./dataset)。普通服务和真实生成入口分开，防止开启一个实验就自动外发日常文档。

## 复盘一条完整链路

<RagLab mode="trace" :sample="5" />

`rag/service.py` 中，`index` 负责把片段写好，`find` 在授权范围内选出候选，`respond` 把证据变成带来源的答案。SSE 示例把处理完成的答案分段传输，不测量大模型首 Token 延迟。需要真实的上游逐段转发时，回看[模型流事件](../llm/stream)，并考虑答案还没校验前哪些内容可以展示。

这套实现面向本机教学。公开部署还要替换固定令牌、限制资源、处理索引并发和撤权、完成对模型输出的持续评测。下一篇可以把已经验证的检索能力作为 Agent 的一个只读工具，保留来源和明确的失败类型。

::: details 如果检索出了“每页最多 50 条”，能回答默认条数是 50 吗？
不能。上限与默认值不同。综合实验中的这份文档只规定上限。应请求补充规定或返回资料不足。
:::

::: details 如何用五分钟展示你自己的知识库服务？
先演示编号检索和口语改写，再展示一次只命中普通规则而漏掉例外，最后用对照表说明改善与剩余风险。明确区分真实模型运行、教学语料、离线替身和个人负责的实现。
:::

**框架与综合实战** · [本篇目录](../catalog#rag) · [实验环境与复现](../reference#rag)

延伸阅读 · [LangChain 检索架构](https://docs.langchain.com/oss/python/langchain/retrieval) · [pgvector 官方用法](https://github.com/pgvector/pgvector) · [FastAPI 流式事件](https://fastapi.tiangolo.com/tutorial/server-sent-events/) · [评测实践](https://developers.openai.com/api/docs/guides/evaluation-best-practices)
