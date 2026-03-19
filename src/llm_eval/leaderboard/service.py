from __future__ import annotations

from llm_eval.storage import ResultStore


class LeaderboardService:
    def __init__(self, store: ResultStore) -> None:
        self._store = store

    def render_markdown(self) -> str:
        rows = self._store.fetch_leaderboard_rows()
        header = "| model | pass@1 | pass@5 | runtime | error_rate |"
        separator = "|---|---:|---:|---:|---:|"
        body = [
            f"| {row['model']} | {row['pass@1']:.3f} | {row['pass@5']:.3f} | {row['runtime']:.3f}s | {row['error_rate']:.3f} |"
            for row in rows
        ]
        return "\n".join([header, separator, *body])
