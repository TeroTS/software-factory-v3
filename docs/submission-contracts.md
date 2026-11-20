# Submission and queue contracts

AWS-owned interfaces and queue mappings for the PoC. HTTP and shared payload schemas
are defined **only in [OpenAPI](../openapi.yaml)**. Repository execution/gates:
[contracts](contracts.md). Record semantics: [data model](data-model.md).

## Operator → Step Functions: start a job

Operation: AWS [StartExecution](https://docs.aws.amazon.com/step-functions/latest/apireference/API_StartExecution.html)
through CLI/SDK, including the named direct-test tool. Request/reply to AWS, not worker HTTP.

| Request field | Value / meaning |
| --- | --- |
| `stateMachineArn` | Deployed Standard state machine ARN. |
| `name` | Operator execution name, also VM launch client token. |
| `input` | JSON serialization of `openapi.yaml#/components/schemas/WorkflowSubmission`: exactly one Job in an array, not an embedded object. |

Acknowledgement returns `executionArn` (string) and `startDate` (AWS/client timestamp).
It means startup, **not success**. Retry uncertain startup with the **same name and
input**, not a new Job. AWS owns errors; no custom submission-error body exists.

Direct starts retain supplied `baseSha`, have no queue reference, and never write
queue completion. Start only with queue empty/no active Job; accept no webhook Jobs
until the direct VM's termination is confirmed. See [live procedures](live-running.md).

## Dispatcher → Step Functions: start a queued Job

Dispatcher calls the same AWS operation. `input` serializes
`{jobs: [Job], queue: {PK: "JOBS", SK: enqueueTimestamp}}` as JSON. It omits `name`;
AWS chooses it, and workflow uses that name as VM launch client token.

Before startup, dispatcher unconditionally claims the oldest returned pending Job
as `IN_PROGRESS`, resolves the deployment-configured target in the authorized
repository using its configured scoped secret, and persists the exact SHA in that
entry's existing `job.baseSha`. Submission uses the same SHA, unchanged Job shape,
and no rewrite of other pending entries. Resolution/persistence failure starts no
workflow; uncertain startup retains blocker without retry/redispatch.

Workflow keeps queue reference separate from worker payload. Only independently
verified merged success and confirmed termination permit that same composite key
to become `COMPLETED`. Next selection resolves its execution baseline after this
completion, including the preceding merge. Direct testing still uses only `[Job]`.

## Receiver → DynamoDB: accept a queued Job

HTTP `202` acknowledges conditional storage, not startup/completion. Entry fields:

| Field | Mapping |
| --- | --- |
| `PK` | String `JOBS`. |
| `SK` | Timestamp-only string `YYYY-MM-DDTHH:mm:ss.ffffffZ`, UTC receipt time. |
| `status` | Initially `PENDING`. |
| `job` | Existing Job fields; receipt-time `baseSha` is provisional until claim. |

Timestamp collision rejects without replacement/retry. No delivery-ID deduplication.
`NEW_IMAGE` Streams notify dispatcher for `INSERT/PENDING` and
`MODIFY/COMPLETED|FAILED`, based only on new-image status. Each invocation decides
once from current contents: strongly consistent ascending one-page base-table queries
check active Jobs, then select oldest returned pending Job. No evaluated-item limit
of one or pagination is used.

Operator must ensure single dispatcher, queue fitting first query page (1 MB), and
non-overlapping direct tests. These are assumptions, not concurrency guarantees:
claims are non-atomic and one-page reads miss later Jobs. Implementation, verification,
review exhaustion, publication, merge, baseline, startup, workflow, timeout, manual-stop,
and cleanup failures retain `IN_PROGRESS`. Under those assumptions, new enqueues,
duplicates, and unrelated notifications cannot bypass blocker. No automatic retry,
release, reset, skip, or recovery exists.

Queue topology replaces old SQS queues/Pipe: drain accepted work before stack update;
no migration of existing messages is provided.

## Gate 1 submission: Operator → Lambda MicroVMs

Operation: AWS `RunMicrovm` manually instead of Step Functions, through CLI
request/reply. AWS parameters/responses: [launching reference](aws-lambda-microvms/microvms-launching.md#microvms-launching-run).

Supply JSON serialization of `openapi.yaml#/components/schemas/Job` as
`runHookPayload`; AWS-to-worker envelope is
`openapi.yaml#/components/schemas/RunHookRequest`. AWS supplies dynamic `microvmId`
and `endpoint`; acknowledgement is not task success or confirmed termination.

## HTTP source

Signed receiver `/` POST uses its Function URL server in [OpenAPI](../openapi.yaml),
alongside lifecycle/status interfaces. Do not duplicate those schemas here.
