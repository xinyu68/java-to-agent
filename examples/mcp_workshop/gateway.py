"""第七篇授权实验。只接受合成凭据，运行在临时回环地址。"""
from collections import Counter

from mcp import Client
from mcp.client.caching import CacheConfig
from mcp.client.oauth import BearerAuth
from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.caching import CacheHint
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.subscriptions import InMemorySubscriptionBus, ToolsListChanged
from pydantic import ValidationError

from agent.domain import execute
from agent.domain import query_order as kind_for
from mcp_workshop.server import Order

VERSION = "2026-07-28"
BASIC = "orders:read"
DETAIL = "delivery:read"
ISSUER = "https://issuer.invalid"
# 教学目录，不接受外部 URL 或真实密钥。
USERS = {
    "alice": ("lab-a", [BASIC, DETAIL]),
    "bob": ("lab-b", [BASIC]),
    "visitor": ("lab-guest", []),
}


class LabVerifier:
    def __init__(self, endpoint, catalog):
        self.endpoint = endpoint
        self.catalog = catalog

    # region verify
    async def verify_token(self, token):
        for subject, (expected, _) in USERS.items():
            if token == expected:
                return AccessToken(token=token, client_id="reader", subject=subject,
                                   scopes=sorted(self.catalog.grants[subject]), resource=self.endpoint)
        if token == "lab-other":
            return AccessToken(token=token, client_id="reader", subject="alice",
                               scopes=[BASIC], resource=self.endpoint + "/other")
        return None
    # endregion verify


class Catalog:
    def __init__(self):
        self.bus = InMemorySubscriptionBus()
        self.delivery_online = True
        self.fetches = Counter()
        self.reads = Counter()
        self.grants = {user: set(scopes) for user, (_, scopes) in USERS.items()}

    # region revoke
    def revoke_delivery(self, subject):
        # 只更新该主体的教学授权。刻意不推送通知，以验证旧缓存无法放行。
        self.grants[subject].discard(DETAIL)
    # endregion revoke

    # region release
    async def change(self, enabled):
        if self.delivery_online != enabled:
            self.delivery_online = enabled
            await self.bus.publish(ToolsListChanged())
    # endregion release

    def app(self, base):
        # region auth
        target = base + "/mcp"
        settings = AuthSettings(
            issuer_url=ISSUER, resource_server_url=target,
            required_scopes=[BASIC], validate_token_resource=True,
        )
        server = ScopedServer(
            "catalog", auth=settings, token_verifier=LabVerifier(target, self),
            cache_hints={"tools/list": CacheHint(ttl_ms=60_000, scope="private")},
            subscriptions=self.bus, log_level="ERROR",
        )
        # endregion auth
        server.catalog = self

        def read(order_id, action):
            token = get_access_token()
            if not token or kind_for(token.subject, order_id) == "not_found":
                raise ToolError("无可见记录")
            self.reads[token.subject] += 1
            return {"order_id": order_id, "status": execute(token.subject, order_id, action)}

        @server.tool()
        def query_order(order_id: str) -> dict[str, str]:
            """只读当前用户有权查看的订单类型。"""
            return read(order_id, "query_order")

        @server.tool()
        def query_delivery(order_id: str) -> dict[str, str]:
            """只读当前用户有权查看的发放状态。"""
            return read(order_id, "query_delivery")

        return server.streamable_http_app(stateless_http=True)


# region policy
class ScopedServer(MCPServer):
    catalog: Catalog

    def allowed(self):
        token = get_access_token()
        if not token or BASIC not in token.scopes:
            return set()
        names = {"query_order"}
        if self.catalog.delivery_online and DETAIL in token.scopes:
            names.add("query_delivery")
        return names

    async def list_tools(self):
        self.catalog.fetches[get_access_token().subject] += 1
        tools = [t for t in await super().list_tools() if t.name in self.allowed()]
        for item in tools:
            item.input_schema = Order.model_json_schema()
        return tools

    async def call_tool(self, name, arguments, context=None):
        if name not in self.allowed():
            raise ToolError("功能不可用")
        try:
            order = Order.model_validate(arguments)
        except ValidationError as exc:
            raise ToolError("订单参数不符合约定") from exc
        return await super().call_tool(name, order.model_dump(), context)
# endregion policy


# region client
def reader(base, user, store, *, catalog=None):
    token, scopes = USERS[user]
    if catalog is not None:
        scopes = catalog.grants[user]
    # 根据实验预先绑定的身份构造，不从模型输入接收。
    partition = f"lab:reader:{user}:{','.join(sorted(scopes))}:policy-1"
    return Client(base + "/mcp", auth=BearerAuth(token), mode=VERSION,
                  cache=CacheConfig(store=store, partition=partition),
                  read_timeout_seconds=8)
# endregion client
