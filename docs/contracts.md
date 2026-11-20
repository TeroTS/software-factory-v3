# Interface contracts

HTTP and shared Job schemas are defined **only in [OpenAPI](../openapi.yaml)**.
AWS submissions, queue storage, and notification mappings:
[submission contracts](submission-contracts.md). See [architecture](architecture.md),
[Job records](data-model.md), and [running](running.md) for context.

## Worker / Codex → authorized target repository: setup and verification

Local executable scripts in the checked-out repository form a request/reply
process boundary. This section is authoritative for ordering and exit results.

### Request

| Caller → operation | Required ordering |
| --- | --- |
| Worker → `./scripts/setup` | From pinned repository root, after checkout, before baseline verification/Codex. |
| Worker → `./scripts/verify` | From pinned repository root, after setup, before Codex. |
| Implementation/repair → `./scripts/verify` | From working repository root; verify within that invocation, return without commit/push/PR/merge. |
| Worker → `./scripts/verify` | Independently after implementation/repair before commit/fresh review; again after PASS before publication. |

No extra Job fields or script-specific JSON payloads. Target scripts own setup,
dependency installation, test commands, and nonzero failure propagation; factory
hardcodes neither language tooling nor calculator acceptance checks. Both scripts
must exist and be executable with suitable interpreter/shebang. Worker executes
each path directly from repository root without a shell wrapper; missing/non-executable
scripts fail explicitly.

### Authorization configuration

Infrastructure supplies these settings, never Job input or cloned repository:

| Setting | Meaning |
| --- | --- |
| `AUTHORIZED_REPOSITORY` | One trusted `owner/name`; exact Job match required. Missing/invalid authorization fails closed before credential retrieval/work. |
| `PR_TARGET_BRANCH` | Nonblank publication/confirmation target; Git validates name before scripts/Codex. Unique task branch must differ. |
| `GITHUB_SECRET_ARN` | Deployment-owned raw GitHub token secret scoped to authorized repository; Job cannot select secret. |

Native image parameters `AuthorizedRepository`/`PrTargetBranch` default to demo
repository/`main`. Changing configuration does not grant token permissions; another
live target requires explicit trust/scoping review and authorized deployment.
Scripts access runtime role/GitHub token outside Codex sandbox. No multi-repository
allowlist/token or Job-supplied authorization is defined.

### Response

Actual process exit `0` means script passed, not correctness/test adequacy. Nonzero
means failure. Available stdout/stderr is retained with secret redaction, never
returned in public status.

### Interface constraints

- **Worker failures:** setup/baseline verification failure prevents agent work;
  independent post-implementation verification failure prevents review/publication.
  These failures are terminal, not whole-Job retries.
- **Agent verification:** implementation diagnoses/repairs/reruns verification within
  its invocation. Validated review FAIL permits repair/fresh review within three
  passes; invalid evidence, reviewer process failure, or exhaustion fails closed
  and leaves queued Job blocking.
- **Stage order:** implement, independent verification, worker local commit, fresh
  review with bounded repair, final independent verification/unchanged-candidate
  check, publication of existing commit, independent gate, fresh authorized merge,
  independent GitHub confirmation. Each agent stage is a distinct ephemeral Codex
  process with explicit canonical skill path. Publication grants no merge permission.
- **Review:** whole committed change from pinned `baseSha`, including staged,
  unstaged/untracked work staged by worker. Fixed schema requires candidate-bound
  PASS/FAIL and findings (Standards/Spec, location, problem, correction), in a fresh
  last-message file outside repository. Missing/malformed/contradictory/invalid
  evidence fails closed. PASS has no findings, FAIL requires findings. Commit,
  branch, and Git-status checks reject persistent reviewer mutation. Managed
  workspace-write overrides CLI read-only selection: read-only is instruction/Git checks.
- **Completion gate:** actual independent verification exit zero, fresh valid PASS,
  nonempty committed baseline descendant, clean workspace, matching reviewed/local/
  remote/PR heads, exactly one matching PR, correct repository/origin/target, and
  merge-commit eligibility. Repository metadata is read here and for final scoped
  access. GitHub enforces protection/checks on non-admin exact-head merge; factory
  does not parse check status or duplicate policy. No required checks is eligible;
  denied/unresolved merge fails closed. Publication/merge cannot edit source or
  replace commit. Request only `gh pr merge <number> --repo <repository> --merge --match-head-commit <verified-head>`:
  no admin/auto/squash/rebase or target pushes.
- **Merged evidence:** independently confirm expected PR reports MERGED, nonempty
  `mergedAt`, matching repository/target/task branch/reviewed head, and final scoped
  access. Inspect ambiguous publication/merge without retrying agent stage or
  duplicating publication; lost response succeeds only with that confirmed PR.
  Auto-merge is insufficient. Deleted source ref after merge is accepted only with
  matching merged PR head; changed surviving ref is rejected. Target may advance;
  its current head need not equal `baseSha`. Failed cleanup still blocks queue completion.
- **PR content:** Summary and Evidence sections state concise changes/reasons,
  supported behavioral checks, actual results, and material verification gaps.
- **Limits:** AI review is heuristic. Git checks miss edits later undone/ignored
  files. Scripts retain credential access. GitHub is merge authority; worker does
  not inspect merge metadata/parents/actual method/current target ancestry or detect
  later rewrites removing merge. No factory-required checks/human review, admin bypass,
  conflict repair, or merge-policy change is added. Local simulation proves neither
  live protection/provider behavior nor correctness/compatibility with target advancement.
- **AWS credentials:** SDK provider chain and SDK/service errors handle missing/
  expired/denied credentials. Worker registers discovered values for redaction,
  exports no CLI credentials, validates neither account/role/expiry nor final rotation.
  Operator/deployment selects intended credentials. Job authorization: [OpenAPI](../openapi.yaml).
