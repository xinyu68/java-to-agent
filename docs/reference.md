---
title: 问题速查
sidebar: false
outline: [2, 2]
---

# 问题速查

先找到最接近的现象，对照右侧的验证步骤。按 `Ctrl K` 也可以直接搜错误名、状态码、中文概念或函数名。

[从 Java 写法查 Python](#java-map) · [看懂一段陌生代码](#read-code) · [核对旧教程写法](#old-code) · [实测范围与版本](#versions)

[前三篇运行入口与故障排查](#extension) · [异步数据库](./fastapi/async-orm) · [迁移](./fastapi/migrations) · [鉴权](./fastapi/oauth)

[支付未知](#payment-unknown) · [Java 工具回调](./hybrid/tools) · [面对面解释项目](./delivery/mock) · [按问题找回放脚本](#case-index)

## 支付未知，为什么不能按未支付处理 {#payment-unknown}

看到 `payment_unknown`，先分清**还没查、查失败、确实未付款**。以第六篇的合成订单为例，下表各行都是独立输入，时间只表示观察时刻。

| 观察 | 这一步能下什么结论 | 去哪里看代码和输出 |
|---|---|---|
| 只说“昨天那笔”，编号还没确定 | 先追问，不能沿用前一单 | [一次调查如何开始](./agent/intro) |
| 付款工具明确返回未付 | 可以答“未付款”，停止后续发放调查 | [未付和未知](./agent/langchain) |
| X60，10:25，付款状态未知 | `payment_unknown`，不检索规则，不请人批准开单 | [四个请求的分支](./agent/workshop) |
| T30，10:20，已扣款，发放查询超时 | `unknown`，不能把发放失败当成发放为空 | [分支与超时](./agent/workshop) |
| A17，10:05，已扣款，成功查到发放为空 | 付款已确认，按 A1 等待，时限到后可继续核查 | [时间边界](./agent/workshop) |

如果代码只有一个 `paid: bool`，先看[怎样保留第三种状态](./agent/subgraph)。如果从 Java 入口接入，[工具调用](./hybrid/tools)说明谁执行查询，[跨服务排错](./delivery/incident)则用另一套对账数据说明怎么区分收到空回执和丢失可信回执。

## 看懂一段陌生代码 {#read-code}

从头读可以直接看[第一行 Python](./basics/first)。下面按工作里常见的卡点定位。每一行左边是遇到的写法，中间是需要补的基础，右边是它在实际服务里解决的问题。查阅时可以直接跳到对应一行。

| 正在看什么 | 先弄懂哪一层 | 在项目里怎么用 |
|---|---|---|
| `def find(key, *, limit=3)` | [形参和返回值](./basics/functions) · [星号后为什么写名字](./basics/arguments) | `find("标题", limit=1)` 只取一条，`limit` 不能作为第二个位置参数传入 |
| `@app.get("/documents")` | [函数作为参数](./basics/closures) · [装饰器](./basics/decorators) | [路由注册](./fastapi/routing)发生在加载模块时，读取文档发生在请求匹配后 |
| `Annotated[..., Depends(...)]` | [类型注解](./basics/typing) · [依赖注入](./fastapi/depends) | FastAPI 调用依赖函数，把结果交给处理请求的函数 |
| `async for`、`yield` | [生成器](./basics/generators) · [异步分页](./engineering/asyncio#从创建协程到关闭分页流) | [SSE 转发](./hybrid/stream-relay)按变化发送，一次网络读取不一定收到一条完整事件 |
| 模型返回符合 JSON 的对象，字段却错了 | [结构化输出](./llm/schema) · [校验模型结果](./llm/validation) | [项目证据核对](./capstone/verify)还要拒绝其他订单和未来的凭证 |
| 知识库里有规则，仍不知道某笔订单发生了什么 | [RAG](./rag/intro) · [Agent](./agent/intro) · [工具调用](./agent/tools) | [LangChain Agent](./agent/langchain)根据允许的动作查事实，[审批节点](./agent/approval)控制写入 |
| 工具超时，用户又按了一次提交 | [恢复](./agent/recovery) · [幂等键](./agent/idempotency) | [复核示例](./capstone/resume)解释同一任务的重放与意见冲突 |

## 从 Java 写法查 Python {#java-map}

| 已经熟悉的写法 | 这里该用什么 | 最容易弄混的地方 |
|---|---|---|
| `String.equals`、引用比较 | [`==` 与 `is`](./basics/objects) | 内容相等用 `==`，检查空值用 `is None` |
| `String.substring`、`trim` | [索引和切片](./basics/strings) · [清理和格式化](./basics/string-methods) | 切片不含右端点，`strip()` 返回清理后的字符串 |
| `ArrayList`、`HashMap`、`HashSet` | [列表](./basics/lists) · [字典](./basics/dicts) · [集合](./basics/sets) | `{}` 是空字典，空集合要用 `set()` |
| 按位置取一组值 | [元组与解包](./basics/tuples) · [拆分文本](./basics/encoding) | `partition` 总是返回三项，`split` 的结果长度取决于内容和参数 |
| 方法定义与返回值 | [定义函数](./basics/functions) · [标题处理与 Java 对照](./basics/functions#title-of) | `print` 会显示结果。需要交给调用方继续用的值由 `return` 返回 |
| 可变参数、传递配置 | [函数签名与参数展开](./basics/arguments) | 在定义里收集参数，在调用时展开数据。单独的 `*` 要求后续参数写出名字 |
| `main` 方法与包 | [模块入口](./basics/modules) · [包和导入](./basics/imports) | 导入也会执行模块顶层语句，入口判断决定哪些调用只在直接运行时发生 |
| `Stream.filter().map()` | [推导式](./basics/comprehensions) | 临时结果太多时换[生成器](./basics/generators) |
| Lambda、回调与方法增强 | [闭包](./basics/closures) · [装饰器](./basics/decorators) | 定义时包装函数，调用时执行包装逻辑。多个装饰器的先后顺序会影响注册结果 |
| `Files.readString`、`Path.resolve` | [文件和路径](./basics/files) · [JSON](./basics/json) · [CSV](./basics/csv) | `Path` 对象可以用 `/` 拼接路径。相对路径从当前工作目录出发 |
| `Pattern`、`OffsetDateTime` | [正则与清洗](./basics/clean-time) · [日期与时区](./basics/dates) | 整列校验用 `fullmatch`。跨时区比较先确认每条记录都有偏移信息 |
| 接口与泛型 | [类型注解](./basics/typing) · [Protocol 与泛型](./basics/protocols) | 类型提示供检查器分析，运行时仍要检查外来数据 |
| 构造函数和 Lombok | [`__init__` 与 dataclass](./basics/classes) | 同一个类的多个实例应各有自己的标签列表 |
| `try/catch` 与异常原因 | [异常处理与定位](./basics/errors) | `except` 只捕获匹配的异常，`raise ... from ...` 可以保留原始原因 |
| try-with-resources | [with](./basics/context) | 退出代码块时会执行清理逻辑 |
| Maven 依赖与 Project SDK | [解释器与环境](./engineering/environment) · [依赖与锁文件](./engineering/dependencies) | 先确认 PyCharm 选中了安装过依赖的环境 |
| Service 与数据源接口 | [包的职责](./engineering/layout) · [读取和解析](./engineering/sources) | 读取失败和输入格式错误要分开记录 |
| HTTP 客户端与连接池 | [HTTP 报文](./engineering/network) · [HTTPX](./engineering/httpx) · [连接池和超时](./engineering/pool) | 分开看请求是否发出、服务返回的状态码和响应体是否合格 |
| `CompletableFuture` | [asyncio.Task](./engineering/asyncio) | 拿到协程对象后需要等待或调度 |
| DTO 与 Bean Validation | [Pydantic](./engineering/models) | 字段可为 None 与允许省略是两个条件 |
| `@GetMapping` | [`@app.get(...)`](./fastapi/routing) | 模块执行时注册，匹配请求后才调用 |
| `@PathVariable`、`@RequestParam`、`@RequestBody` | [路径、Query 和模型参数](./fastapi/params) | 422 要先看 `loc`，再看具体的类型限制 |
| Spring 依赖注入 | [Depends](./fastapi/depends) | 一次请求中可复用依赖结果，不能当成进程单例 |
| `@ControllerAdvice` | [异常处理器](./fastapi/exceptions) | 区分业务错误、请求错误和响应错误 |
| `@Transactional` | [`with session.begin()`](./fastapi/transactions) | 捕获异常的位置会影响事务能否看到失败 |
| JUnit 和 MockMvc | [pytest](./engineering/pytest)、[TestClient](./fastapi/testing) | 用显式夹具准备依赖，测试结束后撤销替换 |
| `SseEmitter` | [EventSourceResponse](./fastapi/sse) | 收到第一段网络数据时可能还没有完整事件 |

## PyCharm 与环境

| 现象 | 先做一次检查 |
|---|---|
| ModuleNotFoundError，明明安装过包 | 在报错配置中打印 `sys.executable`，与 Settings → Python Interpreter 的路径比较。[检查环境](./basics/pycharm) |
| ImportError 或 partially initialized module | 从报错里的文件路径确认有没有同名模块。若两个文件在加载时互相取值，检查所需的名字是否已经定义。[导入路径和循环导入](./basics/imports) |
| 第二次调用带上了第一次的标签 | 列表默认值在定义函数时创建。省略参数会复用同一个列表。[可变默认值](./basics/functions#mutable-default) |
| TypeError，参数重复或不接受这个名字 | 对照签名检查位置参数、关键字和 `**` 展开的字典有没有给同一个参数传两次值。[参数绑定](./basics/arguments#binding) |
| FileNotFoundError，换入口后读不到数据 | 比较 `Path.cwd()` 与 `Path(__file__).resolve().parent`。随代码分发的资源以模块目录定位。[文件与路径](./basics/files) |
| TestClient 有依赖弃用提示 | 课程环境同时提供 HTTPX 和新版 Starlette 测试客户端依赖 httpx2，检查完整安装清单。[版本检查](./engineering/dependencies) |
| pytest 没收集到测试 | 右键 `test_e12_parser.py`，选 Run pytest。确认文件和函数都有 `test_` 前缀，测试运行器指向同一解释器。[pytest](./engineering/pytest) |

## 数据解析与校验

| 现象 | 如何判断 |
|---|---|
| UnicodeDecodeError 或标题前多出不可见字符 | 先用 `repr` 查看开头。带 BOM 的 UTF-8 可用 `utf-8-sig`，真正损坏的字节需要单独报告。[字符与字节](./basics/encoding#bytes) · [断点实验](./engineering/debug) |
| JSONDecodeError | 先确认输入是 JSON 文本。文件用 `json.load`，字符串用 `json.loads`。记录错误行和列。[JSON 读写](./basics/json) |
| CSV 表头看似正常，第一列却读不到 | `repr` 能显示隐藏的 BOM。跨行字段要交给 CSV 解析器处理。[按记录读表格](./basics/csv) |
| 重复搜索让原文多出标签 | 检查命中项是否和索引共用标签列表。[分离查询结果](./basics/document-index#search) |
| KeyError、字段值是 None | `get(key, default)` 仅对不存在的键使用默认值。核对字段是否允许 null。[字典](./basics/dicts) |
| 修改一个对象却改变另一个对象 | 检查是否复用了可变默认值或嵌套容器。[拷贝与共享](./basics/copies) · [文档索引](./basics/document-index) |
| ValidationError、字段未提交和 null 混淆 | 查看 `exc.errors()` 的 loc、type，并比较 `model_dump(exclude_unset=True)`。[模型校验](./engineering/validation) |

## HTTP 与 FastAPI

| 排查入口 | 处理方式 |
|---|---|
| WinError 10048、Address already in use | 检查运行中的第 2 章服务和根目录 main.py 是否都占用 8000。[运行调试](./fastapi/launch) |
| 401、403、404 或越权 | 确认 Bearer 凭据及当前数据所有者。示例中 demo-b 读不到 demo-a 创建的记录。[认证和权限](./fastapi/auth) |
| 405 Method Not Allowed | 核对 GET / POST，留意同一路径注册的方法以及固定路由顺序。[路由](./fastapi/routing) |
| 413、415 或上传文件名缺失 | 检查文件字节数、扩展名和 multipart 表单字段名 `file`。[上传与下载](./fastapi/upload) |
| 422 Unprocessable Entity | 查看 `detail[0].loc`。body 检查 JSON 结构，query 检查 URL 参数，path 检查编号和路由匹配。[四个复现实验](./fastapi/constraints) |
| ResponseValidationError 或 500 | 检查服务返回值缺失的必填字段，用 TestClient 复现原始堆栈。[响应契约](./fastapi/response) |
| Depends 被调用多次 | 比较是否同一次请求、同一依赖以及是否禁用了缓存。[依赖注入](./fastapi/depends) |

## 核对旧教程写法 {#old-code}

先用 [e02_environment.py](./engineering/environment) 确认运行环境，以下写法对应本工程版本。

| 读到的代码或现象 | 本工程的处理 |
|---|---|
| `obj.dict()`、`obj.json()`、`parse_obj` | Pydantic 2 优先用 [model_dump、model_dump_json](./engineering/validation)、[model_validate](./engineering/models) |
| `from pydantic import BaseSettings` | 从 [pydantic_settings](./engineering/settings) 导入 `BaseSettings`，安装包名带连字符 |
| `@validator`、`@root_validator` | [field_validator、model_validator](./engineering/validation) 的签名和返回值要按校验时机重写 |
| `asyncio.wait([fetch()])` | 先用 [create_task](./engineering/asyncio) 包装协程，再传任务集合 |
| `session.query(...)` | SQLAlchemy 2 的示例用 [select 与 Session.scalars](./fastapi/orm) |
| `@app.on_event("startup")` | 用 [lifespan](./fastapi/deploy) 集中创建资源，在 `yield` 之后释放 |

官方说明 · [Pydantic 2 迁移](https://docs.pydantic.dev/latest/migration/) · [SQLAlchemy 2 会话](https://docs.sqlalchemy.org/en/20/orm/session_basics.html) · [FastAPI 生命周期](https://fastapi.tiangolo.com/advanced/events/)

## 并发、存储与流式响应

| 现象 | 处理方式 |
|---|---|
| coroutine was never awaited | 调用 async 函数后需要等待或调度它。脚本用 asyncio.run，正在运行的协程内直接 await。[协程](./engineering/asyncio) |
| Passing coroutines is forbidden | 传给 asyncio.wait 的成员先用 create_task 调度，或用 gather 等待结果。[任务与超时](./engineering/bounds) |
| 异步接口越写越慢 | 查找 async def 内的同步 HTTP、time.sleep 和大计算，逐段测量耗时。[阻塞排查](./fastapi/async) |
| no such table 或回滚后 Session 不可用 | 排查内存库连接是否共享，检查异常后的事务边界。[数据库会话](./fastapi/transactions) |
| 缓存一直返回旧数据 | 检查写入提交和清缓存的先后顺序、键中是否含身份和版本。[缓存失效](./fastapi/cache) |
| SSE 一次性收到所有文字 | 使用真实流式连接，检查事件间隔、空行和中间层缓冲。[流式响应](./fastapi/sse) |

## 前三篇运行入口与故障排查 {#extension}

用 PyCharm 打开[配套工程](/workshop.zip)里的 `document-workshop` 根目录，使用 Python 3.12 项目解释器。第一次先按[解释器与依赖](./basics/pycharm)安装根目录 `requirements.txt`。下表按 **右键 → Run** 设计，不需要启动全套系统。文件前缀是原实验编号，网站插入新章后以文件名为准。

| 想验证什么 | 打开文件 | 观察点 |
|---|---|---|
| [标题缺少标记却入库](./basics/collections#rule) | `basics/b06_rules.py` | 分开检查标题标记、标题内容和空白正文 |
| [相同编号覆盖他人的标题](./basics/collections#index) | `basics/b07_index.py` | 以读者和编号做键，区分缺失标签与显式空值 |
| [保存失败后旧文件变空](./basics/json#replace) | `basics/b12_replace.py` | 新文件写完并关闭后再替换 |
| [直接调用有日志，走路由却没有](./basics/decorators) | `basics/b14_registration.py` | 比较注册表中保存的对象和最终函数名 |
| [旧记录有来源，单独公开仍失败](./engineering/patch) | `engineering/e05_merge.py` | 取显式字段，合并后校验完整对象 |
| [明明有标题，却解析失败](./engineering/debug) | `engineering/e14_debug.py` | 断点对比 BOM、非法字节和真正的标题错误 |
| [部分超时后整批重复读取](./engineering/replay) | `engineering/e15b_replay.py` | 只重读 2 号，内容错误留在拒绝列表 |
| [创建成功却查不到](./fastapi/routers) | `web/f09_run.py` | 同一应用、同一读者、用创建返回的编号查询 |
| [冲突回滚后还有半批记录](./fastapi/transactions) | `web/f14_atomic.py` | 一次事务包住整个循环，再对照逐条提交 |
| [等模型时连接没有归还](./fastapi/async-orm) | `web/f14_await.py` | 会话内外分别等待，观察借出数从 1 变为 0 |
| [数据库回退后分类丢失](./fastapi/migrations) | `tests/test_migration_history.py` | 升级可恢复列定义，原来的自定义分类无法自动恢复 |
| [能读到正文却不应改名](./fastapi/auth) | `web/f18_ownership.py` | 分开看角色、租户和个人归属 |
| [流已经断开，结果算完整吗](./fastapi/sse) | `web/f17_reader.py` | 重复片段只显示一次，核对结束标记与总数 |
| [第一段会不会等到最后才到达](./fastapi/sse) | `web/f17_live.py` | 客户端确认收到第一段后才生成结束事件 |
| [同一服务怎样分别统计文档](./fastapi/deploy) | `tests/test_shelf.py` | `GET /documents/stats` 按当前用户计数，固定路径先登记 |
| [重试创建出两条任务](./fastapi/tasks) | `web/f18_retry.py` | 同一文档版本复用任务号，重开后再扫不多写 |
| [新库能跑，旧库却报缺列](./fastapi/deploy) | `web/test_documents.py` | 用 **Run pytest**，新旧两份数据都要在重开后可读 |
| [清洗](./basics/clean-time)与[时区](./basics/dates#history) | `basics/b12_clean_time.py` | 跨日转 UTC，拒绝非法日期与缺少时区的记录 |
| [接口替身](./basics/protocols) | `basics/b17_protocols.py` | 替换客户端后的业务行为 |
| [网络读写](./engineering/network) | `engineering/e07a_network.py` | 本机 TCP 与 HTTP 状态 |
| [HTTPX 收到的响应缺少字段](./engineering/httpx) | `engineering/e08_httpx.py` | 先判断状态，再解析 JSON 和校验字段 |
| [服务还没收到请求就超时](./engineering/pool) | `engineering/e08_pool_local.py` | 从服务收到的路径看出哪一次请求还在等连接 |
| [控制积压](./engineering/queue) | `engineering/e11a_pipeline.py` | 区分待处理上限和执行上限 |
| [并发查询](./fastapi/async-orm) | `try_async_orm.py` | 三次读取，连接峰值 2，结束时 0 |
| [升级、降级、再升级](./fastapi/migrations) | `try_migrations.py` | 旧手册始终可读，分类列随版本变化 |
| [跨租户读取](./fastapi/oauth) | `verify_extension.py` | 先预热缓存，再验证 401、403、404 |

### 三种实验环境

1. **默认版**。`verify_service.py` 验证原有上传、检索、删除。`verify_extension.py` 在单独的临时 SQLite 库验证异步会话、迁移、机器身份和缓存替身 FakeRedis。想手动操作，启动 `main_extension.py`，访问 [8023 的接口页](http://127.0.0.1:8023/docs)。两个版本的数据互不影响。
2. **本机 PostgreSQL**。Windows x64 在 PyCharm 里为当前解释器再安装 `production/requirements.txt`，运行 `verify_extension_pg.py`。脚本创建一次性 PostgreSQL 实例，依次验证迁移、并发和授权。缓存仍是替身。若出现 `ProactorEventLoop`，请从这个入口启动，避免在已运行的 Python Console 内嵌套事件循环。
3. **完整容器实验**。先启动支持 Linux 容器和 Compose v2 的 Docker，再右键 `verify_extension_stack.py`。首次构建需要下载镜像与依赖。脚本启动独立的 PostgreSQL、Redis 和校验容器，使用内存盘和临时项目名，结束后清理这组容器。成功时最后的检查日志包含 `PostgreSQL + Redis verification passed`。该入口执行自动化验收，不提供常驻 HTTP 端口。

### 遇到问题先查哪一层

| 现象 | 定位入口 |
|---|---|
| 找不到 `alembic` 或 `jwt` | 更新下载包，在项目解释器安装根目录依赖。导入名 `jwt` 对应发行包 `PyJWT` |
| `no such column` 或旧行字段缺失 | 对比[版本号、真实列和旧行](./fastapi/migrations)，不要直接删库重来 |
| 流式响应期间池耗尽 | 检查[依赖退出顺序](./fastapi/depends)与[连接占用时间](./fastapi/async-orm) |
| `invalid_scope`，或者收到 401、403、404 | 分开检查[申请范围、角色和资源归属](./fastapi/oauth) |
| 登录后访问错误租户 | 检查[缓存键](./fastapi/cache)与数据库查询是否同时使用可信租户 |

## 大模型问答与工具调用 {#llm}

### 第四篇的运行入口

按章内文件名在 PyCharm 右键运行。旧的 `labs/lXX_*.py` 保留原名，数字不一定等于新章号。下表基础路径都不需要密钥。

| 想验证什么 | 运行文件 | 先看哪一个结果 |
|---|---|---|
| [请求协议差异](./llm/adapters) | `try_providers.py` | 三种协议如何处理工具、拒答、缺失用量和中断 |
| [图像字段](./llm/vision) | `try_vision.py` | 票号前导零、金额不符进入复核 |
| [温度](./llm/parameters)、[并行回填](./llm/loop)、[费用](./llm/metrics) | `try_llm_limits.py` | 先完成的读取不会改变关联编号 |
| [问答回放](./llm/workshop) | `try_qa_providers.py` | 同一批合成数据，Alice 可读，Bob 不可见 |
| [按事件读取](./llm/sse)与[并发控制](./llm/concurrency) | `labs/l15_reader.py`、`labs/l16_lease.py` | 验证多行事件边界、取消和许可释放 |
| [正常回答和中途断流](./llm/workshop) | `try_qa_trace.py` | 同一文档保留两份记录，核对 `call_id`、末事件和用量是否完整 |
| [完整服务](./llm/workshop) | `verify_llm.py` 或 `main_llm.py` | 前者用临时库，后者复用第三篇文档柜 |

只有在对应脚本的运行配置中显式设置真实调用开关，才会发送合成材料并可能产生费用。`try_providers.py` 用 `TUTORIAL_PROVIDER` 指定 responses、chat 或 anthropic。`try_vision.py` 用 `TUTORIAL_VISION=1`。原有 `try_model.py` 使用独立的 `TUTORIAL_LIVE=1`。模型和密钥按章节在本机配置。退出实验时移除开关，不要在整个项目共享配置。

### 从问答症状反查

| 遇到的现象 | 优先检查 |
|---|---|
| 没有模型账号，想在 PyCharm 跟着做 | 运行 `labs/l05_first.py` 或 `verify_llm.py`，默认不联网。[首次调用](./llm/first) |
| HTTP 200 但没有文字 | 检查输出类型、拒答、工具请求和完成状态。[请求与响应](./llm/protocol) |
| 追问丢失上下文 | 核对最近完整轮次、当前身份和历史预算。[多轮对话](./llm/context) |
| JSON 格式正确，内容却对不上文档 | 分开检查 Schema、字段关系与原句。[业务校验](./llm/validation) |
| 提示工具结果缺失 | 检查 `call_id`、首轮输出项和回填类型。[执行与回填](./llm/loop) |
| 模型拒答仍触发查询 | 在[协议解析](./llm/protocol)检查整份响应，在[工具分派](./llm/tools)检查实际读取次数 |
| 已显示文字，末尾却断了 | 区分文本结束与响应完成，查失败事件。[流式事件](./llm/stream) |
| 请求越来越慢或反复 429 | 检查排队、总时限、重试层数和限流原因。[并发控制](./llm/concurrency) · [重试](./llm/retry) |
| 更换模型后怎样验证效果 | 在同一批题上分别比较任务成功率、权限、费用和耗时。[评测](./llm/evaluation) |
| 在 /docs 找不到问答接口 | 停止旧入口，改用 `main_llm.py`。仅使用合成材料。[综合实战](./llm/workshop) |

### 有原文，为什么离线问答仍说资料不足？ {#same-document}

这次用一份新的合成文档提问“明细导出支持分页吗？”。下面是完整文件内容。

```text [export-guide.md]
# 跨页导出说明

明细导出支持分页。每页最多 37 条。
```

三个示例各用自己的临时数据库。第一步拿到正文后，后两步分别存入同一份标题和正文。即使它们都返回编号 1，也不能跨库共用编号。

| 检查位置 | 本地读到的结果 | 下一步看哪里 |
|---|---|---|
| [文档服务](./fastapi/upload) | 不合法的 UTF-8 字节得到 422，提示“请使用 UTF-8 编码”。使用带 BOM 的 UTF-8 文件后，标题为“跨页导出说明”，正文保留 37 | 还没有读到文字时，先排查文件解码 |
| [离线问答](./llm/workshop) | Alice 得到“资料不足。”，回放用量 218 | `qa/offline.py` 只在问题含“分页”、正文有一整行“接口查询支持分页。”时返回设定答案。新文档没有那一行 |
| [检索问答](./rag/workshop) | 建索引后，Alice 的候选原文含“明细导出支持分页。每页最多 37 条。” | 候选包含原句，说明本次检索找到了证据。这里只展示候选，不能据此评价真实模型的推理能力 |

换成 Bob 的身份后，按编号读取 Alice 的文档和请求离线问答都返回 404，检索问答只给“资料不足。”。同样四个字，Alice 遇到的是固定回包条件，Bob 的可见范围里没有这份文档。先确认请求身份和候选原文，再看生成环节。

### 同样是 15 分钟，为什么一个还在等，另一个已经转人工？ {#wait-boundary}

两个示例都从 10:00 计时，且已经确认只有扣减、发放或业务侧查空。它们各自的业务条款决定了等号放在哪里。

| 示例 | 10:14 | 10:15 | 10:16 |
|---|---|---|---|
| [第六篇订单 A17](./agent/workshop)，超过 15 分钟才复核 | wait | wait | review |
| [第十二篇对账 REC-020](./capstone/match)，到期即可判为疑似缺单 | wait | missing | missing |

订单 T30 在 10:57 查发放超时，仍返回 `unknown`。时间再长也不能替代一次成功的查询。A17 在 10:37 转入复核，服务重开后对同一个任务批准两次，依次返回 200 和 409，最终只有一张工单。

## 第五篇 RAG 实验环境与复现 {#rag}

### 第五篇的补充实验

| 问题 | PyCharm 入口 | 运行条件 |
|---|---|---|
| [扫描页与表格](./rag/ocr) | `try_ocr.py` | 默认回放实测识别框，独立安装 `page_lab/requirements.txt` 后可启用 `LAB_OCR=live` |
| [图文检索](./rag/multimodal) | `try_multimodal.py` | 基础依赖，数字图形与文字分路排名 |
| [版本与撤权](./rag/access) | `try_index_revision.py` | 基础依赖，批量对齐、命中后复查 |
| [关键词与重排](./rag/hybrid) | `try_hybrid.py` | 基础依赖，改变候选窗口 |
| [多轮证据](./rag/context) | `try_evidence.py` | 基础依赖，复现冲突、部分回答和权限变更 |
| [100 题回归](./rag/ragas) | `try_rag_eval.py` | 基础依赖先跑。选修用独立环境装 Ragas 0.4.4 并设置 `RAGAS_IDS=1` |
| [同题对比三路检索](./rag/pgvector) | `verify_rag_eval_pg.py` | 按下方路径 3、4 准备本地模型与数据库，查看输出的报告目录 |
| [Milvus Lite](./rag/milvus) | `try_milvus.py` | 另建虚拟环境，安装 `milvus_lab/requirements.txt`，无需常驻服务 |

只读正文可以看每一步的输入、结果与反例。配套程序保留了 `rag_labs` 中的原始文件名，文件编号和更新后的章序可能不同。可选依赖分别安装，不要覆盖正在使用的基础环境。

### 先选一条运行路径

1. **只看网页**　打开[向量夹角](./rag/distance)、[切块窗口](./rag/chunks)、[四路检索](./rag/hybrid)或[证据回放](./rag/context)。前两个在浏览器内计算，后两个重放固定题集的本地实测结果。无需模型账号。
2. **基础实验**　解压[配套工程](/workshop.zip)，在 PyCharm 打开 document-workshop 根目录。选择 Python 3.12 的项目虚拟环境，在根目录 `requirements.txt` 安装依赖。可运行 `rag_labs` 的 30 个脚本、`verify_chain.py`、`verify_rag.py` 和 `main_rag.py`。旧下载包没有本篇文件，重新解压到独立目录以保留自己的改动。
3. **真实检索**　打开子目录 `retrieval/requirements.txt`，用同一解释器安装选修依赖。若无安装提示，在 Settings → Python Interpreter 中逐个安装文件列出的包及版本。Windows x64 还包含独立数据库实验所需的 pgserver。先 Run `fetch_models.py`，再 Run `run_retrieval.py` 或 `chain_vectors.py`。首次需联网下载约 321 MB 公开权重和分词器，后续复用本地校验过的缓存。只想使用 BM25 时不用下载。
4. **数据库对照**　Windows x64 上运行 `verify_pg.py` 会在临时目录启动一个本机 PostgreSQL 进程，退出时停止并清理。只用于隔离的合成数据实验。其他平台需自行确认 pgserver 是否支持对应解释器和系统，或在独立实验库中使用 `rag/postgres.py` 的参数化 SQL。不要指向生产环境。
5. **可选生成**　`try_rag.py` 默认使用临时数据和摘录。只有按[综合实战](./rag/workshop)为该脚本单独开启真实调用，才会将自编样本交给外部生成模型，可能计费。

### 碰到问题从哪里查

| 现象 | 建议先看 |
|---|---|
| 长文把例外条款切开 | [重叠窗口](./rag/chunks) · [父子分块](./rag/structure) |
| 编号正常、口语问法查不到 | [中文分词](./rag/inverted) · [混合检索](./rag/hybrid) |
| 余弦排序与数据库相反 | [度量方向](./rag/distance) · [pgvector SQL](./rag/pgvector) |
| 相似度高却答错 | [上下文](./rag/context) · [检查引用](./rag/citations) |
| 空向量、维度不一致 | 在[嵌入实验](./rag/embedding)拦截无效向量，再查[模型与索引](./rag/models)是否匹配 |
| 检索总分正常，换身份却查错 | [按身份构造题集](./rag/dataset) · [检查授权时点](./rag/access) · [双来源删除实验](./rag/workshop) |
| 换模型后旧向量仍在 | [发布与增量更新](./rag/updates) |
| 看不出重排有没有帮助 | [真实指标](./rag/metrics) · [错题对照](./rag/diagnose) |

实测配置为 Windows x64、Python 3.12.13、NumPy 2.5.5、ONNX Runtime 1.32.0、tokenizers 0.22.2、PostgreSQL 16.2、pgvector 0.6.2、langchain-core 1.9.5。使用 Xenova 的 BGE 中文小模型与 BGE 重排模型量化版，修订号和校验值见 `rag/neural.py`。资料与问题见 `rag/cases.py`。实验验证了检索排序、程序分支与引用校验，没有实测在线生成质量。

## 第六篇 Agent 实验环境与复现 {#agent}

### 从问题定位实验

所有入口都可以在 PyCharm 中右键运行。沿用旧脚本文件名，网页插入新章后按文件名定位。默认使用合成数据。可先看页面推演，不用配置模型。

| 要验证的行为 | 对应入口 | 验收点 |
|---|---|---|
| [哪里需要模型选择](./agent/intro) | `try_order_paths.py` | 同一时刻比较 A17 和 T30，再把 U50 的支付和发放换序 |
| [手写回填](./agent/loop)与[独立选路](./agent/retrieval) | `try_order_messages.py` | 同一 SDK 下检查 1、3、5 条输入，再检查非法参数后的读取次数 |
| [固定和自适应检索](./agent/agentic-rag) | `try_agentic_rag.py` | 缺少商品类型时追问，超时不冒充查空 |
| [编号正确，回答却错了](./agent/langchain) | `agent_labs/a09_langchain.py`、`agent_labs/a09_verified.py` | 对照 B01 和 A17。选修 `a09_provider.py` 另装 `langchain-openai==1.8.11`，仍使用本地 HTTP 回放 |
| [中间件与运行上下文](./agent/middleware) | `try_middleware.py` | 实际运行 LangChain，模型消息回放 |
| [并发状态归并](./agent/state) | `try_graph_merge.py` | 多分支结果与冲突处理 |
| [旧偏好重放](./agent/memory) | `try_agent_memory.py` | 跨店隔离，撤回后旧版本不能复活 |
| [在途取消和重试](./agent/trace) | `try_agent_runtime.py` | 先清理资源，取消后不再读下一项 |
| [恢复审批](./agent/approval) | `agent_labs/a17_checkpoint.py`、`agent_labs/a18_approval.py` | 重新打开检查点，复查发放状态改变时是否仍会写入 |
| [提交后中断](./agent/service) | `tests/test_agent.py` 的 `test_crash_after_commit` | 用 PyCharm 的 pytest 运行这一项，检查待核对状态、重复批准和单张工单 |
| [四次排查](./agent/workshop) | `verify_agent.py` | 对比 A17、T30、X60，重启后再次审批，最后仅一张工单 |
| [SDK 异常回放](./agent/debug) | `try_agent_failures.py` | 未完成响应和非法参数都停止执行 |
| [Dify 对照](./agent/dify) | `try_dify.py` | HTTPX 本地回放，不依赖 Dify 账号 |

`try_agentic_rag.py` 的独立选修开关是 `TUTORIAL_AGENTIC_RAG=1`，还需 `OPENAI_MODEL` 和 `OPENAI_API_KEY`。只对这个文件单独配置。开启后会向模型端发送合成任务信息，可能计费。默认没有该开关。

1. **只阅读**　从[什么是 Agent](./agent/intro)开始。五个实验使用页面内的数据。可以直接操作[工具循环](./agent/loop)、[状态更新](./agent/state)、[条件路由](./agent/routing)、[重启恢复](./agent/recovery)和[三种路径对比](./agent/evaluation)，无需登录或启动本机服务。
2. **在 PyCharm 运行**　将[新版配套工程](/workshop.zip)解压到新文件夹。用 File → Open 打开含 `pyproject.toml` 的 document-workshop 目录，选择 Python 3.12 虚拟环境。打开根目录 `requirements.txt`，通过缺失依赖提示安装。可对照[解释器设置](./basics/pycharm)和[依赖管理](./engineering/dependencies)。不要把裸脚本单独拖进一个没有依赖的工程。
3. **本地示例**　基础入口为 `agent_labs/a01_intro.py`。在默认配置中保留将项目内容根目录加入 PYTHONPATH，供 `from agent` 和 `from rag` 使用。先单独运行 `verify_agent.py` 验收，预期最后显示“工单数 1”。跨进程恢复示例 `a19_recovery.py` 会创建两个临时子进程，首次加载依赖需要等几秒。
4. **本机接口**　运行 `main_agent.py` 后访问[本机 API](http://127.0.0.1:8000/docs)。与前几篇的服务分开启动。[综合实战](./agent/workshop)给出了创建、审批、重复提交和可选真实工具选择的步骤。课堂身份仅供本机模拟。默认不需要密钥，不启用付费模型。
5. **可选 PostgreSQL**　在 Windows x64 另安装 `retrieval/requirements.txt`，运行 `verify_agent_pg.py`。它创建独立的临时 PostgreSQL 实例，先输出 review，再输出 rejected，退出时清理。不需要下载向量模型，也不要连接业务库。其他环境可直接做 SQLite 实验。

| 症状 | 优先核对 |
|---|---|
| 旧教程的 create_react_agent 提示弃用 | [LangChain v1 入口](./agent/langchain) |
| 工具不断重复执行 | [状态合并](./agent/state) · [步数上限](./agent/limits) |
| 进程重启后无法继续审批 | [检查点](./agent/checkpoint) · [故障恢复](./agent/recovery) |
| 同一任务出现两张单 | [幂等键](./agent/idempotency) |
| 收不到工具进度 | [SSE 帧与事件回放](./agent/stream) |
| 需要给模型选择工具打分 | [评测标准](./agent/evaluation) · [失败复盘](./agent/debug) |

验证环境为 Python 3.12.13、LangChain 1.7.0、LangGraph 1.3.4、langgraph-checkpoint-sqlite 3.2.0。可选 PostgreSQL 保存器版本为 3.3.0。综合服务使用脚本策略，五个网页实验均在浏览器内运行，网页不会连接读者的业务系统。[效果评测](./agent/evaluation)中的调用次数来自合成任务，不能当作在线模型评测结果。

## 第七篇 MCP 实验环境与复现 {#mcp}

**两个本机实验。** 用基础解释器运行 [try_mcp_discovery.py](./mcp/discovery)，比较 Alice 和 Bob 的目录，以及收到变更后的刷新。再运行 [try_mcp_remote.py](./mcp/remote-auth)，分别看凭据无效、资源不匹配、缺权限和工具拒绝。脚本使用本机回环和合成身份，未连接企业授权平台。旧的 `mcp_labs` 文件名保持不变。

**只想看懂一次工具调用**　从[什么是 MCP](./mcp/intro)读起，打开[架构](./mcp/architecture)、[报文回放](./mcp/protocol)、[参数校验](./mcp/schema)、[传输对照](./mcp/http)和[故障模拟](./mcp/reliability)五个互动实验。页面使用合成样本和已采集的报文，浏览器不需要连接你的本机工具。

**可选运行环境**　从[下载包](/workshop.zip)解压出新的 document-workshop 文件夹，在 PyCharm 用 File → Open 打开包含 pyproject.toml 的根目录，选择 Python 3.12 虚拟环境。打开根目录 `requirements.txt`，通过依赖提示安装。遇到解释器或包问题可查看[环境配置](./basics/pycharm)和[依赖管理](./engineering/dependencies)。保持 PyCharm 将项目内容根目录加入 PYTHONPATH，以便复用 agent、rag、mcp_workshop。避免将自己的文件命名为 mcp.py。

| 想完成什么 | 在 PyCharm 中右键 Run | 验收 |
|---|---|---|
| 第一个进程内服务 | `mcp_labs/m05_first.py` | 不用模型就可以发现并调用工具 |
| 查看原始 stdio 消息 | `mcp_snapshot.py` | 三次请求分别收到同编号的响应 |
| 对照三种测试路径 | `mcp_labs/m23_testing.py` | 进程内、stdio、HTTP 三行通过 |
| 完整项目 | `verify_mcp.py` | 八题业务状态、证据与读取顺序一致 |
| 对照多个服务 | `split_mcp.py` | 三个本机服务组合四个工具，得到 wait 和 A1 |
| 供其他客户端使用 | `main_mcp.py` | 保持运行，连接 `http://127.0.0.1:8765/mcp`，完成后停止服务 |

前五项使用临时进程或临时端口，无需先启动最后一项。默认示例不要求密钥、真实订单或 Codex 账户。固定服务只监听回环地址，默认模拟 Alice。其他本机进程也可能访问它，切勿放入私有数据。

**可选适配器**　[第 23 章](./mcp/langchain)的 `try_mcp_adapter.py` 还需要 `adapter/requirements.txt`。它使用 Beta 版 LangChain 集成。基础示例不需要这组额外依赖。

| 症状 | 对应章节 |
|---|---|
| 旧教程的 FastMCP、initialize 与代码对不上 | [版本迁移](./mcp/hosts) · [协议消息](./mcp/protocol) |
| 工具能列出却不能调用 | [参数和结构化返回](./mcp/schema) · [错误分类](./mcp/errors) |
| 终端卡住或有一行非 JSON 消息 | [stdio](./mcp/stdio) · [Inspector](./mcp/inspector) |
| 令牌有效却看不到订单 | [授权和资源归属](./mcp/auth) · [安全边界](./mcp/safety) |
| 请求超时后 Agent 误报缺单 | [超时对照](./mcp/reliability) · [自动化测试](./mcp/testing) |

第七篇按 [MCP 2026-07-28 规范](https://modelcontextprotocol.io/specification/2026-07-28)和[官方 Python SDK v2](https://py.sdk.modelcontextprotocol.io/)编写。验证环境为 Python 3.12.13、mcp 2.4.0、LangGraph 1.3.4 和 LangChain 1.7.0。本次复核使用 Inspector CLI 2.20.0。隔离的 Codex CLI 0.153.4 接入记录沿用[此前的本机 HTTP 联调](./mcp/hosts)，不代表已验证每个桌面版本。授权实验使用课堂令牌，未连接生产认证系统或付费模型。

## 第八篇 多智能体协作与评测 {#multi}

| 示例 | PyCharm 入口 | 运行条件 |
|---|---|---|
| [技能换版与下线](./multi/loader) | `try_skill_snapshot.py` | 基础依赖，仅读取随包样本和临时副本 |
| [长任务执行控制](./multi/harness) | `try_harness.py` | 临时数据库，两个子进程先后执行 |
| [Deep Agents](./multi/deepagents) | `try_deepagents.py` | 单独创建 Python 3.12 环境，安装 `deep_lab/requirements.txt`，无需模型密钥 |
| [并行任务取消](./multi/recovery) | `multi_labs/u20_cancel.py` | 用章内脚本观察取消和清理顺序 |
| [A2A 双服务](./multi/a2a) | `verify_a2a.py` | 本机两个独立进程，临时端口和数据库，验证交接、补充输入与取消 |

`try_harness.py` 和 `verify_a2a.py` 请运行完整文件，不要在 Python Console 逐行粘贴启动子进程的代码。Deep Agents 使用脚本化的模型消息，工具和子图实际执行。对比实验涉及的版本与验证边界见各章。

**网页演示**　从[三种架构的取舍](./multi/choice)入手，依次体验[上下文预算](./multi/compression)、[技能加载](./multi/loader)、[计划调整](./multi/replan)、[三种分工方式](./multi/supervisor)和[故障模拟](./multi/recovery)。模拟器在浏览器内运行，输入只用于当前演示。

**在电脑上复现。** 下载[新版配套工程](/workshop.zip)，解压后用 PyCharm 打开包含 `verify_multi.py` 的 document-workshop 目录，选择 [Python 3.12 解释器](./basics/pycharm)，安装根目录 `requirements.txt` 的默认依赖。旧工程请单独保留，避免覆盖自己的练习。所有必修内容都可离线运行，无需启动第七篇的 HTTP 服务。

| 想解决的问题 | 在 PyCharm 右键运行 | 先看哪里 |
|---|---|---|
| 只加载需要的技能 | `multi_labs/u08_loader.py` | [4 个技能目录与权限](./multi/loader) |
| 父子 Agent 各自看到了什么 | `multi_labs/u15_supervisor.py` | [真实 LangChain 循环与模型替身](./multi/supervisor) |
| 同一任务出现两次或上下文串单 | `multi_labs/u19_parallel.py` | [消息隔离](./multi/isolation) · [分发与汇总](./multi/parallel) |
| 一个分支失败后怎样继续 | `multi_labs/u20_recovery.py` | [只重跑失败分支](./multi/recovery) |
| 检查 20 道开发题和 10 道预留题 | `verify_multi.py` | [评分器](./multi/evaluation) · [综合项目](./multi/workshop) |
| 比较单角色和多角色决策 | `try_multi.py` | [用量与开销](./multi/cost) |

第八篇使用第七篇的依赖版本。第 8 章还会读取随包提供的四份 `SKILL.md`，请保留它们与脚本的相对位置。综合项目的默认入口复用 FastAPI、LangGraph、进程内 MCP 和合成规则。选修脚本也默认离线，只有为它单独设置 `TUTORIAL_LIVE=1` 并配置模型及密钥后才会发起付费请求。教程已用模拟 HTTP 回包验证 SDK 的调用和用量读取，未用付费模型测量效果、费用或延迟。

## 第九篇 AI 应用生产级工程化 {#production}

**故障回放**　网页提供[任务状态机](./production/state)、[网关降级](./production/routing)、[费用结算](./production/budget)、[队列积压](./production/capacity)、[调用树](./production/tracing)和[灰度回滚](./production/rollout)。这些交互都在浏览器里运行，使用教学数据，不会修改本机服务。

**默认复现。** 下载[配套工程](/workshop.zip)，将它解压到独立目录。用 PyCharm 打开包含 `verify_production.py` 和 `compose.yaml` 的 document-workshop 目录。选用 [Python 3.12](./basics/pycharm)，安装根目录的 `requirements.txt`。本篇新增 OpenTelemetry SDK，已有环境也要补齐新依赖。安装完成后必修脚本可离线运行，无需付费模型。

| 想验证什么 | 在 PyCharm 运行 | 对照章节 |
|---|---|---|
| 旧 Worker 迟到时，谁能更新任务 | `production_labs/p08_recovery.py` | [租约与接管](./production/recovery) |
| 如何检查传播的请求头和追踪编号 | `production_labs/p18_tracing.py` | [OpenTelemetry](./production/tracing) |
| 防止升级后放行错误结论 | `production_labs/p20_evaluation.py` | [自动化评测](./production/evaluation) |
| 一次跑完故障注入和重复审批 | `verify_production.py` | [综合实战](./production/workshop) |
| 通过 HTTP 提交和查询独立进程的任务 | 先启动两个 `main_production.py` 配置，再运行 `verify_stack.py` | [API 与 Worker 的设置](./production/workshop) |
| 本机 PostgreSQL、Redis、API 和 Worker 联调 | 先启动 Compose，再运行 `verify_stack.py` | [部署与健康检查](./production/compose) |

默认入口使用临时 SQLite、fakeredis、内存追踪和模拟供应商。需要单独验证真实 PostgreSQL 时，可在 Windows x64 的 Python 3.12 环境安装 `production/requirements.txt`，运行 `verify_production_pg.py`。该脚本通过 pgserver 创建临时数据库，Redis 仍用替身。其他平台可用 Compose。两种网络实验共用本机 8019 端口，请一次只启动一套。所有身份和审批回执仅供教学。

### 两个业务争用网关，要先查哪里 {#platform}

第九篇 25–28 章是独立选修。直接运行 `verify_platform.py`，不启动 Worker、数据库、外部模型或容器。它使用合成时钟与两套单独的计量规则。

| 症状 | 对照入口 |
|---|---|
| 批量任务占满两个位置，在线请求超时 | [身份与业务约束](./production/platform) · [逐拍查看队列](./production/queues) |
| 中断后只留下半句，费用为什么未知 | [按业务核对每一次尝试](./production/metering) |
| 请求成功率没变，任务通过率降低 | [新旧路由与切回时刻](./production/migration) |

## 第十篇 Java 与 Python 混合 AI 应用架构 {#hybrid}

**先从一个问题入手。** 手机可以直接做[架构选型](./hybrid/choices)、[跟踪 ChatClient](./hybrid/chat)、[校验跨语言请求](./hybrid/contract)、[模拟 SSE 断开](./hybrid/stream-relay)、[重试预算](./hybrid/resilience)和[分布式追踪](./hybrid/tracing)。实验用浏览器本地数据，不会访问你的业务服务。

**准备配套工程。** 解压[下载包](/workshop.zip)，用 PyCharm 打开含 `requirements.txt` 的 `document-workshop` 根目录。按[解释器配置](./basics/pycharm)选择 Python 3.12 并安装依赖。两个 Java 项目在 IDEA 分开打开各自的 `pom.xml`，选择作为项目打开，等待 Maven 同步。检查 Project SDK、Maven Runner 和运行配置的 JDK。首次解析依赖需要联网，课堂模型在本机回放，不需要密钥。

| 我想验证 | 先启动什么 | 运行与验收 |
|---|---|---|
| [单个 HTTP 查询](./hybrid/first-call) | IDEA 中 `hybrid/business`，JDK 8、Spring Boot 2.7.18，运行 `lab.business.BusinessApplication` | 8021 监听后用章内 Python 片段读取 A17 |
| [Spring AI 与 LangChain4j](./hybrid/spring) | IDEA 中 `hybrid/ai`，JDK 21、Spring Boot 3.5.10、Spring AI 1.1.2、LangChain4j 1.8.0 | 运行 `src/test/java` 中的测试。课堂使用离线模型替身 |
| [异步调查与工单](./hybrid/workshop) | 保留 8021，再用 PyCharm 运行 `main_hybrid.py`，监听 8020 | PyCharm 运行 `verify_hybrid.py`，检查重放、取消、20 道开发题和 10 道预留题 |
| [MCP 互通](./hybrid/mcp-client) | 保留 8021，另开 JDK 21 的 `lab.ai.AiApplication`，监听 8022 | PyCharm 运行 `verify_hybrid_mcp.py`，四次查询后检查 `review unknown` |
| [容器部署选修](./hybrid/deploy) | 先停本机 8021，选择 `hybrid/compose.yaml` 启动两个容器 | 宿主 PyCharm 仍可运行 `verify_hybrid.py`，无需启动本机 8020 |

**数据范围。** 直接运行时，Python 使用系统临时目录的 `hybrid-classroom.sqlite3`，Java 业务项目在运行工作目录的 `data` 下保存 H2 教学工单。两者重启后都可能保留。每次验收使用新请求键，避免碰到上次的状态。Compose 另用两个独立数据卷。所有接口和课堂凭据仅供本机合成数据实验。JDK 8 工程模拟存量业务，不能直接作为新生产系统的依赖方案。

## 第十一篇 AI Coding 与 Agent 辅助软件工程 {#coding}

**网页中的八个案例**　[编程循环](./coding/loop)、[上下文取舍](./coding/context)、[项目指令](./coding/rules)、[需求澄清](./coding/requirements)、[补丁审查](./coding/review)、[测试反例](./coding/tests)、[故障定位](./coding/logs)与[多 Agent 排程](./coding/parallel)。八个交互实验直接在浏览器中使用合成数据。每个案例都可直接查看输入与结果。

**可选运行环境**　解压[示例工程](/workshop.zip)，在 PyCharm 打开含 `verify_coding.py` 的 `document-workshop`，使用[项目 Python 3.12 解释器](./basics/pycharm)。Java 两个 Maven 项目在 IDEA 中分别打开，采用 JDK 8 模拟存量服务。首次导入需要获取依赖。第十一篇使用独立示例副本，不需要启动第十篇服务。

| 路线 | 运行入口 | 看什么结果 |
|---|---|---|
| [实战一 · 我的调查记录](./coding/integration) | 运行 `main_history.py`，再用 IDEA 打开 `coding/history/java/pom.xml`，运行 `lab.history.HistoryApplication`。最后在 PyCharm 运行 `verify_history.py` | 本机 8030 和 8031 的列表一致，Alice 为 03、02 再到 01，Bob 为 04。只练 Python 可单独运行 `tests/test_coding_history.py` |
| [实战二 · 回执错配](./coding/postmortem) | 运行 `verify_receipts.py`。Java 端打开 `coding/receipts/java/pom.xml`，运行 `lab.receipts.ReceiptWriter` | 合成任务 J1 的两单按编号核对，重放后仅有一条确认记录。这是序列化契约实验，无需常驻服务 |
| [研发 MCP](./coding/mcp) | 运行 `verify_coding_mcp.py` | 进程内读取四类教学证据，J3 请求被拒绝 |
| [自动化验收](./coding/automation) | 运行 `coding/gate.py` | 缺少同版本的证明时暂停，满足检查后进入人工审查 |
| [Mini Coding Agent](./coding/workshop) | 运行 `verify_coding.py` | 两轮候选、反例、最终 Diff 和 REVIEW_REQUIRED。默认只操作新建的临时副本 |

**五个 Skill** 放在 `coding/skills/`。打开下载包不会自动安装。可在[第 25 章](./coding/skills)查看全文与试用方法。**十份模板**放在 `coding/templates/`，也可按用途直接到以下页面复制。

- [项目、Java 和 Python 三份指令](./coding/rules) · [跨会话交接](./coding/handoff) · [开发任务单](./coding/task)
- [需求澄清](./coding/requirements) · [技术方案](./coding/design) · [审查清单](./coding/review) · [测试验收](./coding/tests) · [故障复盘](./coding/postmortem)

**模型与费用。** 五项课堂验收默认使用本地样本。Mini Coding Agent 只在专用运行配置设置 `CODING_LAB_LIVE=1` 并提供必要的模型配置时才请求外部模型，可能计费。该实验演示受限的编辑选择和反馈循环，真实编码产品的内部实现及模型效果不在验证范围内。

## 第十二篇 企业级 AI 综合项目实战 {#capstone}

**快速开始** · [进入第 1 章](./capstone/intro) · [下载配套工程](/workshop.zip) · [对照八个模块](./catalog#capstone) · [毕业设计](./capstone/defense)

解压后用 PyCharm 打开 `document-workshop`，选择 [Python 3.12 与项目依赖](./basics/pycharm)。不用预先运行前十一篇的服务。工作台仅处理合成数据，默认不调用付费模型。

| 想做什么 | 运行入口 | 看到什么才算通过 |
|---|---|---|
| 逐步复现 | `checkpoints_reconcile.py` 里的 `STOP_AFTER` 可选 1–8 | 默认到第 8 步，REC-018 仍有 1000 分差额且已复核 |
| 核对结果和评测 | `verify_reconcile.py` | 临时库内 10:05 等待、10:12 对齐，三组各 20 道开发题，MCP 回环可查三项工具 |
| 比较调查路径 | `verify_reconcile_routes.py` | [两组各六题](./capstone/compare)，纯规则各 5/6，漏掉晚到依据。固定与动态各 6/6，保留逐题轨迹 |
| 同样的时间条件下谁更好 | `verify_reconcile_cases.py` | [同等条件的对照](./capstone/compare)及[改口、故障和规则换版](./capstone/dataset) |
| 跨日与退款 | `reconcile/boundaries.py` | [独立计算](./capstone/defense)，到达可见时刻才计入，退款重放后净额 8 000 分 |
| 操作完整产品 | `main_reconcile.py` → [本机工作台](http://127.0.0.1:8022/) | 八个页面，导入 `reconcile/sample.csv` 两次，第二次识别四条重复。工作记录保存在本地 data 目录 |
| 联调 Java 8 | IDEA 打开 `reconcile/java/pom.xml`，运行 `lab.LedgerService`，按[第 22 章](./capstone/integration)配置 Python 并启动 | 右键 `verify_reconcile_stack.py` 检查真实跨进程调用，也可配置 `RECON_MCP=1` |
| 比较模型和检索 | [模型开关](./capstone/gateway) · [本地模型与检索](./capstone/search) · [评测对照](./capstone/compare) | 真实模型需要显式配置，注意费用和输入范围。评测面板用独立临时数据和离线策略 |
| 容器联调 | [Compose 操作说明](./capstone/deploy) | 容器中检查 Java 8、MCP、历史证据和 pgvector 四题对照 |

**网页演示** · [时间回放](./capstone/intro) · [双流水匹配](./capstone/match) · [规则版本](./capstone/rules) · [证据校验](./capstone/verify) · [调查图](./capstone/graph) · [复核恢复](./capstone/resume) · [三种方案](./capstone/compare) · [故障注入](./capstone/failure)

工作台与静态教程相互独立。浏览器收藏和阅读进度不会重置本地数据库。`reconcile/assignments.md` 汇总反例，`reconcile/delivery.md` 收录可复核的交付记录。

## 第十三篇 企业交付与项目答辩 {#delivery}

六组追问都能单独阅读。答辩里的数字来自配套工程的合成样本。先看[一页交付说明](./delivery/scope)，再看[同一个项目的两种讲法](./delivery/pitch)。

| 遇到的问题 | 在哪看答案 | 想核实证据时 |
|---|---|---|
| 为什么不用固定流程，省了多少 | [架构取舍](./delivery/choices) · [业务价值](./delivery/value) | `verify_reconcile_cases.py` 比对两组六题，展开 `routes` |
| 为什么换单后旧审批无效 | [记忆与权限](./delivery/memory) | `try_order_switch.py` 查最终受理表 |
| 怎样判断换模型后效果退化 | [分层评测](./delivery/evaluation) | `verify_reconcile.py` 区分检索与业务题 |
| 调用量翻倍，账单要翻倍吗 | [重试与发布](./delivery/operations) | `try_gateway_trace.py` 查看 T4 的两层尝试 |
| 有测试为什么还会改坏调用方 | [补丁审查](./delivery/review) | `try_contract_review.py` 对比两种参数绑定 |
| 业务侧查不到，到底有没有到账 | [完整排错](./delivery/incident) | 轻量路径看报告，进程联调见[第十二篇](#capstone) |

[模拟答辩](./delivery/mock)给出下一层追问和复盘示例，不需要启动配套服务。

## 第十四篇 Data Agent 与 Text-to-SQL {#data}

这是数据助手方向的选修。默认在 PyCharm 用原来的 Python 3.12 环境运行 `verify_data_agent.py`。不需要安装数据库或准备模型密钥。只使用独立临时经营数据，既不读对账文件，也不连接现有业务库。

| 要核验的问题 | 阅读位置 | 入口 |
|---|---|---|
| 二月为什么是两笔退款订单 | [样本](./data/database) · [交互图](./data/chart) | `data_agent/fixture.py` |
| 如何让模型无法改变租户 | [生成 SQL](./data/compile) · [只读约束](./data/guard) | `data_agent/query.py` |
| 超时和旧字段能否重试 | [纠错](./data/repair) · [图编排](./data/graph) | `verify_data_agent.py` |
| 实际 PostgreSQL 与 pandas | [临时数据库](./data/database) · [聚合](./data/chart) | 各自为可选项。Windows x64 可在独立解释器安装 `production/requirements.txt` 后运行 `verify_data_pg.py`。另装 pandas 后运行 `try_data_frame.py` |
| SQL 写法不同如何评分 | [独立参考查询](./data/evaluation) | `tests/test_data_agent.py` |

主线讲的是受约束的查询生成。自由 SQL、真实模型与生产账号不在默认实验范围。

## 第十五篇 模型推理、部署与选型 {#inference}

[先看一次请求](./inference/intro) · [模型版本与文件](./inference/files) · [缓存估算](./inference/cache) · [本机服务](./inference/local) · [测量原始结果](./inference/measure)

| 场景 | 入口与条件 |
|---|---|
| 不准备权重，先看 HTTP 与 SSE | `verify_inference.py` 自动启动和关闭回环服务。`fixture` 只回放协议，不计模型速度 |
| 自己打开接口 | 在 PyCharm 运行 `main_inference.py`，本机端口 8040。未设置规格时只回放，可用 `/health` 区分 |
| 真实 CPU 推理 | 按[文件说明](./inference/files)准备公开版本、校验值与可选依赖。在 `try_inference_bench.py` 里选 int8 或 q4，一次只载入一份权重 |
| 已有其他服务 | `try_local_provider.py` 默认使用模拟传输。显式选择[Ollama](./inference/ollama)或 [vLLM](./inference/serving)才会请求相应的本机端口 |

本地验证范围为 Windows x64、CPU、ONNX Runtime 1.32.0、两种固定导出。下载包没有模型文件。没有对 GPU、Ollama、vLLM 或外部托管服务做性能测试。

## 按业务问题找回放脚本 {#case-index}

[下载示例工程](/workshop.zip)的根目录也有这份索引。下列入口安装基础依赖后可独立运行，使用教学样本，不要求单独启动 Java、容器或外部模型。只看结果时，直接打开第一列的章节。

| 正在查什么 | PyCharm 入口 | 看哪些结果 |
|---|---|---|
| [为什么下次提问还带着旧回执](./llm/context) | `try_context_packet.py` | 比较消息筛选、预算和提示版本 |
| [文档换版后引用错了行](./rag/updates) | `try_table_release.py` | 核对表格、脚注、索引和回滚 |
| [任务通过率和工具选择率为什么不同](./agent/evaluation) | `try_agent_audit.py` | 按轨迹区分提议、拦截和执行 |
| [撤回的偏好还会不会被发送](./agent/memory) | `try_memory_view.py` | 看撤回之后的新消息 |
| [换单后旧审批迟到了](./agent/recovery) | `try_order_switch.py` | 两个进程核对当前目标和受理表 |
| [目录翻页时工具被撤回](./mcp/discovery) | `try_catalog_pages.py` | 比较迟到的旧回包和刷新结果 |
| [文档里夹着写入指令](./mcp/safety) | `try_tool_boundary.py` | 区分内容、提议、权限和读取次数 |
| [并行分支中断后谁会重跑](./multi/recovery) | `try_multi_restart.py` | 支付、发放和报告分开计数 |
| [请求量不变，费用为什么可能增加](./production/tracing) | `try_gateway_trace.py` | 展开跨层重试与缺失回执 |
| [为什么批量评测拖慢了在线问答](./production/queues) | `verify_platform.py` | 对照队列、账单和模型切回 |
| [一个位置参数怎样使查询变成空页](./coding/review) | `try_contract_review.py` | 比较旧调用、兼容签名和中断恢复 |
| [给固定流程相同条件后还差多少](./capstone/compare) | `verify_reconcile_cases.py` | 读取同一组路径的报告和挑战样本 |
| [退款订单怎么算，何时不出报告](./data/intro) | `verify_data_agent.py` | 临时经营数据与受限查询 |
| [暂时没有模型，怎样检查流式协议](./inference/local) | `verify_inference.py` | 只做本机协议回放，模型用量为空 |

## 示例版本与实测范围 {#versions}

下面按数据来源区分结果。**同一道题用本地替身跑通，只能说明程序按预定方式处理了该输入。** 实际模型效果、真实用户通过率和生产费用需要独立的数据。

| 类别 | 本次核对 | 读这些数字时要注意什么 |
|---|---|---|
| 直接执行 | Python 3.12、临时 SQLite、FastAPI、本机 MCP、JDK 8 业务服务与独立 JDK 21 示例 | 流程与异常在本机可核对，吞吐量受机器与并发影响 |
| 本地检索 | CPU 上的 BGE 检索和重排、临时 PostgreSQL 与 pgvector | 检索命中不等于生成答案正确，语料与模型版本见[检索说明](#rag) |
| 固定样本与界面回放 | 四路检索、Agent 运行记录、MCP 报文及页面模拟 | 页面显示已记录的样本或本地演算，点击演示不会实时访问业务系统 |
| SDK 与传输替身 | 结构化报告、SSE、超时、重试、异常降级 | 请求发往替身，样本 token 不代表真实账单 |
| 保留为选修 | 真实外部模型与付费账单、容器组完整启动、GPU 推理压测 | 本轮未实测。Compose 配置解析通过只证明编排文件能被读取 |

**可复查的指标口径**

- **完成率**按全部输入计，超时和错误仍在分母。若题目明确要求超时转人工，正确转人工可以通过该业务判断，但不代表上游请求成功。
- **首段耗时**从请求发出到第一个有效内容。心跳、响应头和只包含进度的消息另外记录。**全程耗时**直到完整终态或明确失败。只统计成功样本的分位数要同时报告失败数、截止时间和样本量。
- **用量和费用**按每次尝试保留。没有发请求可记零。请求已发而回执没有用量时保留未知，不拿其他尝试的已知费用代替整单。详见[计量算例](./capstone/performance)。

### 配套版本与运行入口

本地版本于 2026 年 12 月 27 日在 Windows 上用 Python 3.12.13、Pydantic 2.14.4、FastAPI 0.139.2、SQLAlchemy 2.0.59 和 OpenAI Python SDK 3.72.0 验证。完整版本在[配套工程](/workshop.zip)的 `requirements.txt` 和 `uv.lock` 中。基础篇只用标准库。

第四篇保留了对应接口的官方资料和示例版本。模型端使用本地 HTTP 和 SSE 样本，验证请求、解析、权限和故障分支。没有使用付费模型，也没有实测不同供应商的效果、价格或延迟。模型标识、接口支持和计费请以所用服务的当前说明为准。

在 PyCharm 的 **Run → Edit Configurations** 点加号，选择 **Python tests → pytest**，目标选工程根目录，使用项目解释器。使用完整开发环境运行时应无失败项。缺少 JDK 时请检查报告中的跳过原因。单独验证文档服务时右键 `verify_service.py` 运行，验证第四篇的离线问答则运行 `verify_llm.py`。第五篇运行 `verify_rag.py`，第六篇运行 `verify_agent.py`，第七篇运行 `verify_mcp.py`，第八篇运行 `verify_multi.py`，第九篇运行 `verify_production.py`。上述脚本均使用临时库。第十篇见[混合架构联调](#hybrid)，第十一篇见[AI Coding 示例](#coding)，第十二篇见[智能对账工作台](#capstone)。可对照 [PyCharm 的 pytest 配置说明](https://www.jetbrains.com/help/pycharm/run-debug-configuration-py-test.html)。

前三篇在 2026 年 12 月 20 日补充了异步数据库、迁移与权限实验，使用 aiosqlite 0.22.1、Alembic 1.20.1 和 PyJWT 2.15.1。原服务继续使用 SQLite 与两组教学身份。进阶服务使用三组客户端，默认用内存替身演示缓存，另有[PostgreSQL 与 Redis 工程实验](#extension)。
