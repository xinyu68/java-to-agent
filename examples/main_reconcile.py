"""在 PyCharm 运行，再打开 http://127.0.0.1:8022/ 。"""

import os
from pathlib import Path

import uvicorn

from reconcile.app import create_app

if __name__ == "__main__":
    folder = Path(__file__).parent / "data"
    app = create_app(
        folder / "reconcile.sqlite3",
        java_url=os.getenv("RECON_JAVA_URL", ""),
        use_mcp=os.getenv("RECON_MCP") == "1",
        live=os.getenv("RECON_LIVE") == "1",
    )
    uvicorn.run(app, host=os.getenv("RECON_HOST", "127.0.0.1"), port=8022)
