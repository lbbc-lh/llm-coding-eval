from __future__ import annotations

from llm_eval.benchmarks.base import BenchmarkPlugin
from llm_eval.benchmarks.plugins import EvalPlusBenchmark, HumanEvalBenchmark, MBPPBenchmark, SweBenchBenchmark


class BenchmarkRegistry:
    def __init__(self) -> None:
        self._plugins: dict[str, BenchmarkPlugin] = {}

    def register(self, plugin: BenchmarkPlugin) -> None:
        self._plugins[plugin.metadata.name] = plugin

    def get(self, name: str) -> BenchmarkPlugin:
        if name not in self._plugins:
            supported = ", ".join(sorted(self._plugins))
            raise ValueError(f"Unsupported benchmark '{name}'. Supported: {supported}")
        return self._plugins[name]

    def names(self) -> list[str]:
        return sorted(self._plugins)


def get_default_registry() -> BenchmarkRegistry:
    registry = BenchmarkRegistry()
    registry.register(HumanEvalBenchmark())
    registry.register(MBPPBenchmark())
    registry.register(EvalPlusBenchmark())
    registry.register(SweBenchBenchmark())
    return registry

