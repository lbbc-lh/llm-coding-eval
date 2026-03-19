from llm_eval.cli import build_parser
from llm_eval.config import ModelSpec


def test_cli_run_parser() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "run",
            "--benchmark",
            "humaneval",
            "--dataset-name",
            "sample",
            "--provider",
            "local",
            "--model",
            "echo-local",
            "--no-docker",
        ]
    )
    assert args.command == "run"
    assert args.provider == "local"
    assert args.model == "echo-local"


def test_cli_run_matrix_parser() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "run-matrix",
            "--benchmark",
            "humaneval",
            "--dataset-name",
            "sample",
            "--models-config",
            "models.json",
            "--no-docker",
        ]
    )
    assert args.command == "run-matrix"
    assert args.models_config == "models.json"


def test_model_spec_defaults() -> None:
    spec = ModelSpec.from_dict({"provider": "openai", "model_name": "gpt-5-mini"})
    assert spec.model_id == "gpt-5-mini"
    assert spec.api_key_env == "OPENAI_API_KEY"


def test_cli_prepare_swebench_parser() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "prepare-dataset",
            "--benchmark",
            "swebench",
            "--input",
            "raw.jsonl",
            "--snapshot-root",
            "snapshots",
            "--output",
            "prepared.jsonl",
        ]
    )
    assert args.command == "prepare-dataset"
    assert args.input == "raw.jsonl"
    assert args.snapshot_root == "snapshots"
