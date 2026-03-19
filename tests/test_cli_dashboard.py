from llm_eval.cli import build_parser


def test_cli_dashboard_parser() -> None:
    parser = build_parser()
    args = parser.parse_args(["dashboard", "--database-path", "results/eval.sqlite"])
    assert args.command == "dashboard"
    assert args.port == 8008
