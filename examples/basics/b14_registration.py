from functools import wraps

routes = {}


def get(path):
    def register(func):
        routes[path] = func
        return func

    return register


def audit(func):
    @wraps(func)
    def wrapped():
        print("进入")
        try:
            return func()
        finally:
            print("退出")

    return wrapped


@audit
@get("/draft")
def draft():
    return 1


if __name__ == "__main__":
    print(routes["/draft"] is draft)
    print(draft())
    print(routes["/draft"]())
