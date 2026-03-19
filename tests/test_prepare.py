from llm_eval.dataset.prepare import DATASET_SOURCES, DatasetPreparer


def test_convert_humaneval_like_record() -> None:
    preparer = DatasetPreparer()
    item = {
        "task_id": "HumanEval/0",
        "prompt": "def solve(x):\n    pass\n",
        "canonical_solution": "    return x + 1\n",
        "test": "def check(candidate):\n    assert candidate(1) == 2\n",
        "entry_point": "solve",
    }
    task = preparer._convert_humaneval_like(item, "humaneval", DATASET_SOURCES["humaneval"])
    assert task.entry_point == "solve"
    assert "namespace['check']" in task.test_code
    assert task.reference_solution.startswith("def solve")


def test_convert_mbpp_record() -> None:
    preparer = DatasetPreparer()
    item = {
        "task_id": 11,
        "text": "Return x + 1.",
        "code": "def solve(x):\n    return x + 1\n",
        "test_list": ["assert solve(1) == 2"],
        "challenge_test_list": ["assert solve(2) == 3"],
        "test_setup_code": "",
    }
    task = preparer._convert_mbpp(item, DATASET_SOURCES["mbpp"])
    assert task.task_id == "mbpp_11"
    assert task.entry_point == "solve"
    assert "assert solve(2) == 3" in task.test_code


def test_convert_swebench_official_like_record(tmp_path) -> None:
    preparer = DatasetPreparer()
    snapshot_root = tmp_path / "snapshots"
    snapshot_root.mkdir()
    item = {
        "instance_id": "sympy__sympy-12345",
        "repo": "sympy/sympy",
        "base_commit": "abc123",
        "problem_statement": "Fix simplify() for this regression.",
        "patch": "--- a/sympy/core/foo.py\n+++ b/sympy/core/foo.py\n@@ -1 +1 @@\n-old\n+new\n",
        "test_patch": "--- a/tests/test_regression.py\n+++ b/tests/test_regression.py\n@@ -0,0 +1 @@\n+assert True\n",
        "test_command": ["python3", "-m", "pytest", "tests/test_regression.py"],
    }
    task = preparer._convert_swebench(item, snapshot_root)
    assert task.task_id == "sympy__sympy-12345"
    assert task.metadata["repo"] == "sympy/sympy"
    assert task.metadata["base_commit"] == "abc123"
    assert task.metadata["snapshot_path"].endswith("sympy__sympy-12345")
    assert task.metadata["target_files"] == ["sympy/core/foo.py"]
