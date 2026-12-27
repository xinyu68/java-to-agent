# Java to Agent

VitePress 教程，面向熟悉 Java、希望独立编写 Python 服务的后端开发者。

[在线阅读](https://xinyu68.github.io/java-to-agent/) · [全部教程](https://xinyu68.github.io/java-to-agent/catalog.html) · [下载示例工程](https://xinyu68.github.io/java-to-agent/workshop.zip)

第四篇可用 `try_qa_providers.py` 离线对比三种工具回填协议。第五篇可用 `try_rag_eval.py` 跑 100 道合成题，保留逐题证据和失败样本。新入口、单独开启的真实模型调用和可选依赖见[模型问答](https://xinyu68.github.io/java-to-agent/reference.html#llm)与[检索实验](https://xinyu68.github.io/java-to-agent/reference.html#rag)。

教程包括 Python 基础 32 章、Python 工程化 21 章、FastAPI 实战 23 章、[大模型应用开发基础](https://xinyu68.github.io/java-to-agent/llm/architecture.html) 23 章、[RAG 与企业知识库开发](https://xinyu68.github.io/java-to-agent/rag/intro.html) 36 章、 [Agent 与智能体应用开发](https://xinyu68.github.io/java-to-agent/agent/intro.html) 31 章、[MCP 与工具服务开发](https://xinyu68.github.io/java-to-agent/mcp/intro.html) 26 章、[Agent 进阶与多智能体系统](https://xinyu68.github.io/java-to-agent/multi/intro.html) 27 章、[AI 应用生产级工程化](https://xinyu68.github.io/java-to-agent/production/intro.html) 28 章、[Java 与 Python 混合 AI 应用架构](https://xinyu68.github.io/java-to-agent/hybrid/intro.html) 28 章、[AI Coding 与 Agent 辅助软件工程](https://xinyu68.github.io/java-to-agent/coding/intro.html) 32 章、[企业级 AI 综合项目实战](https://xinyu68.github.io/java-to-agent/capstone/intro.html) 32 章、[企业交付与项目答辩](https://xinyu68.github.io/java-to-agent/delivery/scope.html) 10 章、[Data Agent 与 Text-to-SQL](https://xinyu68.github.io/java-to-agent/data/intro.html) 12 章、[模型推理、部署与选型](https://xinyu68.github.io/java-to-agent/inference/intro.html) 8 章。共 369 章，配有中文搜索、Java 对照、实例输入输出与可选的 PyCharm 运行说明。

推送到 main 后，GitHub Actions 会验证示例、构建并更新 Pages。线上使用 /java-to-agent/ 基础路径，本地构建仍使用根路径。学习进度和收藏保存在当前设备的浏览器里。

## 打开教程

双击本目录的 **打开教程.cmd**，浏览器会打开 [本机学习站](http://127.0.0.1:4177/)。启动器使用本机的 Node.js，只监听回环地址。重启电脑后重新双击即可。进度和收藏保存在访问站点的浏览器里。

第一章从 `print("你好")` 开始，正文包含输出和常见错误。工作中遇到陌生写法可以从[问题速查](http://127.0.0.1:4177/reference.html#read-code)进入。需要复现时，PyCharm 可直接打开源码的 `examples` 目录，或解压下载包后打开 `document-workshop`，使用 Python 3.12。新环境的配置步骤见[解释器和依赖](http://127.0.0.1:4177/basics/pycharm.html)。

## 维护教程

前三篇共 76 章。示例的入口与依赖说明见[问题速查](https://xinyu68.github.io/java-to-agent/reference.html#extension)。PyCharm 运行 `try_async_orm.py`、`try_migrations.py` 和 `verify_extension.py` 可在临时 SQLite 库完成基础验收。`main_extension.py` 仅监听本机 8023，使用公开的合成客户端身份。Windows 可选 `verify_extension_pg.py`，完整容器实验使用 `verify_extension_stack.py`。原有 `main.py` 和 `verify_service.py` 保留。

- 正文放在 `docs/basics`、`docs/engineering`、`docs/fastapi`、`docs/llm`、`docs/rag`、`docs/agent`、`docs/mcp`、`docs/multi`、`docs/production`、`docs/hybrid`、`docs/coding`、`docs/capstone`、`docs/delivery`、`docs/data`、`docs/inference`。新增或改名时同步修改 `docs/.vitepress/catalog.mjs`，首页、侧栏和进度记录都读取这份目录。尽量保留已有文章的地址。
- 教程通过 `<<< @/../examples/…` 引用示例源文件。更新示例后，先用 PyCharm 在 `examples` 项目根目录运行 pytest，再重新构建。个人练习及私有资料请放在配套工程之外，构建时会从这个目录收集源码和 Markdown 样本。
- 需要更新网页时，在项目根目录运行 `package.json` 中的 `build` 脚本。它会重新生成下载包和 `docs/.vitepress/dist`。首次在新机器上维护源码，可用 Node.js 24 和 `npm ci` 按锁文件安装依赖，之后运行 `npm run build`。已经构建好的版本直接双击启动器即可。
- 教程站使用 4177 端口，FastAPI 示例使用 8000 端口。`web/f02_launch.py`、`main.py` 和 `main_llm.py` 一次只启动一个。`verify_service.py` 和 `verify_llm.py` 不占端口，使用临时数据库。
- 第四篇的 `labs/` 脚本和 `main_llm.py` 使用本地样本。`try_model.py` 默认离线，只有手动为该脚本配置 `TUTORIAL_LIVE=1`、`OPENAI_MODEL` 和 `OPENAI_API_KEY` 才会向官方接口发送固定教学题，可能计费。不要提交密钥或真实资料。
- 第五篇运行 `verify_rag.py` 验证临时库，或单独运行 `main_rag.py` 启动 8000 端口的服务。向量、重排和 PostgreSQL 选修实验见[复现说明](https://xinyu68.github.io/java-to-agent/reference.html#rag)。`try_rag.py` 的真实生成也需要单独显式开启。
- [四路检索对照](https://xinyu68.github.io/java-to-agent/rag/hybrid.html)使用 `run_retrieval.py` 输出的 JSON，存放在 `docs/.vitepress/theme/retrieval.json`。若变更语料、模型或排序逻辑，请重新运行并核对分数、题目顺序、参考答案和指标，再更新快照。
- 第六篇先在 PyCharm 运行 `verify_agent.py`，也可单独运行 `main_agent.py` 访问本机接口。默认使用合成样本和脚本选路，`agent_native.py` 与 `try_agent.py` 只有在单独配置真实调用时才会联系模型端。环境与演示见[实验说明](https://xinyu68.github.io/java-to-agent/reference.html#agent)。
- `agent_snapshot.py` 打印交互实验使用的八组记录。修改业务逻辑或样本时重新运行，对照 `docs/.vitepress/theme/agent-runs.json` 与第六篇效果评测的读取次数，检查三种策略的证据、终态和路径。
- 第七篇在 PyCharm 运行 `verify_mcp.py`，对照八道合成题。只在需要 Inspector 或 Codex 接入时启动 `main_mcp.py`，其默认地址为 `http://127.0.0.1:8765/mcp`，本机课堂身份仅适用于合成数据。详见[第七篇实验说明](https://xinyu68.github.io/java-to-agent/reference.html#mcp)。
- `mcp_snapshot.py` 从新的 stdio 子进程逐条采集发现、列表和查询报文。修改输入或输出契约后，核对 `docs/.vitepress/theme/mcp-wire.json`、第 4 章协议回放和第 7 章参数校验。默认练习只需根目录的 requirements.txt，LangChain 的 MCPAdapter 选修还要安装 adapter/requirements.txt。
- 第八篇在 PyCharm 运行 `verify_multi.py`，核对三种方案在 20 道开发题和 10 道预留题上的证据与读取次数。`try_multi.py` 默认离线，选修在线模式可能产生费用。详见[第八篇实验说明](https://xinyu68.github.io/java-to-agent/reference.html#multi)。
- 第九篇在 PyCharm 运行 `verify_production.py`。分进程实验用 `main_production.py` 分别启动 API 和 Worker，再运行 `verify_stack.py`。可选的 `compose.yaml` 使用本机端口 8019，随包提供的凭据仅供隔离教学。推送 main 会在临时环境验证服务，Pages 只发布静态教材和示例下载包。详见[第九篇实验说明](https://xinyu68.github.io/java-to-agent/reference.html#production)。 篇末的[多业务网关](docs/production/platform.md)选修单独运行 `verify_platform.py`，对照隔离前后的调度、账单与回退。
- 第十篇先用 IDEA 以 JDK 8 打开 `examples/hybrid/business/pom.xml` 并运行 `BusinessApplication`，再在 PyCharm 运行 `main_hybrid.py` 和 `verify_hybrid.py`。MCP 实验改用 8021 业务服务与 JDK 21 的 `hybrid/ai` 工程，运行 `AiApplication` 后执行 `verify_hybrid_mcp.py`。两条路线均使用本机合成数据。可选容器实验选用 `examples/hybrid/compose.yaml`。详见[第十篇实验说明](https://xinyu68.github.io/java-to-agent/reference.html#hybrid)。
- 第十一篇先用 PyCharm 运行 `verify_coding.py`、`verify_receipts.py` 或 `verify_coding_mcp.py`。列表实战先启动 `main_history.py` 和 IDEA 中 `coding/history/java` 的 `HistoryApplication`，再运行 `verify_history.py`。`coding/skills` 与 `coding/templates` 提供五个技能与十份模板。默认使用合成数据和离线策略，只有专门配置 `CODING_LAB_LIVE=1` 的编程 Agent 选修可能产生模型费用。详见[第十一篇实验说明](https://xinyu68.github.io/java-to-agent/reference.html#coding)。

- 第十二篇使用 [ReconcileAI](examples/reconcile/README.md) 排查合成的对账异常。PyCharm 先运行 `checkpoints_reconcile.py` 或 `verify_reconcile.py`。`verify_reconcile_routes.py` 单独输出路径题与失败原因。运行 `main_reconcile.py` 打开本机 8022 工作台。源码克隆者先在站点根目录运行 `npm ci` 和 `npm run build`，为本地工作台与下载包准备 Vue 运行时。下载包已有这份资源。独立 Java 8 查询服务、可选的模型和 Compose 实验见[第十二篇实验说明](https://xinyu68.github.io/java-to-agent/reference.html#capstone)。
- 第十三篇围绕 [企业交付与答辩](docs/delivery/scope.md) 组织六组追问。`verify_reconcile_cases.py` 输出同条件路径对照、改口和回执等反例，运行时不调用付费模型。
- 第十四篇是 [数据助手选修](docs/data/intro.md)。在 PyCharm 运行 `verify_data_agent.py` 可以离线复现八笔支付、两种查询和六类边界。可选的 PostgreSQL 和 pandas 实验见[环境说明](https://xinyu68.github.io/java-to-agent/reference.html#data)。
- 第十五篇 [推理与选型](docs/inference/intro.md) 中，`verify_inference.py` 默认只回放协议。可选的本地 CPU 实测说明与逐次结果在 [inference_lab](examples/inference_lab/README.md)。不随包分发权重。
