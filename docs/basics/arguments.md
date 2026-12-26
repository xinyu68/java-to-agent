# 函数签名、星号与参数传递

在项目里看到 `search(rows, "api", 3, False)`，前两个值像是在说“从这些记录中找 api”。最后两个值就难猜了。`3` 是第 3 页，还是最多返回 3 条？`False` 关闭了哪个选项？

同一次调用写成 `search(rows, "api", limit=3, match_case=False)`，含义就清楚了。`limit` 限制返回条数，`match_case` 决定是否区分大小写。我们还能让 Python 检查调用方有没有把这两个名字写出来。

## 单独一个星号，要求后面的参数写名字

函数名和括号里的参数约定通常叫作**函数签名**。先看一个只截取文字开头的函数。它的签名里，`text` 是原文，`limit` 是最多取多少个字符。

`def preview(text, *, limit=3):` 中的 `*` 单独占了一个位置。它是一条分界线，后面的 `limit` 如果传入，就必须用[关键字参数](./functions)的形式写出名字。

<<< @/../examples/basics/b08_arguments.py#keyword [basics/b08_arguments.py]

```text
接口设
接口设计
```

| 调用 | Python 怎么处理 |
|---|---|
| `preview("接口设计说明")` | 省略 `limit`，使用默认值 3 |
| `preview("接口设计说明", limit=4)` | 按名字把 4 交给 `limit` |
| `preview(text="接口设计说明", limit=4)` | 两个参数都按名字传，也可以 |
| `preview("接口设计说明", 4)` | 只允许一个位置参数，却给了两个，报 `TypeError` |

`*` 控制**怎样传**，`=3` 决定**能否省略**。如果定义写成 `def preview(text, *, limit):`，`limit` 就是一个必须提供、而且必须写名字的参数。

## 斜杠和星号一起出现 {#binding}

`/` 也可以单独出现在参数之间。它左边的参数只能按位置传。`/` 和 `*` 中间的普通参数，两种传法都支持。把传进来的值一一对应到定义里的名字，这个过程叫作**参数绑定**。

<<< @/../examples/basics/b08_arguments.py#bind [basics/b08_arguments.py]

```text
目录 · 1
草稿-目录 · 2
目录 · 2
```

| 参数 | 所在位置 | 可用写法 |
|---|---|---|
| `title` | `/` 左边 | 第一项直接写 `"目录"` |
| `page` | `/` 和 `*` 之间 | 接着写 `2` 或 `page=2`，也可以省略 |
| `prefix` | `*` 右边 | 写 `prefix="草稿-"` 或省略 |

执行第二次调用时，`"目录"` 对应 `title`，`2` 对应 `page`，`"草稿-"` 对应 `prefix`。这三个值确定以后，Python 才开始执行函数体里的 `return`。

### 为什么函数体里的代码一行都没执行

有些 `TypeError` 在绑定参数时就出现了。沿用上面的 `label`，下面每一行都能从签名里找到原因。

| 调用 | 问题 | 对应的有效调用 |
|---|---|---|
| `label(title="目录")` | `title` 只能按位置传 | `label("目录")` |
| `label("目录", 2, "草稿-")` | 第三个位置没有参数可接收 | `label("目录", 2, prefix="草稿-")` |
| `label("目录", 2, page=3)` | `page` 被赋了两次值 | `label("目录", page=3)` |
| `label("目录", pages=3)` | 参数名多了一个 `s` | `label("目录", page=3)` |

常见的报错里，`multiple values for argument` 表示重复传值，`unexpected keyword argument` 表示出现了不接受的名字。定位这类错误，最有用的是同时看调用行和函数定义。

## 定义里的 *args，把多余的位置参数收起来

有时调用者提供几个标签并不固定。`*` 后面紧跟一个名字，例如 `*others`，表示把剩余的位置参数收进一个**元组**。名字可以自己取，常见的 `*args` 也是这个意思。

<<< @/../examples/basics/b08_arguments.py#many [basics/b08_arguments.py]

```text
DB
()
DB
('Java', 'AI')
```

第一次调用只有一个值，`first` 拿走 `"DB"`，剩下零项，`others` 是空元组。第二次调用有三个值，`first` 仍然只拿第一个，剩下两个进了 `others`。

如果调用写成 `show_tags("DB", ["Java", "AI"])`，后面的列表本身就是一个实参。`others` 会是 `(['Java', 'AI'],)`，里面只有一项。

## 定义里的 **kwargs，把额外的关键字收起来

位置参数只需要保留顺序，关键字参数还得保留名字。`**options` 会把没有被其他形参接走的关键字参数收进一个**字典**，常见的 `**kwargs` 就是这种写法。

<<< @/../examples/basics/b08_arguments.py#options [basics/b08_arguments.py]

```text
目录
{}
目录
{'page': 2, 'draft': True}
```

`title` 有自己的位置，所以不会再出现在 `options` 里。第一次调用没有额外选项，得到空字典。第二次传了 `page=2` 和 `draft=True`，字典里就多了两个键。

如果函数明确只支持这两个选项，把它们直接写进签名更容易发现拼写错误。使用 `**options` 后，拼错的 `pages=2` 也会被收进字典，需要由函数自己决定怎样处理。

## 调用时正好相反，把已有的数据展开

前面的星号都出现在 `def` 那一行。换到调用处，`*values` 会把一组值依次作为位置参数传入，`**options` 会把字典里的键和值作为关键字参数传入。这个动作叫作**展开**。

<<< @/../examples/basics/b08_arguments.py#expand [basics/b08_arguments.py]

```text
接口 3 True
接口 3 True
```

第一次调用把三个值直接写出来。第二次调用先从元组取出 `"接口"` 和 `3`，再从字典得到 `draft=True`，函数接到的内容完全相同。

| 出现在哪里 | 一个星号 | 两个星号 |
|---|---|---|
| 定义中，星号后跟着名字 | `*args` 收成元组 | `**kwargs` 收成字典 |
| 调用中 | `*values` 展开成位置参数 | `**options` 展开成关键字参数 |

调用时 `*` 也可以展开列表。`**` 展开字典时，键必须是字符串。若函数没有接收额外关键字的参数，这些名字还得和允许的参数匹配。来自外部请求的字典，一般先选出允许传入的字段。

### 已有配置和本次选择用了同一个名字

假设 `options` 里已经有 `prefix`。写成 `heading("索引", prefix="发布-", **options)`，同一个形参就收到了两个值。要让本次选择生效，可以先复制字典，在副本里替换这个键，最后只展开一次。

<<< @/../examples/basics/b08_arguments.py#merge [basics/b08_arguments.py]

```text
发布-索引
{'prefix': '草稿-'}
```

这里有两条不同的规则。给字典里已有的键赋值会更新它。调用函数时，同一个参数只能确定一次。原配置保留了“草稿-”，这次标题使用的是副本里的“发布-”。

## 函数也可以作为参数

同一个标题，有时只去掉两端空白，有时还要转成小写。可以把“怎样清理”交给一个函数，再把这个函数交给负责排版的代码。

看下面的 `clean` 和 `clean("  API  ")`。前者代表函数本身，后者会立即调用函数，得到处理好的文字。`transform` 是一个普通参数，这次它接收的是一个可以调用的函数。

<<< @/../examples/basics/b08_arguments.py#callback [basics/b08_arguments.py]

```text
api
标题-api
```

第二次打印经历了三个步骤。

1. `format_title("  API  ", clean)` 把原文交给 `text`，把函数 `clean` 交给 `transform`。
2. 执行到 `transform(text)` 时，才调用 `clean`。它去掉两端空格并转为小写，返回 `"api"`。
3. `format_title` 在前面拼上 `"标题-"`，把 `"标题-api"` 交给外面的 `print`。

如果第二个参数给的是 `clean("  API  ")`，那么 `transform` 接到的就是字符串 `"api"`。接下来把它当函数调用，会报 `TypeError: 'str' object is not callable`。

::: details 读懂项目里的 normalize 签名
`str.strip` 也能当作函数传入。`str.strip("  API  ")` 和 `"  API  ".strip()` 都得到 `"API"`。同理，`str.lower("API")` 得到 `"api"`。写成默认值 `transform=str.strip`，就是在调用方没有指定处理方法时，默认用去空白的方法。

参数多的时候，括号里的每一项可以各写一行。末尾的逗号不增加参数。

<<< @/../examples/basics/b08_arguments.py#normalize [basics/b08_arguments.py]

```text
文档-API
api
导入-api
```

第一行把单元素元组和字典展开，等价于 `normalize("  API  ", prefix="文档-")`。第二行用名字指定清理方法，第三行把同一个方法作为第二个位置参数传入。中间的 `transform` 支持这两种传法。
:::

## 一段搜索代码，先过滤再分页

回到开头。希望搜索 `api` 时保留原始标题，默认忽略大小写，并且可以指定跳过多少条、最多返回多少条。

| 选项 | 省略时 | 含义 |
|---|---|---|
| `offset` | `0` | 从匹配结果中跳过几条 |
| `limit` | `3` | 最多取几条 |
| `match_case` | `False` | 为 `True` 时严格区分大小写 |

代码里还有两个细节。`casefold()` 会把字符串转换成方便忽略大小写比较的形式，这里的 `"API"` 和 `"api"` 都会得到 `"api"`。`raise ValueError("分页范围无效")` 表示主动报告参数值有问题，并结束当前的正常执行。后面的[异常处理](./errors)会讲调用方怎样接住这个错误。

签名放在多行里读法相同，`*` 后面的三个选项都需要按名字传。最后的切片 `[offset : offset + limit]` 从 `offset` 开始，到 `offset + limit` 之前结束。

<<< @/../examples/basics/b08_arguments.py#page [basics/b08_arguments.py]

```text
['API 规范', 'api 指南']
['API 规范']
['api 指南']
['api 指南']
```

最容易混淆的是最后两行，结果相同，过程却不同。

| 调用时的选项 | 匹配之后 | 分页之后 |
|---|---|---|
| 全部省略 | API 规范、api 指南 | 两条都保留 |
| `limit=1` | API 规范、api 指南 | 只取第一条“API 规范” |
| `offset=1, limit=1` | API 规范、api 指南 | 跳过第一条，取“api 指南” |
| `match_case=True` | api 指南 | 只有这一条通过了大小写检查 |

第三次调用如果先在原列表上切 `[1:2]`，得到的只有“数据库”，再搜索就一条也没有了。分页要跳过的是**已经匹配的标题**，所以切片放在循环结束之后。循环里只把 `text` 用于比较，加入结果的是原文 `title`，这样“API 规范”仍然保留大写。

配套工程的 `basics/b08_functions.py` 保留了带类型提示的简版搜索。这里用普通条件判断展开过程，并补上了 `offset`。两版在省略偏移量时都从第一条命中开始取。

如果搜索和导出都要用同一个清理函数，可以把它放在一个文件里，在另一个文件中导入。下一章看[两个 Python 文件怎样一起运行](./modules)。

延伸查阅 · [Python 3.12 特殊参数](https://docs.python.org/zh-cn/3.12/tutorial/controlflow.html#special-parameters) · [解包实参列表](https://docs.python.org/zh-cn/3.12/tutorial/controlflow.html#unpacking-argument-lists) · [函数调用规则](https://docs.python.org/zh-cn/3.12/reference/expressions.html#calls)
