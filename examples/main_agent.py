from pathlib import Path

import uvicorn

from agent.api import make_app

directory = Path(__file__).parent / "data"
directory.mkdir(exist_ok=True)
app = make_app(directory / "agent.sqlite3")

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
