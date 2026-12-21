---
name: audit-verification
description: "Verify each original obligation on the current resolution. Distinguish independent PASS, disclosed self-check and blocked observation."
tags: [audit, verification, validate, verdict, evidence]
---

# Audit Verification

Read and apply [the delivery contract](../../references/delivery-contract.md) within this skill's scope and authorization.

Read the [runtime invocation contract](../../docs/audit/CONTRACT.md#1-canonical-runtime-invocation) first. Use the bundled Python CLI after resolving `AUDIT_PLUGIN_ROOT` and `AUDIT_PROJECT_DIR` as described there. A separately configured `audit_*` MCP server is an optional equivalent with an explicit absolute `root`.

Purpose: independently verify resolved tickets against the original acceptance criteria and current code state.

If this agent/session implemented the fix, hand verification to a fresh native
subagent or another session with this skill, the project root, ticket IDs, fix
revision, and original criteria. Do not treat switching the role name as
independent verification. If no independent reviewer is available and policy permits self-check, disclose the reason via
`--self-check`, supply complete results and the actual identity. This closes self-checked work separately
without an independent PASS. If independence is required leave it awaiting review.


Use the shared [resolution proof guide](../../docs/audit/references/resolution-proof.md) to separate proposed checks, observed results, and verdicts, including whether corrected source is active in the relevant running instance. Keep the existing acceptance gates and user-authorized validation scope; do not generate tests or restart services implicitly.

## First move from empty context

```bash
python3 "${AUDIT_PLUGIN_ROOT}/scripts/audit.py" --root "${AUDIT_PROJECT_DIR}" doctor
python3 "${AUDIT_PLUGIN_ROOT}/scripts/audit.py" --root "${AUDIT_PROJECT_DIR}" next --for verification --json
```

If the workspace is absent or no ticket is returned, report that state without initializing it. Do not create or resolve tickets. Diagnose malformed records rather than treating a failed queue command as an empty queue.

## PASS flow

```bash
python3 "${AUDIT_PLUGIN_ROOT}/scripts/audit.py" --root "${AUDIT_PROJECT_DIR}" show 001
# inspect code and evidence independently
python3 "${AUDIT_PLUGIN_ROOT}/scripts/audit.py" --root "${AUDIT_PROJECT_DIR}" verify 001   --status PASS   --resolution-id "$CYCLE" --reviewer "$REVIEWER_ID" --verified-commit HEAD   --criterion "AC1: pass - null-user payload returns typed validation error"   --evidence "Manual reproducer no longer fails"   --test "manual reproducer: pass"   --verdict "All acceptance criteria satisfied"   --as audit-verification   --json
```

Repeat `--criterion` once per single-line result using the original unique AC IDs. Evidence, the executed check/result, and the verdict must be meaningful in the active record; placeholder text or quoted examples do not satisfy PASS. Use BLOCKED for missing observations. PARTIAL and FAIL require observed defects. Do not replace an existing verification file with the reference template.

## Allowed actions

- read ticket, verification record, code, and resolution evidence;
- run independent checks/commands needed to validate the result;
- set `PASS`, `PARTIAL`, `FAIL`, `REGRESS`, `BLOCKED`, `WONTFIX`, or `INVALID` through `python3 "${AUDIT_PLUGIN_ROOT}/scripts/audit.py" --root "${AUDIT_PROJECT_DIR}" verify`.

## Forbidden actions

- do not edit implementation code;
- do not perform resolution work;
- do not mark `PASS` without criterion evidence and a verified candidate;
- do not invent missing acceptance criteria.

## Evidence and handoff

Use [deep review](../deep-review/SKILL.md) against the original obligation on the assigned candidate.
Read the cycle and target before checking. Compare content before and after, including uncommitted inputs.
For an archive use --verified-target. Supply an integration observation for a descendant. Return one fresh
evidence set per ticket even for shared fixes. On a stale result re-read and recheck. Identify failed
criteria with their actual outcomes. A partial fix needs both proven and outstanding behavior.
Resume a blocked observation with the latest record hash and reason. Never authorize an edit solely
because a check was unavailable. Distinguish self-checked work from independent verdicts in every report.

## Stop condition

Stop after writing the independent verdict and summarize the reason.
