# Running and verification

## Prerequisites

From the repository root, use Python 3.14 ([selection](../.python-version)), `uv`,
Make, and Node.js/npm (jsii recommends Node 22/24 LTS). Docker with Linux ARM64
execution is needed for preflight/emulator checks only. Runtime Python is 3.13;
[the image](../image/Dockerfile) supplies runtime CLIs and dependencies.

## Local development

```sh
make setup
make verify
```

Setup uses [uv.lock](../uv.lock) and [package-lock.json](../package-lock.json).
Verification runs non-mutating format/lint checks, tests through branch coverage,
and a logging smoke check. No AWS/GitHub credentials are needed.

| Command | Use |
| --- | --- |
| `make format-check` / `make lint` | Check Python formatting / lint. |
| `make test` | Discover standard-library tests; target under 30 seconds locally. |
| `make coverage` | Tests with branch coverage and missing-line report. |
| `make dev` | Logging smoke check, **not** a server. |
| `make format` | Modify Python formatting; review the diff. |
| `make preflight` | Build ARM64 image; check sandbox/skills/tools and simulated-service worker/lifecycle behavior in offline containers. |
| `make floci-test` | Start local containers; test signed receipt, queue/Streams dispatch, workflow entry with simulated VM tasks. |
| `make floci-down` | Stop task-local emulator and GitHub fixture containers. |

Focused check:

```sh
uv run --locked python -m unittest src.tests.test_receiver src.tests.test_dispatcher -v
```

### Local endpoints and limits

There is no local application UI or full live-service substitute. Floci binds
`http://127.0.0.1:14566` with UI disabled; GitHub fixture stays inside the test
Docker network. Tests arrange resources without live credentials/GitHub/model
calls. See [Compose](../compose.floci.yaml) and [emulator tests](../src/tests/test_floci.py).

VM listener uses port 8080. Starting it on a workstation alone does not provide
Linux runtime, Docker daemon, sandbox, credentials, or deployment configuration.
Use preflight rather than treating that listener as a local app.

### Synthesis only

Only infrastructure, asset-staging, and deployment-configuration changes require
synthesis. This creates local templates/assets, not AWS resources:

```sh
AWS_ACCOUNT_ID=123456789012 AWS_REGION=us-east-1 make synth
```

Values are an example synthesis destination, not deployment approval. Use reviewed
real account/Region for live actions; stale `cdk.out/` is not current-source evidence.

## Live use

**Deployment, inference, and GitHub writes each require separate authorization.**
Successful live Jobs automatically merge, not just open PRs. Read
[operations](operations.md) and [live procedures](live-running.md) before proceeding.
Live tools require `AWS_PROFILE` or `--profile` and verify authenticated account.

### Deployment order

Follow [live deployment steps](live-running.md#deployment-order): deploy artifacts/
image, privately populate repository token and webhook signing parameter, then pin/
deploy workflow using the exact verified current-source active image version.
The workflow helper alone cannot supply its first-deploy signing parameter.

### Direct operator test

Follow [direct-test preparation](live-running.md#direct-operator-test). Keep the
queue empty and ingress quiescent until termination; direct tests must not overlap
queued work. Live-tool idle checks do not check queue emptiness or fence ingress.

### Interrupted or uncertain run

Retain exact input, execution name/ARN, and VM ID. Observe with the same name and
unchanged file; never submit a new name to retry uncertain work. Interruption does
not terminate the VM. See [resume instructions](live-running.md#interrupted-or-uncertain-run)
and [recovery](operations.md#failure-and-recovery); no automatic blocker release exists.

## First-run troubleshooting

- **Interpreter/tools:** rerun `make setup` with Python 3.14 and Node/npm available;
  use lockfile-installed local CDK, not a global installation.
- **Docker/ARM64/sandbox:** check daemon and ARM64 support; run `make preflight`.
  Outer container relaxes seccomp for nested namespaces; Codex sandbox stays enabled.
- **Emulator port/network:** inspect task-local Compose services/loopback 14566;
  stop with `make floci-down` when finished.
- **Synthesis environment:** set both `AWS_ACCOUNT_ID` and `AWS_REGION`.
- **Live access/pin/start:** stop, retain identifiers, inspect [operations](operations.md);
  do not broaden permissions or retry billable work as a troubleshooting shortcut.
