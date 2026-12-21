---
name: audit-discovery
description: "Map a subsystem or repository for a systematic audit, including combined deep review and audit. Select report-only investigation or durable intake before accessing the runtime."
tags: [audit, discovery, ticket, evidence, workflow]
---

# Audit Discovery

Read and apply [the delivery contract](../../references/delivery-contract.md) within this skill's scope and authorization.

Only for durable records, read the [runtime invocation contract](../../docs/audit/CONTRACT.md#1-canonical-runtime-invocation) first. Use the bundled Python CLI after resolving `AUDIT_PLUGIN_ROOT` and `AUDIT_PROJECT_DIR` as described there. A separately configured `audit_*` MCP server is an optional equivalent with an explicit absolute `root`.

Choose breadth independently from persistence. A report-only sweep works without a writable project,
Python or an audit store. Map user outcomes, changed interfaces, actual consumers and failure and recovery paths.
Apply [deep review](../deep-review/SKILL.md) to each relevant path, including absent behavior. A supplied
symptom does not rank unrelated findings. Retain the inspected revision, configuration, scope and explicit gaps.
For earlier reports re-evaluate every finding against the new candidate and look for new regressions.

Send all observations to [triage](../audit-triage/SKILL.md) once. For a report, return the synthesis without
writing project state. For durable work use one authoritative root. Workers in other checkouts return observations
with stable origin IDs, never merge local ticket trees. Preview intake, reconcile references and apply once.
Keep risks, improvements and proven defects distinct. An evidence-ready OPEN ticket starts PENDING.
Use amend with the current ticket hash for incomplete drafts. Preserve rejected material claims with a reason.

## Modes

| Mode | Write audit files? | Behavior |
|---|---:|---|
| Investigate | No | Read code/logs and explain what is known. |
| Report-only sweep | No | Map outcomes, investigate and synthesize coverage. |
| Ticketize | Yes | Create tickets only for evidence-backed findings. |
| Audit sweep | Yes | Systematically inspect, then ticketize concrete findings. |

Choose the mode from the user's request **before** invoking the runtime. A request
to investigate or explain an issue uses Investigate: do not initialize `audit/`,
create/open tickets, or write audit files. Report the findings and uncertainties.
Ticketize and Audit sweep apply when the user requests audit records.

## First move for Ticketize or Audit sweep

Only for requested records, use the Python CLI by default (or equivalent tools if MCP was configured manually):

```bash
python3 "${AUDIT_PLUGIN_ROOT}/scripts/audit.py" --root "${AUDIT_PROJECT_DIR}" init
python3 "${AUDIT_PLUGIN_ROOT}/scripts/audit.py" --root "${AUDIT_PROJECT_DIR}" doctor
python3 "${AUDIT_PLUGIN_ROOT}/scripts/audit.py" --root "${AUDIT_PROJECT_DIR}" summary
```

If `audit/` does not exist, that is normal. Initialize it through the runtime;
do not create the structure by hand. These startup steps do not apply to Investigate.

## Create tickets

Incomplete finding:

```bash
python3 "${AUDIT_PLUGIN_ROOT}/scripts/audit.py" --root "${AUDIT_PROJECT_DIR}" create BUG --title "parse failure on null input" --severity high --module src/parser.py
```

Evidence-ready ticket:

```bash
python3 "${AUDIT_PLUGIN_ROOT}/scripts/audit.py" --root "${AUDIT_PROJECT_DIR}" create BUG   --title "parse failure on null input"   --severity high   --module src/parser.py   --description "Parser crashes when payload.user is null."   --evidence "src/parser.py:42 dereferences payload['user']['id'] without a guard"   --acceptance-criterion "Null user payload returns a typed validation error"   --suggested-verification "Reproduce null-user payload and verify typed validation error"   --open   --json
```

## Allowed actions

- initialize the workflow in Ticketize or Audit sweep;
- create `DRAFT` or `OPEN` tickets in Ticketize or Audit sweep;
- promote evidence-ready `DRAFT` tickets to `OPEN` using `python3 "${AUDIT_PLUGIN_ROOT}/scripts/audit.py" --root "${AUDIT_PROJECT_DIR}" open ... --as audit-discovery`;
- add concrete evidence, acceptance criteria, module/line references, and suggested verification.

## Forbidden actions

- do not implement fixes;
- do not set `READY_FOR_VERIFICATION`;
- do not set `PASS`, `PARTIAL`, `FAIL`, `REGRESS`, `WONTFIX`, or `INVALID` except through the appropriate role;
- do not invent tickets from vague suspicions.

## Stop condition

In Investigate, stop after reporting evidence and uncertainties. In Ticketize or
Audit sweep, stop after tickets are created/opened and hand off to `audit-triage`
or `audit-resolution`.
