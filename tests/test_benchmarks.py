from llm_eval.benchmarks import get_default_registry


def test_default_registry_contains_core_benchmarks() -> None:
    registry = get_default_registry()
    assert {"humaneval", "mbpp", "evalplus", "swebench"}.issubset(set(registry.names()))


def test_humaneval_benchmark_has_default_dataset() -> None:
    benchmark = get_default_registry().get("humaneval")
    assert benchmark.metadata.default_dataset_path == "datasets/samples/humaneval_style.jsonl"
    assert benchmark.metadata.runtime_image == "python:3.10-slim"


def test_evalplus_benchmark_has_numpy_runtime() -> None:
    benchmark = get_default_registry().get("evalplus")
    assert benchmark.metadata.runtime_image == "llm-eval-python-numpy:py310"
