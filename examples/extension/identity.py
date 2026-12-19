"""本机模拟两个系统间的委托。公开的演示口令不能保护真实数据。"""

import secrets
from dataclasses import dataclass
from time import time
from typing import Annotated

import jwt
from fastapi import APIRouter, Depends, Form, HTTPException, Request, Security
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials, OAuth2, SecurityScopes
from fastapi.security.utils import get_authorization_scheme_param

router = APIRouter()
issuer, audience = "local-teaching-issuer", "document-service"
basic = HTTPBasic(auto_error=False)
oauth = OAuth2(
    flows={
        "clientCredentials": {
            "tokenUrl": "/token",
            "scopes": {"read": "查看本租户资料", "write": "导入本租户资料"},
        }
    },
    auto_error=False,
)


@dataclass(frozen=True)
class Client:
    tenant: str
    role: str


clients = {
    "blue-editor": Client("blue", "editor"),
    "blue-reader": Client("blue", "reader"),
    "green-reader": Client("green", "reader"),
}
permissions = {"editor": {"read", "write"}, "reader": {"read"}}


@router.post("/token")
async def token(
    request: Request,
    grant_type: Annotated[str, Form()],
    credentials: Annotated[HTTPBasicCredentials | None, Depends(basic)],
    scope: Annotated[str, Form()] = "",
):
    if (
        not credentials
        or credentials.username not in clients
        or not secrets.compare_digest(credentials.password, "demo-only")
    ):
        return JSONResponse({"error": "invalid_client"}, 401, {"WWW-Authenticate": "Basic"})
    if grant_type != "client_credentials":
        return JSONResponse({"error": "unsupported_grant_type"}, 400)
    subject = credentials.username
    allowed = permissions[clients[subject].role]
    granted = set(scope.split()) if scope else allowed
    if not granted or not granted <= allowed:
        return JSONResponse({"error": "invalid_scope"}, 400)

    now = int(time())
    claims = {
        "iss": issuer,
        "aud": audience,
        "sub": subject,
        "iat": now,
        "exp": now + 300,
        "scope": " ".join(sorted(granted)),
    }
    encoded = jwt.encode(claims, request.app.state.key, algorithm="HS256")
    return JSONResponse(
        {
            "access_token": encoded,
            "token_type": "Bearer",
            "expires_in": 300,
            "scope": claims["scope"],
        },
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )


async def authorize(
    request: Request,
    required: SecurityScopes,
    authorization: Annotated[str | None, Security(oauth)],
) -> Client:
    scheme, raw = get_authorization_scheme_param(authorization)
    invalid = HTTPException(401, "需要有效访问令牌", headers={"WWW-Authenticate": "Bearer"})
    if scheme.lower() != "bearer" or not raw:
        raise invalid
    try:
        claims = jwt.decode(
            raw,
            request.app.state.key,
            algorithms=["HS256"],
            audience=audience,
            issuer=issuer,
            options={"require": ["exp", "iat", "sub", "iss", "aud", "scope"]},
        )
    except jwt.InvalidTokenError as exc:
        raise invalid from exc
    client = clients.get(claims["sub"])
    if not client or not isinstance(claims["scope"], str):
        raise invalid
    effective = permissions[client.role].intersection(claims["scope"].split())
    if not set(required.scopes) <= effective:
        raise HTTPException(403, "当前角色或令牌范围不允许此操作")
    return client
