# CodeSentinel Local Isolated Runner (Option A)

Hardened local execution worker for CodeSentinel that polls the FastAPI backend, clones repositories at pinned commit SHAs, runs allowlisted checks inside isolated Docker containers, sends heartbeats, submits bounded results idempotently, and cleans up temporary workspaces.

All shared request/response schemas and enums are imported directly from `codesentinel_contracts` (`../contracts`).

---

## 1. Installation

From `CodeSentinel/runner/`:

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

pip install -e ../contracts
pip install -e ".[dev]"
```

---

## 2. Environment Setup

Configure environment variables (typically via `.env` or exported variables; never commit secrets):

| Variable | Required | Default | Description |
|---|---|---|---|
| `RUNNER_AUTH_TOKEN` | ✅ | — | Bearer token matching backend `RUNNER_AUTH_TOKEN` |
| `RUNNER_ID` | ❌ | `local-runner-01` | Safe runner identifier (`[a-zA-Z0-9._-]+`) |
| `RUNNER_API_BASE_URL` | ❌ | `http://localhost:3001` | Backend base URL (`http://` or `https://`, no embedded creds) |
| `RUNNER_WORKDIR` | ❌ | `./runner-work` | Ephemeral workspace directory for clones |
| `RUNNER_DOCKER_BIN` | ❌ | `docker` | Path or name of Docker CLI binary |
| `RUNNER_PYTHON_IMAGE` | ❌ | `python:3.12-slim` | Container image for `pytest` / `ruff` / `unittest` |
| `RUNNER_NODE_IMAGE` | ❌ | `node:20-slim` | Container image for `npm_test` / `tsc` |
| `RUNNER_GO_IMAGE` | ❌ | `golang:1.22-alpine` | Container image for `go_test` |
| `RUNNER_MEMORY_MB` | ❌ | `512` | Container memory & swap cap (`64..4096`) |
| `RUNNER_CPU_LIMIT` | ❌ | `1.0` | Container CPU quota (`0.25..8.0`) |
| `RUNNER_PIDS_LIMIT` | ❌ | `64` | Container max processes (`16..512`) |
| `RUNNER_TIMEOUT_SECONDS` | ❌ | `60` | Max execution timeout per run (`5..600`) |
| `RUNNER_CLONE_TIMEOUT_SECONDS` | ❌ | `60` | Max git clone/checkout timeout (`10..300`) |
| `RUNNER_POLL_INTERVAL_SECONDS` | ❌ | `3.0` | Idle polling interval |
| `RUNNER_HEARTBEAT_INTERVAL_SECONDS` | ❌ | `15.0` | Active heartbeat interval |
| `MAX_LOG_BYTES` | ❌ | `65536` | Max UTF-8 log excerpt size (`1024..65536`) |

---

## 3. Docker Requirements

- **Docker Engine / Docker Desktop** must be installed and running (`docker info` succeeds).
- Required base images (`python:3.12-slim`, `node:20-slim`, `golang:1.22-alpine`, or configured equivalents) should be pre-pulled because containers execute with `--network=none`.
- **Fail-closed guarantee:** If Docker is unavailable, the runner refuses to execute untrusted code on the host and reports `job_status="failed"`, `test_outcome="unverified"`, `error_code="SANDBOX_UNAVAILABLE"`.

---

## 4. Startup Commands

Poll continuously:

```bash
cd CodeSentinel/runner
codesentinel-runner
# or:
python -m codesentinel_runner
```

Execute at most one claimed job and exit:

```bash
python -m codesentinel_runner --once
```

Run tests:

```bash
cd CodeSentinel/runner
pytest -v
```

---

## 5. Security Architecture

- **No host execution:** Untrusted repository code never executes directly on the host OS.
- **Unprivileged container isolation:** Every container runs with `--network=none`, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--read-only`, `--user 65534:65534`, `--init`, `--rm`, and a bounded `--tmpfs /tmp:rw,nosuid,nodev,size=256m`. `--privileged` is never used.
- **Read-only workspace mount:** Checked-out repository files are bind-mounted read-only at `/workspace`.
- **Resource & timeout enforcement:** `--cpus`, `--memory`, `--memory-swap`, `--pids-limit`, and `--ulimit nofile=1024:1024` are enforced; exceeding `timeout_seconds` or receiving backend cancellation runs `docker rm -f` and kills the process.
- **Hardened Git clone/checkout:** Runs `git clone --no-checkout` with `core.hooksPath` pointing to an empty directory, `core.symlinks=false`, `core.fsmonitor=false`, `protocol.file.allow=never`, `submodule.recurse=false`, `GIT_TERMINAL_PROMPT=0`, strict `rev-parse HEAD == commit_sha` verification, and symlink scanning.
- **No shell injection:** `shell=False` everywhere; requested checks are validated against an immutable allowlist (`SUPPORTED_CHECKS`).
- **Secret protection:** `RUNNER_AUTH_TOKEN` is stored in `SecretStr`, excluded from container and git environments, and scrubbed from logs via `SensitiveDataFilter`.
- **Guaranteed cleanup:** Ephemeral per-run workspaces are removed in `finally:` blocks (including read-only Git pack files on Windows).

---

## 6. Supported Project Types & Checks

| Language | Static Markers | Allowlisted Check Names | Command Inside Container |
|---|---|---|---|
| Python | `pyproject.toml`, `pytest.ini`, `setup.cfg`, `requirements.txt` | `pytest`, `ruff` | `pytest -q --tb=short -o cache_dir=/tmp/.pytest_cache` / `ruff check ...` |
| Python | `tests/test_*.py` | `unittest` | `python -m unittest discover -v` |
| Node.js / TS | `package.json` (`scripts.test`), `tsconfig.json` | `npm_test`, `tsc` | `npm test --ignore-scripts` / `npx --no-install tsc --noEmit` |
| Go | `go.mod` | `go_test` | `go test ./...` |

---

## 7. Known Limitations

- **Option A container boundary:** Containers share the host kernel; this is stronger than bare process isolation yet not equivalent to microVM isolation (e.g., Firecracker/gVisor) for hostile kernel exploits.
- **Pre-installed tooling in images:** Because containers run with `--network=none`, test runners (`pytest`, `ruff`, project dependencies) must already be present in the configured image or vendor directory.
- **Read-only `/workspace`:** Test suites attempting to write files directly inside `/workspace` instead of `/tmp` will fail with read-only filesystem errors (by design for MVP safety).
- **Local repository tracking note:** Root `.gitignore` currently lists `runner/`; coordinate `.gitignore` updates with the team before committing `runner/` to Git.
