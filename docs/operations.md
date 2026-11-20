# Operations

## Operating envelope
Operator-led PoC, not a production scheduler or untrusted-code service. Jobs publish
and automatically merge. Deployment, inference, and GitHub writes each need separate
authorization; code/local simulations do not establish deployment health.

- Keep one dispatcher invocation at a time: claims are unconditional/non-atomic;
  infrastructure does not enforce a global lock.
- Queue must fit the first base-table query page (1 MB evaluated data), including
  completed entries. Strong consistency/filtering does not supply pagination.
- No overlapping direct tests: quiesce ingress and confirm queue state yourself.
  Live-tool idle checks cover workflows/VMs, not queue emptiness.
- Repository/scripts are trusted with credentials and Docker. GitHub signature
  authenticates delivery, not issue-author authority to spend money or merge.
- No delivery deduplication: redelivery can create another billable Job. No automatic
  failure release, skip, reset, whole-Job retry, or conflict repair exists.

## Startup dependencies and ordering

Local setup/checks precede live action. Artifact storage precedes source publishing/
image build; ready/validate hooks precede activation. Privately populate GitHub token,
confirm scripts/merge policy, then deploy workflow with verified current-source active
image and private webhook signing parameter. First creation requires a separate private
parameter step: [deployment order](live-running.md#deployment-order). Enable ingress only
after readiness/approval. On resume supervisor starts Docker; worker waits up to 45 seconds.

## Configuration and trust surfaces

| Surface | Settings / source of authority |
| --- | --- |
| Operator | `AWS_ACCOUNT_ID`, `AWS_REGION`, `AWS_PROFILE` or `--profile`; [tools](../src/tools/live.py) check STS account. |
| Image authorization | `AuthorizedRepository`, `PrTargetBranch` default to demo repository/`main`; [image stack](../src/infra/image_stack.py). |
| Runtime/ingress | `AUTHORIZED_REPOSITORY`, `PR_TARGET_BRANCH`, `GITHUB_SECRET_ARN`; ingress also `JOB_TABLE_NAME`, dispatcher `STATE_MACHINE_ARN`; [image stack](../src/infra/image_stack.py), [ingress](../src/infra/ingress.py). |
| Signing | Stack `WebhookSigningSecret` becomes receiver `WEBHOOK_SECRET`, matching GitHub; [ingress](../src/infra/ingress.py). |
| Image pin | Explicit major.minor `ImageVersion`, exact-source verification; [stack](../src/infra/workflow_stack.py), [guard](../src/tools/verify_image.py). |
| Model/sandbox | Provider/model, workspace-write, network, no interactive approvals, disabled web search, inherited subprocess environment; [policy](../image/managed_config.toml). |
| Tools/skills | ARM64, Python 3.13, pinned SDK/tools, explicit bundle; [Dockerfile](../image/Dockerfile), [skills](factory-skills.md). |
| Local-only endpoints | `LOCAL_AWS_ENDPOINT`/`LOCAL_GITHUB_ENDPOINT` only as fixed paired emulator addresses, not live overrides; [config](../src/utils/job_utils.py), [Compose](../compose.floci.yaml). |

Job cannot choose authorization, target, model, secret, or role. Scripts run outside
Codex sandbox with token/runtime-role access. `factory` Docker socket access is root-
equivalent inside VM; root-owned policy/skills do not defend against malicious scripts.
Review is read-only by instruction/Git checks, not OS enforcement: managed workspace-
write overrides CLI sandbox selection. Persistent changes are detected, temporary
edits/ignored files are not. Full gates/trust limits: [contracts](contracts.md).

## Logging and monitoring

- **Stack outputs:** `FactoryImage` exposes image ARN/version, role, log group, secret;
  `FactoryWorkflow` exposes workflow, pin, connection, receiver, queue.
- **Queue:** `software-factory-poc-jobs` holds receipt order/blocker, not workflow ARN,
  PR, failure reason, or completion time; correlate composite key with restricted inputs.
- **Workflow:** `software-factory-poc` history shows launch/polls/cleanup/completion.
  Normal final output has VM ID/status/termination only; history can contain proxy
  tokens/task content. Never paste raw history publicly.
- **Logs:** `/aws/lambda-microvms/software-factory-poc` has available lifecycle/stage,
  review/head, and publication/merge output. Ingress has separate retained groups in
  [configuration](../src/infra/ingress.py). Dispatcher logs safe stage/error types;
  receiver suppresses raw causes. Inspect IAM, secrets, GitHub/target, queue access.

Discovered AWS/GitHub credentials are registered for redaction; arbitrary sensitive
task/repository output is not guaranteed safe. Restrict logs/history. No dashboard,
alert policy, durable evidence archive, or queue-recovery automation is provisioned.

## Failure and recovery

1. Quiesce ingress/direct starts; do not generate a replacement Job.
2. Retain queue key/status, execution name/ARN, VM ID, image version, branch/PR identity.
3. Inspect failed stage/redacted output. Check workflow and VM separately: stopped
   execution is not proof of stopped VM. Inspect exact-head PR before uncertain retries.
4. Confirm AWS `TERMINATED`; only then consider separately reviewed manual queue
   recovery. No documented command automatically releases a blocker.

| Failure | Current behavior / operator action |
| --- | --- |
| Invalid signature/repository/input | Rejected before insert; correct configuration/delivery per [OpenAPI](../openapi.yaml). |
| Receipt baseline/token/queue error | 502; collision preserves existing entry, uncertain insert may have succeeded. Inspect before resubmitting. |
| Baseline preparation/start after claim | Retains `IN_PROGRESS`; confirmed baseline failure starts no workflow, uncertain start may exist. Inspect item/history; never fall back/redispatch automatically. |
| Setup/verification/invalid review/exhaustion | Terminal worker error; normal cleanup retains claim. Inspect output; separately approve repairs outside failed run. |
| Publication/merge ambiguity/denial | Inspect existing exact-head PR/target/access/protection, never duplicate publication or bypass policy. Independently confirmed matching merge can resolve lost response. |
| Launch failure without known VM ID | No termination request; launch may be uncertain. Inspect restricted AWS/history, recover identifier; lifespan is fallback. |
| Normal post-launch failure | Requests/checks termination, retains blocker. Confirm VM lifecycle. |
| Cleanup request/readback/unexpected state | Cleanup unconfirmed, VM ID retained. Recover only with authorization; acknowledgement is not termination. |
| Timeout/manual `StopExecution` | Bypasses normal cleanup. Inspect VM and arrange authorized termination; lifespan is fallback. |
| Completion-write failure | Merge/termination may have succeeded but claim still blocks. Correlate authorities; never rerun merged work. |

Workflow timeout is 28 minutes; VM lifespan 30. Startup/termination checks wait five
seconds, worker polls ten: not cleanup guarantees. Interrupted direct observation does
not terminate; resume same name/input: [instructions](running.md#interrupted-or-uncertain-run).

## Meaning of success and verification limits

Worker `ok` means independent verification, fresh candidate-bound PASS, identity/
cleanliness/nonempty/ancestry checks, and confirmed matching GitHub MERGED PR.
Queue `COMPLETED` also requires confirmed VM termination and successful completion write.
AI review/tests do not prove correctness/coverage. GitHub is merge authority; worker
checks neither merge parents/actual method nor later target rewrites. GitHub owns checks;
having no required checks is allowed; no factory-required human review is added. Local tests/preflight/
emulator do not prove live provider behavior, protection, availability, or safe concurrency.
