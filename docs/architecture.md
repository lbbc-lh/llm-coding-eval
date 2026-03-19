# System Design

## Core Flow

1. Load benchmark tasks from versioned dataset files.
2. Filter and sample tasks by difficulty, tags, or explicit task ids.
3. Generate `n` candidate programs per task through a pluggable model adapter.
4. Execute each candidate inside an isolated sandbox with strict resource limits.
5. Run task-specific tests and classify failures.
6. Persist every sample and aggregate metrics into an experiment record.
7. Query the result store to build a leaderboard and dashboard views.

## Production Considerations

- Stateless generation service behind a queue for horizontal scale.
- Separate execution workers from the API plane to isolate untrusted code.
- Docker on single-node deployments; Kubernetes jobs or sandboxed pods for scale.
- Content-addressed caching keyed by prompt, model parameters, and dataset version.
- Immutable experiment metadata for reproducibility.
- Versioned datasets and container images.
- Guardrails for dangerous syscalls, network egress, and filesystem mounts.

## Safety Model

- Run generated code in a non-root container.
- Use `--network none`, `--read-only`, `--pids-limit`, memory and CPU caps.
- Mount only a temp workspace with solution and harness files.
- Enforce outer timeout and cleanup on worker termination.
- Prefer dedicated worker nodes or microVMs in production.
