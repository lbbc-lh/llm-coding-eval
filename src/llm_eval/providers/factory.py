from __future__ import annotations

from llm_eval.config import ModelSpec, ProviderConfig
from llm_eval.generation import EchoLocalModelAdapter, OpenAICompatibleAdapter


class ProviderFactory:
    def create(self, config: ProviderConfig):
        if config.provider == "local":
            return EchoLocalModelAdapter()
        if config.provider in {"openai", "vllm", "openai_compatible"}:
            return OpenAICompatibleAdapter.from_provider_config(config)
        raise ValueError(f"Unsupported provider: {config.provider}")

    def create_for_model(self, model_spec: ModelSpec):
        return self.create(model_spec.to_provider_config())
