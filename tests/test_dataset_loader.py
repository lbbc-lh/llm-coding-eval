from pathlib import Path

from llm_eval.dataset import DatasetFilter, DatasetLoader


def test_loader_and_filter() -> None:
    loader = DatasetLoader(seed=1)
    dataset_path = Path(__file__).resolve().parents[1] / "datasets" / "samples" / "humaneval_style.jsonl"
    tasks = loader.load(dataset_path, DatasetFilter(difficulties={"easy"}, tags={"array"}))
    assert len(tasks) == 1
    assert tasks[0].task_id == "two_sum"
