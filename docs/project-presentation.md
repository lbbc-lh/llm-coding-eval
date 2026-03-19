# LLM Coding Evaluation Infrastructure

## 1. Title

LLM Coding Evaluation Infrastructure  
Production-oriented benchmark platform for code generation models

Presenter notes:

- This project is a benchmark and evaluation platform for LLM coding models.
- It supports real benchmark datasets, secure execution, experiment tracking, and lightweight visualization.

## 2. Problem

Why this project exists:

- Code generation models are easy to demo but hard to evaluate rigorously.
- Raw prompt outputs are not enough; we need reproducible execution and scoring.
- Different benchmarks require different prompts, datasets, and runtime environments.
- Existing evaluation flows are often fragmented across scripts, notebooks, and ad hoc tooling.

Presenter notes:

- Emphasize reproducibility, safety, and comparability.

## 3. Goal

Build a production-oriented evaluation framework that can:

- run multiple coding benchmarks
- connect multiple model providers
- execute generated code safely
- compute benchmark metrics automatically
- store experiments and show results in a dashboard

## 4. Architecture

Pipeline:

`benchmark dataset -> provider adapter -> generation -> Docker sandbox -> test harness -> metrics -> database -> dashboard`

Core properties:

- pluggable benchmarks
- pluggable providers
- benchmark-specific runtime images
- experiment persistence
- reproducible CLI workflow

## 5. Benchmark Layer

Supported benchmark framework:

- HumanEval
- MBPP
- EvalPlus
- SWE-bench scaffold

Capabilities:

- dataset preparation from official sources
- unified JSONL schema
- benchmark-specific prompt templates
- filtering and sampling

## 6. Model Layer

Provider abstraction supports:

- OpenAI
- OpenAI-compatible endpoints
- vLLM
- local mock adapter

Why this matters:

- same evaluation runner can compare hosted and self-hosted models
- provider-specific logic is isolated from the benchmark pipeline

## 7. Execution Layer

Secure sandbox design:

- Docker isolation
- CPU / memory / PID limits
- read-only filesystem
- no network inside runtime
- non-root container
- timeout handling

Special case:

- EvalPlus requires NumPy, so the framework supports benchmark-specific runtime images

## 8. Metrics and Storage

Implemented metrics:

- pass@k
- compile error rate
- runtime error rate
- timeout rate
- test success rate

Persistence:

- SQLite experiment store
- task-level execution records
- experiment-level metrics
- leaderboard queries

## 9. Real Benchmark Results

Model tested:

- `gpt-4.1-mini`

Smoke benchmark results:

- HumanEval 20: `pass@1 = 0.95`
- MBPP 20: `pass@1 = 0.35`
- EvalPlus 20: `pass@1 = 0.80`

Takeaways:

- strong on HumanEval
- weaker on MBPP
- EvalPlus initially failed due to environment mismatch, then recovered after fixing runtime dependencies

## 10. Dashboard

UI pages:

- Overview
- Leaderboard
- Report
- Experiments
- Experiment Detail

What it shows:

- model comparison
- benchmark summaries
- experiment drill-down
- failure logs and generated code

## 11. Engineering Challenges

Challenges solved:

- extracting pure code from model responses
- making OpenAI calls work reliably on the local machine
- converting official benchmark datasets into one internal format
- handling benchmark-specific runtime dependencies
- keeping the system extensible for future models and benchmarks

## 12. Next Steps

Planned extensions:

- full-scale benchmark runs
- pass@5 and pass@10 evaluation
- SWE-bench repo-level runner
- richer dashboard charts
- Postgres-backed storage
- distributed worker execution

## 13. Resume Summary

Suggested one-line description:

Built a production-oriented LLM coding benchmark platform supporting HumanEval, MBPP, and EvalPlus, with pluggable model providers, Docker sandbox execution, automated scoring, experiment tracking, and a lightweight evaluation dashboard.
