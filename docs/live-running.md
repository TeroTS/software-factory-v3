# Authorized live procedures

## Prerequisites and authorization

**Deployment, inference, and GitHub writes each need separate authorization.**
Jobs automatically merge. Complete [local checks](running.md) and review
[operations](operations.md) first; tools do not fence ingress or lock the queue.

1. Select the reviewed account/Region/profile; confirm Lambda MicroVM APIs,
   connectors, and Bedrock model access. [Managed policy](../image/managed_config.toml)
   and [image stack](../src/infra/image_stack.py) define model/profile/IAM resources.
   Local checks do not prove service/model availability.
2. Review repository trust, executable setup/verify scripts, scoped token,
   merge-commit support, and GitHub protection. Default is
   `TeroTS/factory-smoke-test:main`; changes require trust/scoping review and deployment.
3. Keep queue/ingress quiescent and confirm no workflow/VM is active before deploying.
   Drain accepted work before queue-topology migrations; no old SQS/Pipe migration exists.

Replace these placeholders with reviewed values:

```sh
export AWS_ACCOUNT_ID=123456789012
export AWS_REGION=us-east-1
export AWS_PROFILE=factory-operator
```

Live tools require a profile (or `--profile`) and verify STS account identity.

## Deployment order

### 1. Build/deploy the image

After explicit authorization:

```sh
uv run --locked python -m src.tools.validate_deploy_image
```

Runs verification, ARM64 preflight, synthesis, execution/VM idle checks, CDK diff,
and `yes` confirmation; deploys `FactoryArtifacts`, then `FactoryImage`, never a Job.
Retain the printed newly built `SUCCESSFUL`/`ACTIVE` current-source version; an older
active version is not a fallback. Privately populate output `GitHubSecretArn` with
**raw token SecretString**, not JSON. The stack creates an empty retained secret.
Never put credentials in source, shell history, Job files, or logs.

### 2. Prepare webhook signing privately

`FactoryWorkflow` needs nonempty `NoEcho` parameter `WebhookSigningSecret`, matching
GitHub's webhook secret. Use an approved private parameter workflow.
**First-deploy gap:** [deploy helper](../src/tools/deploy_infra.py) supplies only
`ImageVersion`; initial workflow creation needs a separately reviewed private
signing-parameter step. Existing-stack updates can retain the prior parameter.
After creation, use output `WebhookUrl`, JSON content, and GitHub Issues event.
Keep deliveries disabled until secret, repository, queue, and live-write readiness
are approved. Function URL has no IAM auth; HMAC authenticates delivery, not issue author.

### 3. Pin/deploy workflow infrastructure

After satisfying the signing prerequisite, enter the exact verified version:

```sh
printf 'Verified image version: '
read -r IMAGE_VERSION
uv run --locked python -m src.tools.deploy_infra --version "$IMAGE_VERSION"
```

Synthesizes, verifies source/image/prospective workflow, shows diff, asks approval,
deploys `FactoryWorkflow`, checks deployed definition/connection/pin; starts no Job.
Outputs identify workflow, receiver, queue. Read-only recheck:

```sh
uv run --locked python -m src.tools.verify_image --version "$IMAGE_VERSION"
```

## Direct operator test

Quiesce ingress, confirm queue empty/no active Job, and keep it so until VM
termination. Tool checks workflows/VMs, **not** queue emptiness or incoming delivery.
Privately prepare a reviewed singleton Job array using [OpenAPI](../openapi.yaml)
and [example shape](../src/tools/happy-path-job.json), not its stale baseline as
current authorization. Supply actual authorized repository, full SHA, approved task;
[executable scripts](contracts.md#worker--codex--authorized-target-repository-setup-and-verification)
must exist there. Replace name/path before running:

```sh
uv run --locked python -m src.tools.run_happy_path \
  --name reviewed-demo-001 \
  --job-file /absolute/path/to/reviewed-job.json
```

Tool validates deployment/baseline, asks approval for billable publication/**merge**,
starts or observes the named run. Retain exact file bytes, ARN, VM ID. Unlike queued
work, this baseline is not refreshed.

## Interrupted or uncertain run

Rerun the same command with **same name and unchanged file** to observe existing work;
do not rename/edit input. Tool interruption does not cancel/terminate. AWS name
retention bounds observation, not a permanent receipt store. Success also needs AWS
readback of `TERMINATED`. Use [recovery](operations.md#failure-and-recovery), not a new Job.
