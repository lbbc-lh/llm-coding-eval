from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from llm_eval.harness import ExecutionRecord
from llm_eval.metrics import MetricsSummary


@dataclass(slots=True)
class ExperimentRecord:
    experiment_id: str
    model_name: str
    dataset_name: str
    config_json: str
    status: str = "running"
    total_tasks_expected: int = 0
    total_samples_expected: int = 0
    completed_samples: int = 0


class ResultStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS experiments (
                    experiment_id TEXT PRIMARY KEY,
                    model_name TEXT NOT NULL,
                    dataset_name TEXT NOT NULL,
                    config_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'running',
                    total_tasks_expected INTEGER NOT NULL DEFAULT 0,
                    total_samples_expected INTEGER NOT NULL DEFAULT 0,
                    completed_samples INTEGER NOT NULL DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    experiment_id TEXT NOT NULL,
                    task_id TEXT NOT NULL,
                    model TEXT NOT NULL,
                    generated_code TEXT NOT NULL,
                    result TEXT NOT NULL,
                    runtime REAL NOT NULL,
                    error_type TEXT,
                    sample_index INTEGER NOT NULL,
                    stdout TEXT NOT NULL,
                    stderr TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS metrics (
                    experiment_id TEXT PRIMARY KEY,
                    model_name TEXT NOT NULL,
                    total_tasks INTEGER NOT NULL,
                    total_samples INTEGER NOT NULL,
                    pass_at_1 REAL NOT NULL,
                    pass_at_5 REAL NOT NULL,
                    average_runtime REAL NOT NULL,
                    error_rate REAL NOT NULL,
                    compile_error_rate REAL NOT NULL,
                    runtime_error_rate REAL NOT NULL,
                    timeout_rate REAL NOT NULL,
                    test_success_rate REAL NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            self._ensure_column(conn, "metrics", "average_runtime", "REAL NOT NULL DEFAULT 0")
            self._ensure_column(conn, "metrics", "error_rate", "REAL NOT NULL DEFAULT 0")
            self._ensure_column(conn, "experiments", "status", "TEXT NOT NULL DEFAULT 'running'")
            self._ensure_column(conn, "experiments", "total_tasks_expected", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column(conn, "experiments", "total_samples_expected", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column(conn, "experiments", "completed_samples", "INTEGER NOT NULL DEFAULT 0")

    def _ensure_column(self, conn: sqlite3.Connection, table_name: str, column_name: str, column_def: str) -> None:
        columns = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
        existing = {column[1] for column in columns}
        if column_name not in existing:
            conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_def}")

    def create_experiment(
        self,
        model_name: str,
        dataset_name: str,
        config: dict[str, Any],
        *,
        total_tasks_expected: int = 0,
        total_samples_expected: int = 0,
    ) -> ExperimentRecord:
        experiment = ExperimentRecord(
            experiment_id=str(uuid.uuid4()),
            model_name=model_name,
            dataset_name=dataset_name,
            config_json=json.dumps(_json_safe(config), sort_keys=True),
            total_tasks_expected=total_tasks_expected,
            total_samples_expected=total_samples_expected,
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO experiments (
                    experiment_id, model_name, dataset_name, config_json, status,
                    total_tasks_expected, total_samples_expected, completed_samples
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    experiment.experiment_id,
                    experiment.model_name,
                    experiment.dataset_name,
                    experiment.config_json,
                    experiment.status,
                    experiment.total_tasks_expected,
                    experiment.total_samples_expected,
                    experiment.completed_samples,
                ),
            )
        return experiment

    def save_result(self, experiment_id: str, record: ExecutionRecord) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO results (
                    experiment_id, task_id, model, generated_code, result, runtime,
                    error_type, sample_index, stdout, stderr, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    experiment_id,
                    record.task_id,
                    record.model_name,
                    record.generated_code,
                    record.result,
                    record.runtime_seconds,
                    record.error_type,
                    record.sample_index,
                    record.stdout,
                    record.stderr,
                    json.dumps(record.metadata, sort_keys=True),
                ),
            )

    def update_experiment_progress(self, experiment_id: str, completed_samples: int) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE experiments
                SET completed_samples = ?
                WHERE experiment_id = ?
                """,
                (completed_samples, experiment_id),
            )

    def update_experiment_status(self, experiment_id: str, status: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE experiments
                SET status = ?
                WHERE experiment_id = ?
                """,
                (status, experiment_id),
            )

    def save_metrics(self, experiment_id: str, metrics: MetricsSummary) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO metrics (
                    experiment_id, model_name, total_tasks, total_samples, pass_at_1, pass_at_5,
                    average_runtime, error_rate,
                    compile_error_rate, runtime_error_rate, timeout_rate, test_success_rate
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    experiment_id,
                    metrics.model_name,
                    metrics.total_tasks,
                    metrics.total_samples,
                    metrics.pass_at_1,
                    metrics.pass_at_5,
                    metrics.average_runtime,
                    metrics.error_rate,
                    metrics.compile_error_rate,
                    metrics.runtime_error_rate,
                    metrics.timeout_rate,
                    metrics.test_success_rate,
                ),
            )

    def fetch_leaderboard_rows(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT m.model_name, m.pass_at_1, m.pass_at_5, m.average_runtime, m.error_rate
                FROM metrics m
                INNER JOIN (
                    SELECT model_name, MAX(created_at) AS latest_created_at
                    FROM metrics
                    GROUP BY model_name
                ) latest
                ON m.model_name = latest.model_name AND m.created_at = latest.latest_created_at
                ORDER BY m.pass_at_1 DESC, m.pass_at_5 DESC
                """
            ).fetchall()
        return [
            {
                "model": row[0],
                "pass@1": row[1],
                "pass@5": row[2],
                "runtime": row[3],
                "error_rate": row[4],
            }
            for row in rows
        ]

    def fetch_dashboard_summary(self) -> dict[str, int]:
        with self._connect() as conn:
            experiments = conn.execute("SELECT COUNT(*) FROM experiments").fetchone()[0]
            models = conn.execute("SELECT COUNT(DISTINCT model_name) FROM experiments").fetchone()[0]
            benchmarks = conn.execute(
                """
                SELECT COUNT(DISTINCT json_extract(config_json, '$.benchmark_name'))
                FROM experiments
                """
            ).fetchone()[0]
            results = conn.execute("SELECT COUNT(*) FROM results").fetchone()[0]
        return {
            "experiments": experiments,
            "models": models,
            "benchmarks": benchmarks,
            "results": results,
        }

    def fetch_recent_experiments(self, limit: int = 20, model_name: str | None = None) -> list[dict[str, Any]]:
        query = """
            SELECT e.experiment_id, e.dataset_name, e.model_name, e.created_at, e.status,
                   e.total_tasks_expected, e.total_samples_expected, e.completed_samples,
                   json_extract(e.config_json, '$.benchmark_name') AS benchmark_name,
                   m.pass_at_1, m.test_success_rate, m.total_samples
            FROM experiments e
            LEFT JOIN metrics m ON e.experiment_id = m.experiment_id
        """
        params: list[Any] = []
        if model_name:
            query += " WHERE e.model_name = ?"
            params.append(model_name)
        query += " ORDER BY e.created_at DESC LIMIT ?"
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [
            _with_progress(
                {
                "experiment_id": row[0],
                "dataset_name": row[1],
                "model_name": row[2],
                "created_at": row[3],
                "status": row[4],
                "total_tasks_expected": row[5],
                "total_samples_expected": row[6],
                "completed_samples": row[7],
                "benchmark_name": row[8] or "unknown",
                "pass_at_1": row[9] or 0.0,
                "test_success_rate": row[10] or 0.0,
                "_metrics_present": row[9] is not None,
                "_metrics_total_samples": row[11] or 0,
                }
            )
            for row in rows
        ]

    def fetch_experiment_detail(self, experiment_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            experiment_row = conn.execute(
                """
                SELECT e.experiment_id, e.dataset_name, e.model_name, e.config_json, e.created_at, e.status,
                       e.total_tasks_expected, e.total_samples_expected, e.completed_samples,
                       json_extract(e.config_json, '$.benchmark_name') AS benchmark_name,
                       m.pass_at_1, m.pass_at_5, m.error_rate, m.test_success_rate, m.total_samples
                FROM experiments e
                LEFT JOIN metrics m ON e.experiment_id = m.experiment_id
                WHERE e.experiment_id = ?
                """,
                (experiment_id,),
            ).fetchone()
            if experiment_row is None:
                raise KeyError(experiment_id)
            result_rows = conn.execute(
                """
                SELECT task_id, result, error_type, runtime, generated_code, stdout, stderr
                FROM results
                WHERE experiment_id = ?
                ORDER BY task_id, sample_index
                """,
                (experiment_id,),
            ).fetchall()
        return _with_progress({
            "experiment_id": experiment_row[0],
            "dataset_name": experiment_row[1],
            "model_name": experiment_row[2],
            "config": json.loads(experiment_row[3]),
            "created_at": experiment_row[4],
            "status": experiment_row[5],
            "total_tasks_expected": experiment_row[6],
            "total_samples_expected": experiment_row[7],
            "completed_samples": experiment_row[8],
            "benchmark_name": experiment_row[9] or "unknown",
            "pass_at_1": experiment_row[10] or 0.0,
            "pass_at_5": experiment_row[11] or 0.0,
            "error_rate": experiment_row[12] or 0.0,
            "test_success_rate": experiment_row[13] or 0.0,
            "_metrics_present": experiment_row[10] is not None,
            "_metrics_total_samples": experiment_row[14] or 0,
            "results": [
                {
                    "task_id": row[0],
                    "result": row[1],
                    "error_type": row[2],
                    "runtime": row[3],
                    "generated_code": row[4],
                    "stdout": row[5],
                    "stderr": row[6],
                }
                for row in result_rows
            ],
        })

    def fetch_report_snapshot(self, dataset_names: list[str]) -> list[dict[str, Any]]:
        placeholders = ",".join("?" for _ in dataset_names)
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT e.dataset_name, m.model_name, m.total_tasks, m.pass_at_1,
                       m.test_success_rate, m.average_runtime, m.error_rate
                FROM metrics m
                JOIN experiments e ON e.experiment_id = m.experiment_id
                WHERE e.dataset_name IN ({placeholders})
                ORDER BY e.dataset_name
                """,
                dataset_names,
            ).fetchall()
        return [
            {
                "dataset_name": row[0],
                "model_name": row[1],
                "total_tasks": row[2],
                "pass_at_1": row[3],
                "test_success_rate": row[4],
                "average_runtime": row[5],
                "error_rate": row[6],
            }
            for row in rows
        ]


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, set):
        return sorted(_json_safe(item) for item in value)
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


def _with_progress(payload: dict[str, Any]) -> dict[str, Any]:
    total = payload.get("total_samples_expected", 0) or 0
    completed = payload.get("completed_samples", 0) or 0
    if payload.get("_metrics_present") and payload.get("status") == "running":
        payload["status"] = "completed"
    if payload.get("_metrics_present") and total == 0:
        total = payload.get("_metrics_total_samples", 0) or 0
        payload["total_samples_expected"] = total
    if payload.get("_metrics_present") and completed == 0 and total:
        completed = total
        payload["completed_samples"] = total
    payload["progress_percent"] = (completed / total * 100.0) if total else 0.0
    payload.pop("_metrics_present", None)
    payload.pop("_metrics_total_samples", None)
    return payload
