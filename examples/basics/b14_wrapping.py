# region key
titles = ["部署", "API 文档", "问"]
print(sorted(titles, key=len))
print(titles)
# endregion key


# region lambda
def page_count(row):
    return row["pages"]


rows = [
    {"title": "部署", "pages": 5},
    {"title": "索引", "pages": 2},
    {"title": "复习", "pages": 2},
]
a = sorted(rows, key=page_count)
b = sorted(rows, key=lambda row: row["pages"])
print([row["title"] for row in b])
print(a == b)
# endregion lambda


# region nested
def display(title):
    def clean(text):
        return text.strip()

    return "《" + clean(title) + "》"


print(display(" 目录 "))
# endregion nested


# region return_function
def make_cleaner():
    def clean(text):
        return text.strip()

    return clean


cleaner = make_cleaner()
print(cleaner(" 目录 "))
print(cleaner(" 索引 "))
# endregion return_function


# region closure
def make_label(prefix):
    def label(title):
        return prefix + title.strip()

    return label


draft = make_label("草稿-")
final = make_label("发布-")
print(draft(" 目录 "))
print(final(" 目录 "))
print(draft("索引"))
# endregion closure


# region counter
def make_counter():
    count = 0

    def next_number():
        nonlocal count
        count = count + 1
        return count

    return next_number


a = make_counter()
b = make_counter()
print(a())
print(a())
print(b())
# endregion counter


# region captured
def build_labels():
    labels = []
    for prefix in ["草稿-", "发布-"]:

        def label(title):
            return prefix + title

        labels.append(label)
    return labels


first, second = build_labels()
print(first("目录"))
print(second("目录"))
# endregion captured


# region wrap
def trace(func):
    def wrapper(word):
        print("开始")
        result = func(word)
        print("结束")
        return result

    return wrapper


def clean(word):
    return word.strip()


logged = trace(clean)
print(logged(" API "))
# endregion wrap


# region at
def trace(func):
    print("注册", func.__name__)

    def wrapper(word):
        print("开始", word)
        result = func(word)
        print("结束")
        return result

    return wrapper


@trace
def clean(word):
    return word.strip()


print("准备查询")
print(clean("API"))
print(clean.__name__)
# endregion at


# region wrapped
def trace(func):
    from functools import wraps

    @wraps(func)
    def wrapper(*args, **kwargs):
        print("进入", func.__name__)
        return func(*args, **kwargs)

    return wrapper


@trace
def page(title, *, limit=2):
    return title[:limit]


print(page.__name__)
print(page("接口设计", limit=3))
print(page.__wrapped__("接口设计"))
# endregion wrapped


# region timed
records = []


def timed(label):
    from functools import wraps
    from time import perf_counter

    def decorate(func):
        @wraps(func)
        def wrapped(*args, **kwargs):
            start = perf_counter()
            try:
                return func(*args, **kwargs)
            finally:
                elapsed = perf_counter() - start
                records.append((label, elapsed))

        return wrapped

    return decorate


@timed("检索")
def find(keyword):
    titles = ["接口规范", "接口测试", "部署"]
    return [t for t in titles if keyword in t]


print(find("部署"))
try:
    print(find(None))
    print("查询结束")
except TypeError:
    print("调用方收到了 TypeError")
print(len(records))
print([name for name, seconds in records])
# endregion timed


# region registered
routes = {}


def get(path):
    def register(func):
        routes[path] = func
        return func

    return register


def audit(func):
    from functools import wraps

    @wraps(func)
    def wrapped():
        print("进入")
        try:
            return func()
        finally:
            print("退出")

    return wrapped


@get("/draft")
@audit
def draft():
    return 1


@get("/withdrawn")
@audit
def withdrawn():
    raise ValueError("已撤回")


print(routes["/draft"] is draft)
print(draft())
print(routes["/draft"]())
try:
    routes["/withdrawn"]()
except ValueError as error:
    print(error)
# endregion registered
