# 定义函数、参数与返回值

上一章有两段很相似的代码。一段处理一份文档，另一段在循环里处理八份。它们都要拆出标题和正文。如果标题规则变了，两段代码就要一起改。能不能把处理过程写在一个地方，让不同的代码都来用它？

前面用过 `len("目录")`。我们交给 `len` 一段文字，它就把长度 `2` 交回来。现在从一个比 `len` 更简单的例子开始，看看自己的函数是怎么运行的。

## 定义一次，什么时候执行

**函数**是一段有名字、可以被调用的代码。`def` 表示定义函数，后面是自己取的名字。`show_notice` 后面的空括号表示这次不需要传入数据。冒号下面缩进的部分叫作**函数体**。

<<< @/../examples/basics/b08_calls.py#start [basics/b08_calls.py]

```text
开始
正在读取目录
结束
```

虽然“正在读取目录”出现在源代码的第一条 `print` 里，它却是第二行输出。按实际执行顺序看就很清楚了。

| 读到的代码 | 发生的事 |
|---|---|
| `def show_notice():` | 创建函数，把它记在 `show_notice` 这个名字下，暂时不执行函数体 |
| `print("开始")` | 这行已经没有缩进，属于函数外面的代码，打印“开始” |
| `show_notice()` | 调用刚才定义的函数，进入缩进部分，打印“正在读取目录” |
| `print("结束")` | 函数执行完毕，回到调用处的下一行，打印“结束” |

这里两处圆括号长得一样。带 `def` 的那一行在说明这个函数怎么用。单独写 `show_notice()` 才会调用它。只写名字 `show_notice` 可以拿到函数本身，后面会看到这个区别有什么用。

## 把不同的标题交给同一个函数

目录里每个标题都要加书名号。书名号总是一样的，里面的文字每次都可能变。把会变化的部分放进定义时的括号，给它取名 `title`。

<<< @/../examples/basics/b08_calls.py#pass_title [basics/b08_calls.py]

```text
《接口设计》
《部署手册》
```

定义里的 `title` 叫作**形参**，相当于接收输入的名字。调用时实际传进去的 `"接口设计"` 叫作**实参**。平常说“给函数传一个参数”指的就是这件事。

第一次调用时，函数体里的 `title` 指向 `"接口设计"`。第二次调用时，`title` 指向 `"部署手册"`。两次执行的是同一行 `print`，使用的输入不同。

## return 把结果交给谁

有时还要用清理后的标题计算长度。函数可以用 `return` 把处理结果交回调用它的地方，外面的代码再决定如何使用。

<<< @/../examples/basics/b08_calls.py#returned [basics/b08_calls.py]

```text
部署手册
4
```

读 `title = clean_title("  部署手册  ")` 时，先看等号右边。`raw` 收到带空格的文字，`raw.strip()` 得到 `"部署手册"`，`return` 把它交回来。这次调用完成以后，赋值的效果就和 `title = "部署手册"` 一样。

### 明明已经打印出了标题，为什么还多出一个 None

下面把同样的清理结果直接交给了 `print`。外面仍然用一个变量接住函数的返回值。

<<< @/../examples/basics/b08_calls.py#printed [basics/b08_calls.py]

```text
部署手册
None
```

第一行来自函数里面的 `print`。第二行来自函数外面的 `print(result)`。函数运行到末尾也没有执行带值的 `return`，所以这次调用的结果是 `None`。

| 函数体最后做的事 | 执行时屏幕上能看到什么 | 调用方接到什么 |
|---|---|---|
| `return raw.strip()` | 没有输出 | 清理后的字符串 |
| `print(raw.strip())`，然后结束 | 清理后的标题 | `None` |
| 单独写 `return` | 没有输出 | `None` |

前面遇到的 `list.append` 也可以这样理解。它把元素加进原列表，调用的返回值是 `None`。

## 从一个标题看参数和返回值 {#title-of}

网页和导出文件都要用标题。如果内容只有空格，就统一显示“未命名”。这里需要知道 `return` 的另一个作用，**它会立即结束本次函数调用**。

<<< @/../examples/basics/b08_title.py [basics/b08_title.py]

```text
部署手册
未命名
```

| `raw` 收到的值 | `title = raw.strip()` | `if not title` | 从哪一行返回 |
|---|---|---|---|
| `"  部署手册  "` | `"部署手册"` | 不成立 | 最后的 `return title` |
| `"   "` | `""` | 成立 | 缩进更深的 `return "未命名"` |

第二次调用里，返回“未命名”后就回到了外层的 `print`。函数末尾的 `return title` 没有机会再执行，所以也不会把结果换回空字符串。

::: details 同一段标题处理用 Java 怎么写？
```java [Java 8 类中的方法]
static String titleOf(String raw) {
    String title = raw.trim();
    if (title.isEmpty()) {
        return "未命名";
    }
    return title;
}
```

两种写法对这里的普通空格处理一致。Java 的 `trim()` 和 Python 的 `strip()` 对部分 Unicode 空白的处理有差异。

Java 用 `String` 声明输入和返回值的类型。Python 也可以写类型提示，参数名后面的 `: str` 表示期望接收字符串，括号后面的 `-> str` 表示期望返回字符串。原示例的写法 `def title_of(raw: str) -> str:` 就是这个意思。类型提示本身不会把数字自动转成字符串，详见[类型注解](./typing)。
:::

## 函数里面改了值，外面会跟着变吗

函数每次执行都有自己的一组名字。参数和函数里面新赋值的名字，通常都只在这次调用里使用，叫作**局部变量**。下面函数里面和外面都用了 `page` 这个名字。

<<< @/../examples/basics/b08_calls.py#local [basics/b08_calls.py]

```text
2
3
```

进入函数时，里面的 `page` 也拿到了整数 `2`。`page = page + 1` 计算出 `3`，只让里面的名字指向这个新值。外面的 `page` 仍然是 `2`，`following` 接住了返回的 `3`。

再看一个列表。这次在函数里调用 `append`，直接把元素加进传来的列表。

<<< @/../examples/basics/b08_calls.py#modify [basics/b08_calls.py]

```text
['教程', '已读']
```

外面的 `tags` 和里面的 `labels` 指向**同一份列表**。函数结束后，`labels` 这个局部名字用完了，但 `tags` 仍能看到那份列表新增的内容。这和[列表的共享与拷贝](./lists)是同一个道理。

区分两种操作就够了。`page = ...` 让局部名字指向另一个值，`labels.append(...)` 改动了两个名字共同指向的对象。

## 标题和正文怎么一起返回

回到开头的文档。这次先假定格式已经合格，只处理拆分和清理。`return title.strip(), body.strip()` 中间的逗号把两个值组成一个[元组](./tuples)。函数返回的是这一个元组。

<<< @/../examples/basics/b08_calls.py#pair [basics/b08_calls.py]

```text
('目录', '正文')
目录
正文
```

第一行打印了整个结果。后面用 `title, body = doc` 把它按位置拆开。也可以一步写成 `title, body = split_doc("# 目录\n 正文 ")`。

### 如果原文可能不合格

[上一章的规则](./collections#rule)要求标题行从井号和空格开始，标题和正文都要有内容。遇到不合格的输入，函数可以提前返回 `None`。下面这个版本也给出了调用方如何处理这两种结果。

```python
def parse_rule(text):
    parts = text.partition("\n")
    heading, separator, body = parts
    if not heading.startswith("# "):
        return None
    title = heading[2:].strip()
    body = body.strip()
    if not title or not body:
        return None
    return title, body


texts = ["说明\n正文", "# 说明\n正文"]
for text in texts:
    result = parse_rule(text)
    if result is None:
        print("文档格式不完整")
        continue
    title, body = result
    print(title, body)
```

```text
文档格式不完整
说明 正文
```

第一份文档缺少标题标记，`return None` 只结束这次函数调用。外面的循环还在，`continue` 让它继续读下一份。第二份拿到元组，才执行解包。直接把 `None` 拆给两个变量会引发 `TypeError`。

## 位置参数、关键字参数和默认值

给标题加上页码。通常从第 1 页开始，偶尔也要指定第 3 页。在定义里写 `page=1`，就为 `page` 指定了**默认值**。调用时省略它，函数会使用 1。

<<< @/../examples/basics/b08_calls.py#named [basics/b08_calls.py]

```text
《接口》第 1 页
《接口》第 3 页
《接口》第 3 页
《接口》第 3 页
```

| 调用方式 | Python 怎样找到对应的参数 |
|---|---|
| `page_label("接口")` | 第一个值交给 `title`，`page` 用默认值 |
| `page_label("接口", 3)` | 两个值按位置依次交给 `title`、`page` |
| `page_label("接口", page=3)` | 第一个值按位置，第二个值按名字 |
| `page_label(page=3, title="接口")` | 都写明了名字，顺序可以调整 |

调用时写出 `page=3` 叫作传**关键字参数**。定义里的 `page=1` 表示“没传时用什么”，调用里的 `page=3` 表示“这次传什么”。显式传入 `page=None` 也算传了值，这个例子就会显示“第 None 页”。

<a id="为什么第二次调用带上了上次的标签"></a>

## 为什么第二次调用带上了上次的标签 {#mutable-default}

如果默认值换成空列表，情况会变得有点意外。下面两次调用都只传了一个标签。

```python
def add_tag(tag, tags=[]):
    tags.append(tag)
    return tags


print(add_tag("Java"))
print(add_tag("Python"))
print(add_tag("API", []))
```

```text
['Java']
['Java', 'Python']
['API']
```

默认值会在执行到 `def` 时计算一次。这个函数只定义了一次，所以默认的 `[]` 也只创建了一次。

| 调用 | 实际用到的列表 | 追加后的内容 |
|---|---|---|
| 第一次 | 默认列表，原来为空 | `['Java']` |
| 第二次 | 仍是默认列表，已有 `'Java'` | `['Java', 'Python']` |
| 第三次 | 调用时明确提供了一个新的空列表 | `['API']` |

如果每次都需要独立的结果，可以用 `None` 表示没有提供标签，在函数里面创建列表。调用方给了一个列表时，先用 `copy()` 复制它，再往副本里添加标签。

<<< @/../examples/basics/b08_calls.py#isolated [basics/b08_calls.py]

```text
['Java']
['Python']
['后端', 'API']
['后端']
```

前两次调用各自创建了空列表。第三次有一个原始列表，结果里新增了“API”，原始列表里仍然只有“后端”。这里列表里装的是字符串，浅拷贝已经够用。

<a id="读懂星号和默认值"></a>
<a id="先绑定参数-再进入函数体"></a>

函数参数多了，`search(rows, "api", 3, False)` 里的 `3` 和 `False` 各自表示什么就不容易看出来。下一章会讲[怎样让某些参数必须写名字](./arguments)，以及 `*args` 和 `**kwargs` 在哪里用。

延伸查阅 · [Python 3.12 定义函数](https://docs.python.org/zh-cn/3.12/tutorial/controlflow.html#defining-functions) · [默认参数值](https://docs.python.org/zh-cn/3.12/tutorial/controlflow.html#default-argument-values) · [作用域和命名空间](https://docs.python.org/zh-cn/3.12/tutorial/classes.html#python-scopes-and-namespaces)
