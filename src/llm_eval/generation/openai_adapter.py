from __future__ import annotations

import json
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from llm_eval.config import ProviderConfig
from llm_eval.generation.base import GenerationConfig, GenerationRequest, GenerationSample, ModelAdapter
from llm_eval.generation.postprocess import extract_code


@dataclass(slots=True)
class HttpGenerationClient:
    base_url: str
    api_key: str | None
    timeout_seconds: int = 120
    max_retries: int = 3
    headers: dict[str, str] | None = None

    def generate(self, *, model: str, prompt: str, temperature: float, top_p: float, max_tokens: int, extra: dict[str, Any]) -> dict[str, Any]:
        url = self.base_url.rstrip("/") + "/chat/completions"
        allowed_extra = {
            key: value
            for key, value in extra.items()
            if key in {"stop", "frequency_penalty", "presence_penalty", "seed", "response_format"}
        }
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "top_p": top_p,
            "max_tokens": max_tokens,
            "n": 1,
        }
        payload.update(allowed_extra)
        body = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if self.headers:
            headers.update(self.headers)

        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            req = urllib.request.Request(url, data=body, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_seconds) as response:
                    return json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace")
                last_error = RuntimeError(f"HTTP {exc.code}: {detail}")
            except urllib.error.URLError:
                try:
                    return self._generate_with_curl(url, body, headers)
                except subprocess.CalledProcessError as exc:
                    detail = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
                    last_error = RuntimeError(f"Curl network error: {detail.strip()}")
            if attempt < self.max_retries:
                time.sleep(min(2 ** (attempt - 1), 8))
        assert last_error is not None
        raise last_error

    def _generate_with_curl(self, url: str, body: bytes, headers: dict[str, str]) -> dict[str, Any]:
        command = ["curl", "--fail", "--location", "--silent", "--show-error", url]
        for key, value in headers.items():
            command.extend(["-H", f"{key}: {value}"])
        command.extend(["-d", body.decode("utf-8")])
        proc = subprocess.run(command, capture_output=True, check=True)
        return json.loads(proc.stdout.decode("utf-8"))


class OpenAICompatibleAdapter(ModelAdapter):
    """OpenAI-compatible HTTP adapter for OpenAI and vLLM endpoints."""

    def __init__(self, client: HttpGenerationClient) -> None:
        self._client = client

    @classmethod
    def from_provider_config(cls, config: ProviderConfig) -> "OpenAICompatibleAdapter":
        default_base_url = "https://api.openai.com/v1"
        base_url = config.base_url or default_base_url
        return cls(
            HttpGenerationClient(
                base_url=base_url,
                api_key=config.api_key,
                timeout_seconds=config.timeout_seconds,
                max_retries=config.max_retries,
                headers=config.headers,
            )
        )

    def generate_batch(
        self,
        requests: list[GenerationRequest],
        config: GenerationConfig,
    ) -> list[list[GenerationSample]]:
        outputs: list[list[GenerationSample]] = []
        for request in requests:
            task_samples: list[GenerationSample] = []
            for sample_index in range(config.num_samples):
                response = self._client.generate(
                    model=config.model_name,
                    prompt=request.prompt,
                    temperature=config.temperature,
                    top_p=config.top_p,
                    max_tokens=config.max_tokens,
                    extra=config.extra,
                )
                text = self._extract_text(response)
                task_samples.append(
                    GenerationSample(
                        task_id=request.task.task_id,
                        model_name=config.model_name,
                        sample_index=sample_index,
                        code=extract_code(text),
                        raw_response={"id": response.get("id")},
                    )
                )
            outputs.append(task_samples)
        return outputs

    def _extract_text(self, response: dict[str, Any]) -> str:
        choices = response.get("choices", [])
        if not choices:
            return ""
        message = choices[0].get("message", {})
        content = message.get("content", "")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return "".join(
                item.get("text", "")
                for item in content
                if isinstance(item, dict)
            )
        return str(content)
