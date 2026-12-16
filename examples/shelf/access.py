from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer = HTTPBearer(auto_error=False, description="本地实验请填 demo-a 或 demo-b")
# 固定样本仅用于在本机重现不同用户的访问边界。
demo_users = {"demo-a": "alice", "demo-b": "bob"}


def current_user(auth: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> str:
    user = demo_users.get(auth.credentials) if auth else None
    if not user:
        raise HTTPException(401, "需要有效的教学令牌", headers={"WWW-Authenticate": "Bearer"})
    return user
