"""课堂令牌只用于回环实验。没有登录流程，不接受真实凭据。"""
import asyncio

import httpx
from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings

if __package__:
    from .mid_local import local_http
else:
    from mid_local import local_http


def make_app(base):
    audience = base + "/mcp"

    class DemoVerifier:
        async def verify_token(self, token):
            if token not in {"visitor", "alice", "bob"}:
                return None
            scopes = [] if token == "visitor" else ["delivery:read"]
            return AccessToken(token=token, client_id="reader", scopes=scopes,
                               subject=token, resource=audience)

    settings = AuthSettings(
        issuer_url="https://issuer.invalid", resource_server_url=audience,
        required_scopes=["delivery:read"], validate_token_resource=True,
    )
    server = MCPServer("protected", auth=settings, token_verifier=DemoVerifier(),
                       log_level="WARNING")

    @server.tool()
    def query_delivery(order_id: str) -> dict[str, str]:
        """本例只有 Alice 能查 A17。"""
        identity = get_access_token()
        if not identity or (identity.subject, order_id) != ("alice", "A17"):
            return {"status": "not_found"}
        return {"order_id": order_id, "status": "empty"}

    return server.streamable_http_app(stateless_http=True, json_response=True)


async def main():
    version = "2026-07-28"
    headers = {"Accept": "application/json, text/event-stream",
               "MCP-Protocol-Version": version,
               "Mcp-Method": "tools/call", "Mcp-Name": "query_delivery"}
    params = {"name": "query_delivery", "arguments": {"order_id": "A17"},
              "_meta": {"io.modelcontextprotocol/protocolVersion": version,
                        "io.modelcontextprotocol/clientCapabilities": {},
                        "io.modelcontextprotocol/clientInfo": {"name": "lab", "version": "1"}}}
    async with local_http(make_app) as base:
        async with httpx.AsyncClient(base_url=base, headers=headers, trust_env=False) as http:
            for i, user in enumerate(("", "visitor", "bob", "alice"), 1):
                body = {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": params}
                auth = {"Authorization": f"Bearer {user}"} if user else {}
                r = await http.post("/mcp", json=body, headers=auth)
                status = r.json()["result"]["structuredContent"]["status"] if r.is_success else "-"
                print(i, r.status_code, status)


if __name__ == "__main__":
    asyncio.run(main())
