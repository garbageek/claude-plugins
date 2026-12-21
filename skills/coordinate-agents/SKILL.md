---
name: coordinate-agents
description: Coordinate authorized engineering work across a lead, fresh implementation workers, and independent reviewers. Use for explicit multi-agent or delegated implementation/review requests, splitting accepted milestones between agents, or continuing an active coordinated run. Not for ordinary planning, prompt authoring, simple edits, or read-only reviews that do not request delegation.
---

# Coordinate Engineering Agents

Read and apply [the delivery contract](../../references/delivery-contract.md)
within the requested scope. This skill owns execution coordination, not
architecture, code-review criteria, audit state, or full session handover. It
supplies instructions, not an agent runtime or permission to spawn processes.

## Select the execution route

- Keep the lead responsible for user intent, design decisions, acceptance
  criteria, integration, verification, and delivery. Resolve consequential
  ambiguity before freezing a work order. For actual design or planning, use
  [architect](../architect/SKILL.md) in its requested mode; do not invent a
  separate SPEC or approval gate.
- Delegate bounded work where an independent session adds value, such as
  implementation from an accepted design, a reproducible fix, parallel
  exploration, or independent review. Keep trivial single-owner changes and
  decisions requiring the lead's context inline unless delegation is explicitly
  required. Do not delegate merely to increase the agent count.
- Discover actual native subagent/session capabilities and applicable user and
  host rules. Delegation must be permitted. Use available native child agents,
  or an authorized separate session with access to the target. Never claim
  separate execution from role names, skill loading, or simulated dialogue.
  If unavailable, carry out permitted work directly and disclose the limitation;
  a same-session review is not independent. If independence is a required gate,
  leave that gate unverified and arrange an authorized handoff when possible.
- Do not change host configuration, install agent profiles, start background
  jobs, enable a paid provider, or publish changes just because this skill
  loaded. Preserve the requested branch, PR, filesystem, and action boundaries.

## Prepare a self-contained work order

Inspect the selected project, instructions, current revision, and accepted
requirements before dispatch. Each order gets one objective and a bounded
deliverable. Do not rely on earlier messages, another agent's memory, or
inaccessible files. Supply verified paths/references; if the required source
cannot be read, identify the missing input instead of inventing it.

Use this compact shape for each order; include extra context only where it
changes execution:

1. **Objective and role:** requested behavior/result; implement, investigate,
   or review. Include the relevant accepted decisions and exact scope.
2. **Target and baseline:** accessible repository/workspace, branch and exact
   revision or read-only snapshot, entry points, applicable instructions, and
   any in-flight changes that must be preserved.
3. **Ownership and boundaries:** owned files/components or read-only scope;
   dependencies, integration contracts, non-goals, prohibited actions, allowed
   tools, and any model/time/cost limits. State where the result must be saved.
4. **Acceptance and proof:** original criterion IDs where present, expected
   results, and permitted concrete verification steps/commands. Separate
   structural checks from runtime evidence. Apply the delivery contract's
   verification policy, including running relevant existing tests and required
   suites and minimal repairs to existing tests within the assigned write scope.
   Never weaken acceptance criteria to make an order easier.
5. **Output:** status (completed, blocked, or incomplete), exact revision or
   changed paths/artifact, criterion-by-criterion observed evidence, failures,
   remaining gaps and dependencies; for review, findings and coverage limits.
6. **Stop boundary:** complete exactly this order; do not start a follow-on
   task. If a hard constraint cannot be satisfied after reasonable in-scope
   attempts, stop that approach and return exact evidence, remaining scope and
   the decision or prerequisite needed. Never hide the problem by weakening
   a gate or making an unrelated workaround.

The stop report is useful evidence, not successful implementation. The lead
must reassess it, change approach within scope when possible, and continue
independent feasible work under the delivery contract.

## Dispatch and integrate

Start a fresh worker for each new independent work order with the complete
context above, even when another worker completed a related milestone. Continue
an existing worker session only to finish or repair the same order, after
checking its current state and baseline. Reissue updated context when a
dependency, requirement, or target revision changes; do not reuse stale
acceptance criteria. Before work, each worker or reviewer must verify its actual
checkout or snapshot against the assigned baseline/candidate, including relevant
uncommitted changes; a host-created worktree may start at a different revision.

For parallel work, give writers disjoint ownership and a defined integration
order, or isolate them in separate authorized workspaces/branches when supported.
A shared workspace is not isolation. Do not let workers edit the same
uncoordinated files, write into an unknown working tree, or overwrite unrelated
changes. Serialize dependent edits if isolation or reliable merging is not
available. Read-only explorations can run in parallel against the same baseline
without ownership of implementation changes.

Wait for needed results, inspect their actual changes and evidence, and
integrate only changes consistent with the shared product contract. Preserve
useful partial work without marking the order complete. Workers report partial
work rather than advancing the next milestone on their own. Reconcile findings and integration conflicts against the live target,
not the worker's description. Recheck the integrated result, including affected
consumers and unresolved requirements.

## Independent review and verification

For authorized review, give a fresh reviewer the actual baseline and integrated
candidate revision/diff, original requirements, relevant context, expected
coverage, and requested severity. The reviewer chooses the investigative method;
use [deep-review](../deep-review/SKILL.md) for its evidence and finding contract.
The reviewer must not implement or edit the candidate. If live checks require
unavailable tools, access, or permission, record the exact coverage gap instead
of claiming a clean result. A reviewer can be a separate native child or
independent session, but never the candidate's implementer under another name.
Use fresh reviewer context, not a fork of the implementation conversation.
Provide requirements and evidence, not the implementer's conclusions as expected
answers. Record the actual reviewer/session identity and reviewed commit or
exact candidate snapshot, including relevant uncommitted changes.

If work belongs to an existing audit ticket, use
[audit-verification](../audit-verification/SKILL.md) for the independent verdict
and its existing gates; this skill does not initialize tickets or replace the
audit lifecycle. For UI work, verify the actual affected routes and relevant
device sizes using available tools and the user's constraints; screenshots
alone do not prove interactions succeed.

The lead validates every actionable finding against the current source and
requirements. Repair confirmed defects within authorized scope, and record why
unsupported findings or disproportionate suggestions were declined. Recheck
affected behavior and the revised diff after fixes. When independent
verification is required, obtain coverage of the final affected revision from
an eligible independent reviewer; never reuse a verdict on stale source.
Do not rerun a complete review merely to chase a more favorable opinion.
The lead remains responsible for final acceptance evidence and actual delivery.

## Select models proportionally

Honor the user's model, reasoning, provider, and budget choices first and keep
current host defaults unless a different selection is authorized and supported.
Check current model/tool availability instead of hardcoding model generations,
service tiers, CLI flags, or pricing in a reusable workflow.

| Work | Prefer when selectable within the authorized limits |
|---|---|
| Mechanical edits, bounded extraction, read-only discovery | Fast capable model with lower reasoning effort |
| Routine multi-file implementation and focused review | General coding model with enough reasoning for the contract |
| Architecture, difficult diagnosis, consequential integration or verification | Strong reasoning model with effort proportional to complexity |

Do not down-route a task that requires capabilities or context the selected
model lacks, or treat cost/latency marketing as measured evidence. Escalate
when a real failure or task complexity warrants it. If selectable models or
reasoning levels are unavailable, use the host's permitted model and report
material limitations. Long-running/persistent execution is optional only
when actually supported and authorized with a bounded scope and budget; time
available is not evidence that the task completes.

## Checkpoint and resume

For a run that spans multiple milestones, record the updated objective, frozen
criteria, current target/revision, completed and active orders, artifacts,
observed verification, blockers and next action in the current session,
host-native task state or existing authorized working record at meaningful
milestones and before an interruption or context switch. Keep it current as
decisions change. Do not require new project state, progress or definition-of-done
files. Use a new persistent record only for an authorized handoff when necessary;
choose a recipient-accessible location and verify its saved contents.

For an explicit context transfer or session switch requiring a full portable
checkpoint, use [uncompromising-handover](../uncompromising-handover/SKILL.md)
and its publication/readback contract. Before resuming, reread the authoritative
requirements and inspect actual workspace changes, revisions, available agent
results, and verified criteria. Reconcile drift, avoid replaying completed
orders or failed approaches, and execute the next unfinished step. A checkpoint
or worker report is not the final product or proof of runtime success.

## Closeout

Report the delivered result and target revision/artifact, criteria and observed
proof, independent-review disposition (including final reviewed revision), and
anything blocked, incomplete, or unverified. Do not claim independently verified
completion when the required reviewer or evidence was unavailable.

## Audit delivery

Freeze the authorized set for this run. Assign disjoint ownership, capture material changes and reconcile
selection again before publishing. A role completing its step does not complete the originating request.
After integration verify actual cross-component journeys on the delivered branch, diff or repacked archive.
Reconcile every original requirement, accepted improvement and retained finding, including new regressions
and unresolved evidence. Keep self-checks distinct. For recurring work include the inspected source range,
conditions and prior report identity. Carry forward unresolved obligations and challenge old conclusions.
