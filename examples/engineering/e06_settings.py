from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SHELF_",
        env_file=Path(__file__).with_name(".env"),
        env_file_encoding="utf-8",
    )
    batch_size: int = Field(default=4, ge=1, le=32)
    timeout: float = Field(default=3.0, gt=0)
    token: SecretStr | None = None


settings = Settings()
print(settings.batch_size, settings.timeout, settings.token is not None)
