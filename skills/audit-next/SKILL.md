---
name: audit-next
description: Find the next eligible ticket for resolution or independent verification in an existing audit workspace. Use for queue selection without changing state.
---

# Select the Next Audit Ticket

Read and apply [the delivery contract](../../references/delivery-contract.md) within this skill's scope and authorization.

Read the [audit invocation contract](../../docs/audit/CONTRACT.md#1-canonical-runtime-invocation).
Resolve the installed plugin and target project separately. Use the bundled
Python CLI after setting `AUDIT_PLUGIN_ROOT` and `AUDIT_PROJECT_DIR` to the
observed paths. A separately configured `audit_*` MCP server is optional and
requires an explicit absolute project `root`. Never create project state in
the installed plugin directory.

Use the requested queue (`resolution` or `verification`); without a choice, show
both. If no audit workspace exists, report it without initialization. Run the
`next` CLI command; this selects work but does not execute it.

```bash
python3 "${AUDIT_PLUGIN_ROOT}/scripts/audit.py" --root "${AUDIT_PROJECT_DIR}" next --for resolution --json
python3 "${AUDIT_PLUGIN_ROOT}/scripts/audit.py" --root "${AUDIT_PROJECT_DIR}" next --for verification --json
```

Show the returned ticket ID, status, severity, title and selection reason. For
resolution, surface `related_tickets` as optional same-file/fix-group suggestions,
not as automatic work. They have already passed FIX/dependency eligibility. State
an empty queue accurately. Do not claim a blocked ticket ready or automatically
start resolution/verification from a queue-inspection request.

Report the actual urgency source and tie-breaks. Include downstream holds and their cause. Selection never
reserves work. Use --reassess for independent follow-up of disclosed self-checks. An empty queue is not proof of completion.
