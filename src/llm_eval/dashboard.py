from __future__ import annotations

import html
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from llm_eval.storage import ResultStore


class DashboardServer:
    def __init__(self, store: ResultStore) -> None:
        self._store = store

    def serve(self, host: str = "127.0.0.1", port: int = 8008) -> None:
        store = self._store

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                path = parsed.path
                query = parse_qs(parsed.query)
                try:
                    if path == "/":
                        body = render_layout("Overview", render_home(store))
                    elif path == "/leaderboard":
                        body = render_layout("Leaderboard", render_leaderboard(store))
                    elif path == "/report":
                        body = render_layout("Benchmark Report", render_report(store))
                    elif path == "/experiments":
                        body = render_layout("Experiments", render_experiments(store, query.get("model", [None])[0]))
                    elif path.startswith("/experiments/"):
                        experiment_id = path.split("/", 2)[2]
                        body = render_layout("Experiment Detail", render_experiment_detail(store, experiment_id))
                    else:
                        self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
                        return
                    encoded = body.encode("utf-8")
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(encoded)))
                    self.end_headers()
                    self.wfile.write(encoded)
                except KeyError:
                    self.send_error(HTTPStatus.NOT_FOUND, "Experiment not found")

            def log_message(self, format: str, *args) -> None:  # noqa: A003
                return

        server = ThreadingHTTPServer((host, port), Handler)
        print(f"Dashboard running at http://{host}:{port}")
        server.serve_forever()


def render_layout(title: str, content: str) -> str:
    nav = """
    <nav class="nav">
      <a href="/">Overview</a>
      <a href="/leaderboard">Leaderboard</a>
      <a href="/report">Report</a>
      <a href="/experiments">Experiments</a>
    </nav>
    """
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(title)}</title>
  <style>
    :root {{
      --bg: #f3efe7;
      --card: #fffaf2;
      --ink: #1c1917;
      --muted: #6b5f54;
      --line: #d8ccba;
      --accent: #0f766e;
      --accent-2: #c2410c;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "Iowan Old Style", "Palatino Linotype", serif;
      background:
        radial-gradient(circle at top left, rgba(15,118,110,0.10), transparent 28%),
        radial-gradient(circle at top right, rgba(194,65,12,0.10), transparent 25%),
        var(--bg);
      color: var(--ink);
    }}
    .shell {{ max-width: 1120px; margin: 0 auto; padding: 32px 20px 48px; }}
    .hero {{ display: flex; justify-content: space-between; gap: 16px; align-items: end; margin-bottom: 24px; }}
    h1 {{ margin: 0; font-size: 42px; line-height: 1; letter-spacing: -0.03em; }}
    .sub {{ color: var(--muted); max-width: 640px; }}
    .nav {{ display: flex; gap: 12px; flex-wrap: wrap; margin: 18px 0 28px; }}
    .nav a {{
      text-decoration: none; color: var(--ink); border: 1px solid var(--line); padding: 10px 14px;
      border-radius: 999px; background: rgba(255,250,242,0.8);
    }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin-bottom: 24px; }}
    .card {{
      background: var(--card); border: 1px solid var(--line); border-radius: 22px; padding: 18px;
      box-shadow: 0 10px 30px rgba(28,25,23,0.05);
    }}
    .eyebrow {{ color: var(--muted); text-transform: uppercase; font-size: 11px; letter-spacing: 0.12em; margin-bottom: 8px; }}
    .metric {{ font-size: 32px; font-weight: 700; }}
    table {{ width: 100%; border-collapse: collapse; background: var(--card); border: 1px solid var(--line); border-radius: 18px; overflow: hidden; }}
    th, td {{ padding: 12px 14px; border-bottom: 1px solid var(--line); text-align: left; vertical-align: top; }}
    th {{ color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: 0.08em; }}
    tr:last-child td {{ border-bottom: none; }}
    a {{ color: var(--accent); }}
    pre {{
      white-space: pre-wrap; word-break: break-word; background: #171717; color: #f5f5f4; border-radius: 16px;
      padding: 16px; overflow: auto; font-family: ui-monospace, SFMono-Regular, monospace; font-size: 13px;
    }}
    .pill {{ display: inline-block; padding: 4px 8px; border-radius: 999px; background: #efe7d9; margin-right: 6px; }}
    .two-col {{ display: grid; grid-template-columns: 1.2fr 0.8fr; gap: 16px; }}
    .progress {{
      width: 100%; height: 10px; background: #e7ddcf; border-radius: 999px; overflow: hidden;
    }}
    .progress > span {{ display: block; height: 100%; background: linear-gradient(90deg, var(--accent), var(--accent-2)); }}
    .status-running {{ color: var(--accent); }}
    .status-completed {{ color: #166534; }}
    .status-failed {{ color: #b91c1c; }}
    @media (max-width: 800px) {{ .two-col {{ grid-template-columns: 1fr; }} h1 {{ font-size: 34px; }} }}
  </style>
</head>
<body>
  <div class="shell">
    <div class="hero">
      <div>
        <h1>LLM Eval Dashboard</h1>
        <div class="sub">A lightweight benchmark UI for model comparisons, experiment browsing, and task-level inspection.</div>
      </div>
    </div>
    {nav}
    {content}
  </div>
</body>
</html>"""


def render_home(store: ResultStore) -> str:
    summary = store.fetch_dashboard_summary()
    cards = "".join(
        f'<div class="card"><div class="eyebrow">{html.escape(label)}</div><div class="metric">{html.escape(str(value))}</div></div>'
        for label, value in [
            ("Experiments", summary["experiments"]),
            ("Models", summary["models"]),
            ("Benchmarks", summary["benchmarks"]),
            ("Results", summary["results"]),
        ]
    )
    latest = render_experiments_table(store.fetch_recent_experiments(limit=8), show_model=True)
    return f"""
    <section class="grid">{cards}</section>
    <section class="card">
      <div class="eyebrow">Recent Experiments</div>
      {latest}
    </section>
    """


def render_leaderboard(store: ResultStore) -> str:
    rows = store.fetch_leaderboard_rows()
    body = "".join(
        "<tr>"
        f"<td>{html.escape(row['model'])}</td>"
        f"<td>{row['pass@1']:.3f}</td>"
        f"<td>{row['pass@5']:.3f}</td>"
        f"<td>{row['runtime']:.3f}s</td>"
        f"<td>{row['error_rate']:.3f}</td>"
        "</tr>"
        for row in rows
    )
    return f"""
    <section class="card">
      <div class="eyebrow">Leaderboard</div>
      <table>
        <thead><tr><th>Model</th><th>pass@1</th><th>pass@5</th><th>Runtime</th><th>Error Rate</th></tr></thead>
        <tbody>{body}</tbody>
      </table>
    </section>
    """


def render_experiments(store: ResultStore, model: str | None) -> str:
    rows = store.fetch_recent_experiments(limit=50, model_name=model)
    filter_note = f'<div class="sub">Filtered by model: <span class="pill">{html.escape(model)}</span></div>' if model else ""
    return f"""
    <section class="card">
      <div class="eyebrow">Experiments</div>
      {filter_note}
      {render_experiments_table(rows, show_model=False)}
    </section>
    """


def render_report(store: ResultStore) -> str:
    report = store.fetch_report_snapshot(
        [
            "humaneval_gpt41mini_full",
            "mbpp_gpt41mini_full",
            "evalplus_gpt41mini_full",
        ]
    )
    rows = "".join(
        "<tr>"
        f"<td>{html.escape(row['dataset_name'])}</td>"
        f"<td>{html.escape(row['model_name'])}</td>"
        f"<td>{row['total_tasks']}</td>"
        f"<td>{row['pass_at_1']:.3f}</td>"
        f"<td>{row['test_success_rate']:.3f}</td>"
        f"<td>{row['average_runtime']:.3f}s</td>"
        f"<td>{row['error_rate']:.3f}</td>"
        "</tr>"
        for row in report
    )
    highlights = """
    <div class="card">
      <div class="eyebrow">Key Takeaways</div>
      <p><strong>HumanEval:</strong> full-benchmark pass@1 reached about 92.7%.</p>
      <p><strong>MBPP:</strong> full-benchmark pass@1 reached about 46.2%, much lower than HumanEval.</p>
      <p><strong>EvalPlus:</strong> full-benchmark pass@1 reached about 90.9% after fixing runtime dependencies.</p>
    </div>
    """
    return f"""
    <section class="two-col">
      <div class="card">
        <div class="eyebrow">Benchmark Summary</div>
        <table>
          <thead><tr><th>Experiment</th><th>Model</th><th>Tasks</th><th>pass@1</th><th>Success</th><th>Runtime</th><th>Error Rate</th></tr></thead>
          <tbody>{rows}</tbody>
        </table>
      </div>
      {highlights}
    </section>
    """


def render_experiments_table(rows: list[dict], show_model: bool) -> str:
    model_col = "<th>Model</th>" if show_model else ""
    model_cells = lambda row: f"<td>{html.escape(row['model_name'])}</td>" if show_model else ""
    body = "".join(
        "<tr>"
        f"<td><a href='/experiments/{html.escape(row['experiment_id'])}'>{html.escape(row['dataset_name'])}</a></td>"
        f"{model_cells(row)}"
        f"<td>{html.escape(row['benchmark_name'])}</td>"
        f"<td><span class='status-{html.escape(row['status'])}'>{html.escape(row['status'])}</span></td>"
        f"<td>{row['progress_percent']:.1f}%<div class='progress'><span style='width:{row['progress_percent']:.1f}%'></span></div></td>"
        f"<td>{row['pass_at_1']:.3f}</td>"
        f"<td>{row['test_success_rate']:.3f}</td>"
        f"<td>{html.escape(row['created_at'])}</td>"
        "</tr>"
        for row in rows
    )
    return f"""
    <table>
      <thead><tr><th>Experiment</th>{model_col}<th>Benchmark</th><th>Status</th><th>Progress</th><th>pass@1</th><th>Success</th><th>Created</th></tr></thead>
      <tbody>{body}</tbody>
    </table>
    """


def render_experiment_detail(store: ResultStore, experiment_id: str) -> str:
    experiment = store.fetch_experiment_detail(experiment_id)
    summary_cards = "".join(
        f'<div class="card"><div class="eyebrow">{html.escape(label)}</div><div class="metric">{html.escape(value)}</div></div>'
        for label, value in [
            ("Model", experiment["model_name"]),
            ("Benchmark", experiment["benchmark_name"]),
            ("Status", experiment["status"]),
            ("Progress", f"{experiment['progress_percent']:.1f}%"),
            ("pass@1", f"{experiment['pass_at_1']:.3f}"),
            ("Error Rate", f"{experiment['error_rate']:.3f}"),
        ]
    )
    result_rows = "".join(
        "<tr>"
        f"<td>{html.escape(row['task_id'])}</td>"
        f"<td>{html.escape(row['result'])}</td>"
        f"<td>{html.escape(row['error_type'] or '-')}</td>"
        f"<td>{row['runtime']:.3f}s</td>"
        "</tr>"
        for row in experiment["results"]
    )
    first_failure = next((row for row in experiment["results"] if row["result"] != "passed"), None)
    failure_panel = ""
    if first_failure:
        failure_panel = f"""
        <div class="card">
          <div class="eyebrow">Example Failure</div>
          <div><span class="pill">{html.escape(first_failure['task_id'])}</span><span class="pill">{html.escape(first_failure['result'])}</span></div>
          <pre>{html.escape(first_failure['stderr'] or first_failure['stdout'] or '(no logs)')}</pre>
          <div class="eyebrow">Generated Code</div>
          <pre>{html.escape(first_failure['generated_code'])}</pre>
        </div>
        """
    config = html.escape(json.dumps(experiment["config"], indent=2, sort_keys=True))
    return f"""
    <section class="grid">{summary_cards}</section>
    <section class="two-col">
      <div class="card">
        <div class="eyebrow">Task Results</div>
        <table>
          <thead><tr><th>Task</th><th>Result</th><th>Error</th><th>Runtime</th></tr></thead>
          <tbody>{result_rows}</tbody>
        </table>
      </div>
        <div>
        <div class="card">
          <div class="eyebrow">Progress</div>
          <div class="sub">{experiment['completed_samples']} / {experiment['total_samples_expected']} samples completed</div>
          <div class="progress"><span style="width:{experiment['progress_percent']:.1f}%"></span></div>
        </div>
        <div class="card">
          <div class="eyebrow">Experiment Config</div>
          <pre>{config}</pre>
        </div>
        {failure_panel}
      </div>
    </section>
    """
