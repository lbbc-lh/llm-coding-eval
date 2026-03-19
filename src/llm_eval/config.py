from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class ProviderConfig:
    provider: str = "local"
    base_url: str | None = None
    api_key_env: str = "OPENAI_API_KEY"
    timeout_seconds: int = 120
    max_retries: int = 3
    headers: dict[str, str] = field(default_factory=dict)

    @property
    def api_key(self) -> str | None:
        return os.environ.get(self.api_key_env)


@dataclass(slots=True)
class ModelSpec:
    model_id: str
    provider: str
    model_name: str
    base_url: str | None = None
    api_key_env: str = "OPENAI_API_KEY"
    extra_headers: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ModelSpec":
        model_id = payload.get("model_id") or payload.get("id") or payload["model_name"]
        return cls(
            model_id=model_id,
            provider=payload["provider"],
            model_name=payload["model_name"],
            base_url=payload.get("base_url"),
            api_key_env=payload.get("api_key_env", "OPENAI_API_KEY"),
            extra_headers=dict(payload.get("extra_headers", {})),
        )

    def to_provider_config(self) -> ProviderConfig:
        return ProviderConfig(
            provider=self.provider,
            base_url=self.base_url,
            api_key_env=self.api_key_env,
            headers=dict(self.extra_headers),
        )


@dataclass(slots=True)
class AppConfig:
    log_level: str = "INFO"
    cache_dir: str = ".cache"
    database_path: str = "results/eval.sqlite"
