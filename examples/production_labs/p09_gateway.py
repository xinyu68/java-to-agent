"""离线网关。调用者只能选逻辑别名，部署名和上限由服务端控制。"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Route:
    vendor: str
    deployment: str
    output_limit: int


ROUTES = {
    ("shop-a", "summary"): Route("east", "text-v2", 400),
    ("shop-b", "summary"): Route("west", "text-v1", 200),
}


def generate(route, question, cap):
    # 只模拟网关与供应商之间的交互，不向外部服务发送问题。
    return f"{route.vendor}/{route.deployment} 收到 {question}，上限 {cap}"


def gateway(tenant, alias, question, cap, send=generate):
    route = ROUTES.get((tenant, alias))
    if route is None:
        raise PermissionError("该租户无此路由")
    if type(cap) is not int or not 1 <= cap <= route.output_limit:
        raise ValueError("超出输出限额")
    return send(route, question, cap)


if __name__ == "__main__":
    # 实际服务的 tenant 来自已验证的会话。
    for shop, model, limit in [("shop-a", "summary", 300), ("shop-b", "summary", 300),
                               ("shop-b", "summary", 150), ("shop-b", "text-v2", 150)]:
        try:
            print(gateway(shop, model, "整理调查证据", limit))
        except (PermissionError, ValueError) as exc:
            print(exc)
