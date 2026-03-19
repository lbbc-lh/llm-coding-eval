from llm_eval.metrics import pass_at_k


def test_pass_at_k() -> None:
    assert round(pass_at_k(10, 1, 1), 3) == 0.1
    assert round(pass_at_k(10, 2, 5), 3) == 0.778
