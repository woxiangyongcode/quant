from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    qwen_asr_model: str = "Qwen/Qwen3-ASR-1.7B"
    minicpm_model: str = "openbmb/MiniCPM5-0.5B"
    hf_token: str | None = None
    device: str = "auto"
    torch_dtype: str = "bfloat16"
    data_dir: Path = Path("data/meetings")
    max_upload_mb: int = 500


@lru_cache
def get_settings() -> Settings:
    return Settings()