from llm_eval.generation import extract_code


def test_extract_code_from_fenced_block() -> None:
    text = "Here is the solution:\n```python\ndef solve(x):\n    return x\n```\n"
    assert extract_code(text) == "def solve(x):\n    return x\n"


def test_extract_code_without_fence() -> None:
    text = "def solve(x):\n    return x\n"
    assert extract_code(text) == "def solve(x):\n    return x\n"
