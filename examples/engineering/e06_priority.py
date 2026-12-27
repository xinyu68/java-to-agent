from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SHELF_", env_file_encoding="utf-8")
    batch_size: int = Field(default=4, ge=1, le=32)
    timeout: float = Field(default=3.0, gt=0)


def show(label: str, config: Settings) -> None:
    print(label, config.batch_size, config.timeout)


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        root = Path(folder)
        file = root / ".env.test"
        file.write_text("SHELF_BATCH_SIZE=6\nSHELF_TIMEOUT=2.5\n", encoding="utf-8")
        secrets = root / "secrets"
        secrets.mkdir()
        (secrets / "SHELF_BATCH_SIZE").write_text("10", encoding="utf-8")

        with patch("os.environ", {}) as env:
            show("默认", Settings())
            show("目录", Settings(_secrets_dir=secrets))
            show("文件", Settings(_secrets_dir=secrets, _env_file=file))

            env["SHELF_BATCH_SIZE"] = "8"
            show("环境", Settings(_secrets_dir=secrets, _env_file=file))
            show("参数", Settings(batch_size=12, _secrets_dir=secrets, _env_file=file))
            show("关闭文件", Settings(_secrets_dir=secrets, _env_file=None))

            env["SHELF_BATCH_SIZE"] = "64"
            try:
                Settings(_env_file=file)
            except ValidationError as exc:
                issue = exc.errors()[0]
                print(issue["loc"], issue["type"])
