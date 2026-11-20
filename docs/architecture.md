# Architecture

## Overview
This operator-led PoC turns an Agent task into a tested, freshly AI-reviewed,
merged GitHub PR inside a temporary AWS Lambda MicroVM, then confirms termination.
It serves operators demonstrating one trusted repository and contributors changing
ingestion, execution, or gates. This describes code, not verified live deployment.
See [running](running.md) and [operations](operations.md) for commands and limits.

## Component map
| Component | Responsibility and connection |
| --- | --- |
| [Receiver](../src/receiver/handler.py) | Authenticate signed issue bytes, capture task, resolve receipt baseline, conditionally enqueue. |
| [Queue infrastructure](../src/infra/workflow_stack.py) | Store enqueue order, payload, and status; notify dispatcher through new-image Streams. |
| [Dispatcher](../src/dispatcher/handler.py) | Check active work, claim oldest returned pending Job, persist current target SHA, start workflow. |
| [Standard workflow](../src/infra/workflow.py) | Launch pinned image, poll authenticated status, terminate VM, confirm termination, complete queue entry. |
| [Lifecycle supervisor](../src/worker/server.py) | Serve hooks/status on port 8080; start Docker and one asynchronous worker after resume. |
| [Worker](../src/worker/task.py) | Authorize repository, run scripts and ephemeral agent stages, independently check review/publication/merge evidence. |
| [Image](../image/Dockerfile) and [tools](../src/tools/) | Package runtime/policy/skills; deploy reviewed infrastructure and verify exact image/source pin. |

GitHub owns repository content, PR identity, protection, required checks, and merged
state. Bedrock supplies inference; Secrets Manager holds the scoped GitHub token;
CloudWatch receives available redacted stage output.

## Runtime flows
### 1. Receipt, claim, execution, and release

1. Receiver accepts signed `issues/opened` for the configured repository, excluding
   PRs; captures title/body and target baseline; inserts `PENDING`. HTTP 202 means stored.
2. A stream notification invokes dispatcher. If an active Job is returned, stop;
   otherwise claim the oldest returned pending entry as `IN_PROGRESS`.
3. Resolve the latest deployment-configured target SHA and persist `job.baseSha`
   on that entry before submitting its exact payload and queue key. Baseline/start
   uncertainty retains the blocker; there is no receipt-baseline fallback.
4. Workflow launches the pinned image with its execution name as launch client
   token and a 30-minute maximum lifespan. After `RUNNING`, it obtains a 30-minute
   port-8080 proxy token and polls `/status`, waiting ten seconds while `pending`.
5. Worker success or failure enters normal termination handling. Only worker `ok`
   plus AWS-confirmed `TERMINATED` permits `COMPLETED`. Its notification enables
   the next claim to resolve a target including the preceding merge. Failures block.

Direct submission is `[Job]`, not the dispatcher envelope. It retains its supplied
baseline and never writes queue completion. Single-dispatcher operation, a queue
fitting the first query page, and no overlapping direct tests are operator
assumptions: one-page selection and non-atomic claims do not enforce serialization.

### 2. Worker implementation and merge gates

After resume and validated authorization, the worker retrieves credentials,
clones the pinned baseline onto a unique branch, and runs executable target
`./scripts/setup` and `./scripts/verify` before agent work.

1. **Implement:** fresh ephemeral Codex edits/verifies without publishing or
   committing; worker independently verifies and commits.
2. **Review:** fresh process returns candidate-bound Standards/Spec evidence.
   Valid FAIL permits repair, independent verification, new commit, and fresh
   review within three passes. Invalid evidence, process failure, persistent
   reviewer mutation, or exhaustion is terminal.
3. **Publish:** worker verifies again and checks unchanged Git state; a separate
   process publishes only the reviewed commit and opens a PR, without merge permission.
4. **Merge:** worker checks ancestry, nonempty change, clean candidate, repository/
   origin, matching reviewed/local/remote/PR heads, one matching PR, and merge-commit
   eligibility. A fresh process requests non-admin exact-head merge; GitHub enforces policy.
5. **Confirm:** independently confirm the expected reviewed PR is merged into the
   configured target and scoped access remains. Inspect uncertain publication/merge
   without blindly retrying. GitHub is trusted; merge parents/current target ancestry
   are not inspected, and AI review is heuristic.

Exact gates live in [contracts](contracts.md); stage skills in [factory skills](factory-skills.md).

### 3. Image build and snapshot

1. Native CDK stages worker, Dockerfile, runtime pins, managed policy, and explicit
   skill bundle; AWS builds ARM64. Ready/validate hooks check readiness/tools/sandbox
   without credentials, Docker daemon startup, or repository work.
2. Snapshot holds an idle supervisor. Docker and worker start after each resume.
3. Verify the newly built `SUCCESSFUL`/`ACTIVE` version against the exact synthesized
   artifact before pinning the workflow; an older active version is not a fallback.

## System boundaries and topology

- [OpenAPI](../openapi.yaml): receiver, lifecycle hooks, status, auth headers, Job schemas.
- [Contracts](contracts.md): AWS submissions, queue notifications, executable scripts.
- [Data model](data-model.md): ownership, relationships, authority, and derived state.
- [CDK](../src/infra/): artifact/image/workflow stacks, repository/target, secrets, roles,
  connectors, image pin, queue, ingress Lambdas, public receiver URL, and HTTP connection.
- [Managed policy](../image/managed_config.toml): model/provider and sandbox policy.
- VM has internet egress and AWS-authenticated ingress to port 8080. Docker/server run
  as root; `factory` worker has root-equivalent Docker access. Trusted scripts are not isolated.
- Local verification is not a server; ARM64 preflight and Floci use simulated services,
  not a local live-factory UI. See [running](running.md).

## How to change safely
Update OpenAPI for HTTP/Job shapes, contracts for queue/scripts/gates, and data model
for record semantics. Update these guides and README/AGENTS navigation for flow changes.
Test ingestion/baselines in receiver/dispatcher tests, runtime gates in server/worker/
review tests, cleanup in workflow tests, and assets/roles/topology in infrastructure tests.
Keep runtime Python 3.13 compatibility. Run focused tests and `make verify` for code;
add `make synth` only for infrastructure, asset-staging, or deployment configuration.
Local simulations do not prove live behavior; deployment/inference/GitHub writes need authorization.
