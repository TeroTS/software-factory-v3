# Job records and evidence

## Purpose and scope

Canonical, storage-neutral records for a Job, its queue entry, and completion
evidence. These describe current semantics, not a new database or audit store.
Exact HTTP/Job shapes: [OpenAPI](../openapi.yaml). Physical queue/script mappings:
[contracts](contracts.md). Execution context: [architecture](architecture.md).

## Shared conventions

- **Identity:** Job payload has no standalone ID. Queue identity is its enqueue key;
  direct identity is the operator execution name/ARN. Equal payloads need not be
  the same submission; duplicate deliveries can create duplicate billable Jobs.
- **Repository/commits:** exact authorized `owner/name`; full 40-character hexadecimal
  baseline SHA; unique `factory/task-<random>` branch and reviewed commit identify
  the candidate. PR target is deployment configuration, never a Job field.
- **Audit:** enqueue identity records UTC receipt time to microseconds, not start/
  completion time. AWS owns execution history/VM IDs; GitHub owns PR number/state/
  merge time. No unified Job audit record or persisted queue execution-ARN field exists.
- **Authority:** queue owns eligibility, execution owns progress, Git and validated
  review own candidate checks, GitHub owns merge reports, AWS owns termination.
- **Updates/deletion:** receipt inserts without replacement; dispatch changes status
  and baseline; successful cleanup completes. No application deletion, TTL, automatic
  reset, or retry path. Workspace/review evidence may vanish on VM termination.
- **Visibility:** no credentials in Jobs, but task/repository content can be sensitive.
  Queue, execution history, findings, and logs are operator-restricted. Status has
  only one status value; accessing it through the AWS proxy requires authentication.

## Authoritative records

Logical record families are not all durably stored by the factory.

| Record | Purpose / owner | Required information | Optional information / lifecycle |
| --- | --- | --- | --- |
| Job | Requested work; receiver/operator creates, worker validates. | `repository`, `baseSha`, nonblank `task`; serialized worker payload at most 16 KiB UTF-8. | No optional fields. Queued baseline changes on claim; direct baseline remains supplied. |
| Queue entry | Receipt order/eligibility; receiver inserts, dispatcher claims, workflow completes. | Enqueue identity/time, status, exactly one Job. | `PENDING` → `IN_PROGRESS` → `COMPLETED`. Notification filters accept `FAILED`, but current failure paths do not emit it. |
| Workflow execution | One submission's orchestration; AWS owns identity/history. | Execution name/ARN, exactly one Job, lifecycle state. | Queue reference only for queued runs; VM identity/endpoint after launch, internal proxy auth/outcomes during execution. Direct tool retains operator name. |
| Candidate | Verified local change; worker owns branch/commit. | Authorized repository, pinned baseline, unique branch, committed head after implementation. | Repair changes head. Only a nonempty descendant change and clean workspace can pass. |
| Review result | Decision for one exact head; reviewer supplies, worker validates. | `candidateHead`, `verdict`, `findings`; findings require `axis`, `location`, `problem`, `correction`. | No optional fields. `PASS` has no findings; `FAIL` has at least one; axis is `Standards`/`Spec`, text nonblank. Temporary, not a durable registry. |
| Pull request | Published candidate/merge authority; GitHub owns it. | Repository, positive number, task branch, head SHA, target, state, cross-repository flag. | `mergedAt` absent/null before merge, nonempty for accepted merged evidence. Factory accepts one same-repository matching PR. |
| VM lifecycle | Runtime existence/cleanup; AWS owns it. | VM ID and service lifecycle state once launch is known. | Endpoint/version metadata after launch; terminate acknowledgement does not prove `TERMINATED`. |

Authoritative validators: [review](../src/worker/review.py) and
[candidate/PR gates](../src/worker/task.py); this table describes their semantics.

## Relationship rules

- Queue entry contains exactly one Job; direct Job has no queue entry. Equal
  payloads can belong to distinct entries/executions.
- Intended cardinality is one execution per claimed entry and one VM per execution.
  Non-atomic claims do not enforce it concurrently. Failed/uncertain starts can
  leave claims without confirmed executions; launch can fail without a known VM ID.
- Execution reviews one candidate at a time, with up to three review results over
  repaired heads. PASS authorizes only its exact unchanged head.
- Publication/merge must bind the same repository, task branch, target, reviewed
  head, and single PR. Deleted source ref after merge is accepted only with the
  matching merged PR head; a changed surviving source ref is rejected.
- Independently confirmed merged worker success **and** confirmed termination
  permit completion of the referenced entry. Direct executions never update queue state.

## Constraint rules

- Queue timestamp identity is unique within its queue partition. Collision rejects
  without replacement or retry. Receipt does not deduplicate GitHub delivery IDs.
- At most one active Job is an **operator invariant**, not an atomic constraint:
  single dispatcher, queue fitting the first query page, no overlapping direct tests.
- Receipt baseline is provisional for queued work. Persist current configured-target
  SHA on the claimed entry before startup; never fall back or rewrite other entries.
- Review PASS, script exit zero, PR creation, merge command exit, and terminate
  request each prove only their own boundary result, not completed Job state.
- Tokens, signing secrets, AWS credentials, and proxy tokens are not Job/queue or
  status fields. Restricted workflow internals/history may contain proxy credentials;
  final workflow output excludes them.

## Derived projections

| Projection | Authoritative inputs | Rebuildability / visibility |
| --- | --- | --- |
| Dispatch decision | Current enqueue-ordered entries. | Recomputed on notification with strongly consistent, ascending one-page reads; may miss later entries. No durable scheduler record. Operator only. |
| `/status` | Supervisor worker process/sticky terminal state. | `pending`/`ok`/`error`; `ok` follows exit zero after merge gate, not cleanup. In-memory, not reconstructible after VM deletion; authenticated proxy access. |
| Terminal workflow result | Recorded worker outcome and confirmed termination. | Normal result: VM ID, `ok`/`error`, `TERMINATED`; failures may expose only safe failure metadata. Execution/history retention governs availability. Operator only. |
| Verification/evidence summary | Stage output, validated review, GitHub PR, execution history, VM readback. | Direct tool recomputes from retained evidence; logs may be unavailable. No permanent report store. PR Summary/Evidence is agent-authored, not independent authority. |

`COMPLETED` is a persisted release decision, not a live GitHub view; later target
history rewrites do not automatically change it.

## Mapping notes for implementers

Keep physical keys and timestamp encoding in [contracts](contracts.md), not the
portable model. Implementations must preserve conditional non-replacing receipt,
deterministic order, exact claimed-entry baseline updates, queue-reference separation
from worker payload, and completion only after both authorities confirm success.
Do not silently add retry/release/deduplication behavior or claim atomic serialization
without implementing/testing it. Extra retention/audit persistence requires a design decision.
