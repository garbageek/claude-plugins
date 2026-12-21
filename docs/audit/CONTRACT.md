# Audit Ticket Workflow Contract

This document defines the canonical behavioral contract shared by the audit-ticket skills, agents, CLI, and MCP server. All operational references must derive from this file instead of duplicating status tables or lifecycle rules.

---

## 1. Canonical Runtime Invocation

The bundled Python CLI is the default audit runtime in Claude Code and Codex.
An `audit_*` MCP server is available only when registered separately by the
operator; pass the absolute target project directory as `root` on each MCP call.
Initialize audit state only when ticket-lifecycle work is requested;
`deep-review` and `feature-scattering` remain read-only by default.

The canonical implementation is `scripts/audit.py` inside the installed plugin.
Do not assume an `audit` executable is on `PATH`, install a project-local copy,
or implement lifecycle transitions by editing Markdown.

### Resolve the installed plugin and the target project separately

Before using the CLI, determine the actual installed path from this loaded skill
or contract: the plugin directory contains `scripts/audit.py` and
`.claude-plugin/plugin.json`. Set `AUDIT_PLUGIN_ROOT` to that absolute directory
and `AUDIT_PROJECT_DIR` to the absolute project being audited. Reuse host-provided
paths only when they identify these same directories. Do not assume variables
for an optional MCP process also exist in an ordinary agent shell, and do not use
the plugin cache or the shell's incidental working directory as the project.

For a skill under `skills/<name>/SKILL.md`, the plugin root is two directories
above the skill directory. For a clone, it is the repository root containing `skills/` and `scripts/audit.py`.

```bash
export AUDIT_PLUGIN_ROOT="/absolute/installed/artur-plugins"
export AUDIT_PROJECT_DIR="/absolute/target/project"
python3 "${AUDIT_PLUGIN_ROOT}/scripts/audit.py" --root "${AUDIT_PROJECT_DIR}" <command>
```

Replace the example paths with observed paths. Include the assignments in the
same shell invocation when the host does not preserve environment variables
between calls. This is invocation setup, not a second runtime or an installed
wrapper.

### Hosted resource-only execution

A hosted skill reader may expose resources without mounting the installed plugin
on a filesystem. For authorized audit CLI work, read the actual skill-local
`scripts/audit.py` resource and use it only if the host supports materializing
its exact bytes and executing Python against the intended project. The audit
setup below applies only to consumers that actually run the audit CLI; a
read-only feature-scattering task skips it. Set `AUDIT_CLI` to the observed absolute
script path, outside the target project, and `AUDIT_PROJECT_DIR` to the observed
absolute project directory. Do not infer either from the current working
directory or a resource identifier. The same CLI accepts the same explicit
`--root` and commands. For example, after resolving the real paths:

```bash
export AUDIT_CLI="/absolute/materialized/audit.py"
export AUDIT_PROJECT_DIR="/absolute/target/project"
python3 "${AUDIT_CLI}" --root "${AUDIT_PROJECT_DIR}" <command>
```

For feature-scattering, resolve only its own `scripts/scatter_scan.py` resource
as `SCATTER_CLI` and use its existing read-only CLI. For authorized ticket work,
load the audit-discovery skill separately. For deep-review, resolve the audit
runtime only when ticket recording was explicitly requested.

A separately configured and actually available `audit_*` MCP connector is an
equivalent route with an explicit absolute project `root`. If neither a usable
CLI/project filesystem nor an equivalent connector is available, state the
missing prerequisite, do not invent execution or edit ticket Markdown to
simulate lifecycle transitions, and continue any permitted read-only analysis.
Never initialize another project or write working state into the plugin/helper
directory. Independent verification requires a genuinely separate reviewer or
session, not a role label in the resolver's session.

### Host integration

- Claude loads the shared `skills/` and `agents/`; no `.mcp.json` or hooks are
  installed. Python CLI operations are invoked only for requested audit work.
- Codex uses `.codex-plugin/plugin.json` to select the same `skills/`. No bundled
  MCP server or lifecycle hooks are registered.
- `mcp/audit_mcp_server.py` and `mcp/codex.json` remain available for manual
  opt-in. MCP calls always require an explicit absolute project `root`.
- Init/status/next are shared skills, not duplicate platform command files.
  `audit-status` and `audit-next` remain read-only when no audit tree exists.
  `audit_init` and `audit_create` retain their explicit initialization behavior.
- `agents/*.md` are Claude role definitions. In Codex, delegate an independent
  verifier using the absolute verification skill path, target project, ticket IDs,
  fix revision, original acceptance criteria and available evidence. If fresh
  delegation is unavailable, hand off to a separate session/reviewer; a resolver
  cannot establish independence merely by changing role labels.

Role arguments enforce transitions for operations submitted to MCP/CLI; they
are not agent-identity authentication. Direct Markdown edits bypass these checks
and must be diagnosed explicitly. Skills do not enforce host-level tool allowlists
in Codex.

Platform references: [OpenAI packaging](https://developers.openai.com/plugins/build/plugins),
[Codex subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents),
and [portable MCP launch rules](https://agent-plugins.org/specification#stdio).

---

## 2. Canonical Status Enum

Persisted statuses:

```text
DRAFT                    # incomplete ticket; not eligible for resolution
OPEN                     # evidence-ready ticket accepted for resolution
READY_FOR_VERIFICATION   # fix implemented; independent verification pending
PASS                     # independently verified complete
PARTIAL                  # some criteria met; remaining work exists
FAIL                     # fix missing, incorrect, or insufficient
REGRESS                  # previously passing behavior broke again
BLOCKED                  # cannot proceed due dependency/access/context
WONTFIX                  # deliberate decision not to fix
INVALID                  # original ticket wrong, obsolete, or duplicate
```

Derived display-only state:

```text
UNVERIFIED               # no paired verification file exists; never persisted
```

---

## 3. Role Ownership

Every status-changing command must pass `--as <actor>`. Unknown or missing actors are rejected.

| Actor | May set statuses |
|-------|------------------|
| `audit-discovery` | `DRAFT`, `OPEN` |
| `audit-resolution` | `READY_FOR_VERIFICATION`, `BLOCKED`, `WONTFIX` |
| `audit-verification` | `PASS`, `PARTIAL`, `FAIL`, `REGRESS`, `BLOCKED`, `WONTFIX`, `INVALID` |

Core rule: `audit-resolution` must never write `PASS`.

`audit-triage` is intentionally not a lifecycle actor. Triage commands may update scheduling and dependency metadata, but they must not gain lifecycle-status write permission by being added to the actor map for symmetry.

---

## 4. State Machine

A transition must satisfy both the current-state transition table and actor ownership.

| Current | Allowed next statuses |
|---------|------------------------|
| `DRAFT` | `OPEN`, `INVALID` |
| `OPEN` | `READY_FOR_VERIFICATION`, `BLOCKED`, `WONTFIX`, `INVALID` |
| `READY_FOR_VERIFICATION` | `PASS`, `PARTIAL`, `FAIL`, `BLOCKED`, `WONTFIX`, `INVALID` |
| `PARTIAL` | `READY_FOR_VERIFICATION`, `PASS`, `FAIL`, `BLOCKED`, `WONTFIX`, `INVALID` |
| `FAIL` | `READY_FOR_VERIFICATION`, `WONTFIX`, `INVALID`, `BLOCKED` |
| `REGRESS` | `READY_FOR_VERIFICATION`, `PASS`, `PARTIAL`, `FAIL`, `BLOCKED`, `WONTFIX`, `INVALID` |
| `BLOCKED` | Explicit resume of interrupted stage, `WONTFIX`, `INVALID` |
| `PASS` | `REGRESS`, new resolution for stale proof |
| `WONTFIX` | `OPEN` |
| `INVALID` | `OPEN` |

The canonical runtime must expose this exact matrix. Changes to statuses, actors, transitions, or filename parsing are made once in `scripts/audit.py`; MCP invokes that runtime instead of maintaining mirrored lifecycle implementations.

---

## 5. Evidence Gates

### `DRAFT → OPEN`

`OPEN` requires real, non-placeholder content in:

- `## Description`
- `## Evidence`
- `## Acceptance Criteria`
- `## Suggested Verification`

Incomplete tickets stay `DRAFT` and are excluded from `audit_next(for_role="resolution")` or the CLI equivalent.

Placeholder content includes HTML comments, `TODO`, empty list/checklist items, and brace placeholders such as `{description}` or `{path/to/file.py}`. Acceptance criteria have unique AC IDs; the creator preserves explicit IDs and allocates unused IDs for unnumbered criteria. Duplicate IDs are rejected, not overwritten.

Every declared ID needs a meaningful definition. Duplicate active headings and repeated
metadata keys are ambiguous. Quote embedded headings or use a closed code fence.
Changing an obligation invalidates its proof even when its AC number stays the same.

### Registering a candidate

The CLI command `target` returns a content fingerprint. Capture it before and after checking.
Use the same project-relative --scope throughout. It includes paths, file content,
executable bits and symlink targets including untracked files, excluding .git and
the root audit store. Use an isolated unpacked archive to identify its actual inputs.
Record the original artifact identity in the evidence. Keep generated output outside scope. If that is impractical, pass the same
`--generated '["build/cache","report.tmp"]'` on target and resolve. These exact paths
are relative to scope. Use a content target when the checkout is dirty. Verification
inherits the registered exclusions. Include all shipped inputs, even if untracked.

Resolve only the commissioned FIX set. Supply --fix-commit HEAD in a clean checkout
or --fix-target with the observed fingerprint, --reviewer with the implementer identity,
--evidence and --test. Each successful resolution issues a fresh resolution_id.
Replacing an existing cycle requires its current --resolution-id. Read it via export,
next or show. Re-read each item after a partial write. History cannot satisfy active gates.

### Checking a candidate

Submit one ticket per verification attempt with --resolution-id, --reviewer, --verified-commit
or --verified-target, fresh --test, --evidence, --verdict and a --criterion per checked ID
such as `AC1: pass - empty list returned`. PASS needs the complete set in one attempt.
The resolver and independent reviewer use distinct identities. Checkouts must match
the identified commit. For a descendant, prove ancestry and supply --integration with
an observation on that integrated revision. Register unrelated candidates separately.
The caller checks the actual delivered artifact and cross-component behavior.

Where independence is not required and no independent reviewer is available, the
implementer may disclose a successful self-check with --self-check and a reason.
The disposition is SELF_CHECKED on a READY record, excluded from normal work.
It never supplies independent PASS. Use next --for verification --reassess for follow-up.

FAIL and REGRESS need a failing observation. REGRESS starts from a previous independent PASS. PARTIAL needs both proven and outstanding
behavior. BLOCKED records a specific obstacle and the previous stage. Resume with
--expected-hash from verification_hash, --reason and the responsible --as role.
Use --replan for a changed implementation requiring an explicit return to OPEN.
A blocked item cannot skip resolution. If the work was invalid or withdrawn use
the appropriate reasoned disposition. Never count unavailable checks as product failures.

## 6. Canonical Verification File Schema

```markdown
# Verification: NNN-CATEGORY-slug

**Original Ticket:** `audit/tickets/NNN-CATEGORY-slug.md`
**Original Category:** `CATEGORY`
**Original Severity:** `critical|high|medium|low`
**Verification Status:** `DRAFT|OPEN|READY_FOR_VERIFICATION|PASS|PARTIAL|FAIL|REGRESS|BLOCKED|WONTFIX|INVALID`
**Format:** `2`
**Resolution Id:** {opaque cycle}
**Obligation Digest:** {criteria and expected behavior}
**Scope:** {relative directory}
**Fix Target:** {content fingerprint}
**Verified Target:** {checked content fingerprint}
**Relied On:** {dependency observations}
**Reviewer:** {identity}
**Review Mode:** {self or independent}
**Resolved Date:** `YYYY-MM-DD` or empty until resolved
**Resolved By:** `audit-resolution` or empty until resolved
**Verified Date:** `YYYY-MM-DD` or empty until independently verified
**Verified By:** `audit-verification` or empty until independently verified
**Fix Commit:** `sha` or empty until resolved
**Verified Commit:** `sha` or empty until independently verified

## Original Issue

## Resolution Evidence

## Criteria Results

## Verification Checklist

## Current State

## Evidence

## Test Verification

## Verdict

## Verification History
```

Record metadata occupies the header before the first `##` section. Body evidence,
fenced examples and status history do not provide missing header values. Read and
update the first matching header field, preserving examples in the body. Empty
header fields must not consume the following line.

Lifecycle gates are enforced by the CLI and its MCP wrapper, not by editor hooks. Use the runtime for lifecycle writes. Section parsing ignores headings inside fenced code and comments; archival preserves quoted proof. Local CLI commands wait up to 10 seconds for a shared/exclusive project lock and stage complete record files before replacing them. Caught I/O failures restore previously replaced files; this is not a process-crash transaction across multiple files.


---

## 7. Canonical Ticket Metadata

Ticket files must use the filename format `{NNN}-{CATEGORY}-{slug}.md` and category enum:

```text
BUG
DEGRADED
LOST
TODO
TEST
CONFIG
SECURITY
CODE-QUALITY
```

Tickets also carry machine-readable fields:

```markdown
**Depends On:** `none` or `003, 007`
**Blocks:** `none` or `012`
**Impact:** `1-5`
**Effort:** `1-5`
**Priority:** `1-25`
**P-level:** `P0|P1|P2|P3`
**Decision:** `PENDING|FIX|DEFER|WONTFIX|DUPLICATE`
**Phase:** `critical-path|quick-wins|feature-parity|backlog|...`
**Fix Group:** `optional-shared-edit-slug`
```

The ticket header owns triage. New decisions start PENDING unless explicitly selected.
OPEN is evidence readiness. A legacy FIX needs explicit confirmation. Select a proven
defect or adopted improvement. A risk requires a confirmed successor. Record reasons for
changed decisions. Use --p-level auto to clear a manual override. Automatic urgency
uses impact 5/4/3/1–2 for P0/P1/P2/P3 or severity when absent. Score is
impact × (6 − effort) within a band. Severity and ID break ties. Phase is descriptive.
Next is a recommendation, never a reservation. Use triage set --owner and --assignment for
explicit assignments. Filter next with those fields. Resolve must match the assigned
owner via --reviewer and the current assignment via --assignment. Related tickets are eligible suggestions,
not authorization. Earlier projections are never scheduling inputs.

### Collection and revisions

Use --origin for an immutable submission ID and --inspected-target for provenance.
Use --classification defect, risk or improvement independently of category.
Repeated identical submissions return the existing ID. Changed payloads require reconciliation.
Use `amend ID --ticket-hash HASH --patch JSON --as audit-discovery` on a draft.
The object may contain description, expected, actual, recommendation, evidence,
suggested_verification, lines, module and criteria (an AC ID to string object).
Use add_criteria with an array of new descriptions to allocate unused IDs. Omitted values are preserved. Add --open to validate and promote in one operation.
Changed accepted obligations require a linked successor and a new verification.

Use `intake --findings JSON` to preview a nonempty array from independent roots,
then --apply to import under one lock. Each object requires origin, title and severity.
Optional fields include category, module, lines, classification, inspected_target,
description, expected, actual, recommendation, suggested_verification, evidence and
criteria (arrays of strings), and depends_on (origin strings). Include source revision,
configuration, uncertainty and reviewer in the observation. Foreign verdicts remain historical.
Never copy independently numbered trees into a shared root.

Similarity is advisory. Retirement requires `dedupe --apply --source 2 --target 1 --mapping '{"AC1":"AC2"}' --reason "same observed obligation" --as audit-verification`.
Every retired definition needs an equivalent retained one. Conflicting obligations stay separate.
References are redirected only after graph validation.

## 8. Dependency Semantics

Canonical edge meaning:

```text
003 blocks 001
```

Meaning: ticket `001` depends on ticket `003` and cannot enter resolution until `003` reaches `PASS`.

Equivalent ticket field:

```markdown
**Depends On:** `003`
```

`deps add` and creation with dependencies validate the prospective graph before writing any ticket. Missing targets, self-links and cycles are errors. `doctor` also reports one-sided edges; waiting on a `FAIL`, `BLOCKED`, `WONTFIX` or `INVALID` prerequisite is a warning, not structural corruption. Only current independent PASS releases a correctness prerequisite.
A changed or regressed prerequisite holds downstream use until reassessment.
Each recorded observation has a separate ID. Rechecking the same prerequisite on the same
revision does not automatically release a dependent built against a different observation.
Use `deps add --kind ordering --reason "independent after initial setup"` only for a completed sequencing requirement that
does not require continuing validity. The default kind is correctness. Remove an obsolete/dangling edge with `deps remove`; removal does not require recreating a missing target.

The edge is recorded on both tickets: `Blocks` on the blocker and `Depends On` on the blocked ticket. `audit_doctor` reports one-sided edges as inconsistent state, and `audit_doctor(fix=true)` synchronizes ticket headers. No dependency report is consulted for scheduling.

---

## 9. Git and Commit Ownership

| Action | Who may do it | Default |
|--------|---------------|---------|
| Implementation commit | `audit-resolution` | Project workflow dependent; never automatic from docs alone. |
| Verification metadata update | `audit-verification` | File write only by default. |
| Audit metadata commit | `audit` CLI | Opt-in via `--git-commit`; checks dirty worktree first. |

`--git-commit` checks the worktree before changing records and fails when it is dirty unless `--allow-dirty` is explicit. Its own subsequent metadata changes do not fail this preflight. The commit includes only the affected audit files; unrelated staged work remains staged. A Git failure after writing records returns non-zero and reports that the records were updated but not committed.

---

## 10. Doctor Fix Semantics

`audit_doctor` (or CLI `doctor`) reports the current audit workflow health.

`audit_doctor(fix=true)` (or CLI `doctor --fix`) may create missing directories or onboarding files, and may write the missing side of one-sided dependency edges. After applying any fix, the user-visible final result must be based on a fresh re-check, not on the pre-fix issue list.

A command may report both the fix attempt and the re-check, but the final issue count must represent the post-fix state. A failed fix remains a failed operation even if a re-check succeeds. Duplicate IDs or mismatched filenames require explicit repair; `doctor --fix` does not guess which record is authoritative.

---

Missing records stay out of execution. Use doctor --fix --restore with an absolute
trusted snapshot project root after confirming provenance and matching identity.
If evidence is lost, doctor --fix --reassess ID creates a PENDING draft for reassessment.
Preserve existing history and unknown fields. Before upgrading writers, retain a restorable
project snapshot including untracked records. Check IDs, criteria, edges and current proof.
Stop old writers, including MCP servers. On rollback preserve newer evidence first and
restore compatible binaries and data together. A baseline contains hashes, not record bodies.

## 11. Machine-Readable Output

When `--json` is passed:

- stdout contains JSON only;
- human output is suppressed;
- failed batch updates return non-zero exit status;
- batch JSON contains per-ID `updated` and `failed` arrays; repeated IDs are processed once;
- an optional `commit_error` describes a metadata commit failure without hiding successful file updates.

MCP tools must return structured JSON text in the MCP content envelope. If the wrapped CLI command emits human text, the MCP layer must normalize it into a JSON object and preserve the raw text in a named field such as `stdout_text`.

MCP validates tool schemas before side effects, requires real booleans, and preserves explicit empty-string updates. Unknown parameters, invalid JSON-RPC requests, and malformed JSON produce errors instead of silently succeeding. Negotiated protocol behavior is retained.

MCP `audit_create` has an explicit cold-start side effect: it initializes the audit tree before ticket creation. The tool result must expose both initialization and creation results, and must not continue to creation if initialization fails.

---

## 12. Reporting Source of Truth

The canonical source of truth is the normalized record produced by:

```bash
python3 "${AUDIT_PLUGIN_ROOT}/scripts/audit.py" --root "${AUDIT_PROJECT_DIR}" export --json
```

Reports and baselines derive from this model rather than re-parsing different subsets independently. Baseline snapshots and semantic comparisons share the same triage fields, including Impact, Effort, Decision, Phase and Fix Group. Named snapshots are not overwritten; comparison selects the latest stored creation time when no tag is supplied. Comparison never initializes an absent workspace.

[Runtime diagnosis patterns](references/runtime-diagnosis-patterns.md) is a maintained operational reference and must be updated when runtime diagnosis behavior changes.

Read exclusion, dependency_holds and diagnostic alongside the recorded status.
Supply --candidate on summary, show --json, next and export to compare target applicability.
Absent stores are distinct from empty queues. Compare product revisions separately
from ticket baselines. MCP tools use the audit_ prefix and snake_case options.
JSON patch, mapping and findings inputs are strings containing JSON. Supply the absolute
project root even on manual server launches. The same validation applies through update.
