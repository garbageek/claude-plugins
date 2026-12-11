# RouterOS Automation

Use configured SSH for existing devices unless the task needs a different transport. Choose a read or mutation by the exact RouterOS command. For bulk reads, request narrowly scoped fields and filter device output before logging it.

## Scripting and scheduled jobs

- Use full menu paths and explicit property names in saved code. Keep dependent local variables in the same block. Give variables distinctive names so RouterOS properties such as `name` and `type` do not shadow them. Inspect actual types before comparing addresses, time values and strings.
- Check the number and state of rows returned by `find`. Treat internal IDs as handles obtained from current state. For retryable jobs, read before adding or changing an object and make repeated runs converge on the requested state. If runs can overlap, check the script's active jobs and use a suitable single-instance guard.
- Use `print as-value` for structured records. Where available use `:serialize` for structured output across SSH. Restrict fields with `proplist` in menus that support it. Make sure the local shell passes RouterOS variables literally.
- Confirm the invoking identity, policies and event-supplied variables for Scheduler, Netwatch or DHCP lease scripts. Read `/system script job print`, scheduler state and filtered logs when investigating failures. Guard retries against partial application and keep errors visible. Keep permissions scoped to the action and avoid `dont-require-permissions` as a shortcut.
- For an authorized file-based syntax check, use a unique ordinary `.rsc` filename and the target's supported `verbose=yes dry-run` form. Upload and cleanup still write files on the router. See the [change workflow](changes.md) for import and rollback.

### Scheduler context and state across invocations

- Verify the actual execution owner, calling mechanism and effective policies, not just the stored script or a manual invocation by an administrator. RouterOS globals are user-scoped runtime state. Re-declare each required global in the consuming script; do not assume it survives reboot or is visible across different owners.
- On RouterOS 7.25.2 CHR, a periodic WAN controller running with `read,write,test` saw its global variable as empty on each scheduled invocation. The same counter advanced `1 → 2 → 3 → 4` after adding `policy` to the script and its scheduler context. This explains a running controller that never accumulates its failback interval, without requiring a syntax error or failed WAN probe. A similar independent reproduction was reported on 7.21.3 in the [MikroTik community forum](https://forum.mikrotik.com/t/scheduler-does-not-persist-global-variables-environment-between-runs/268971).
- For a script that requires global state, establish the minimum effective policies experimentally on the target release; in the observed controller these were `read,write,policy,test`. Align the controller and **every** invoking scheduler entry (including startup and periodic triggers) with the required rights and owner. The named-script and `use-script-permissions` calling forms have different permission semantics; neither is a way to bypass a caller's missing permissions. Do not add `policy` indiscriminately to unrelated scripts or use `dont-require-permissions=yes` to mask a state bug.
- In an isolated lab, invoke a harmless counter through the exact production scheduler mechanism and owner for at least several consecutive runs. Observe that it advances rather than resetting to 1; inspect the declared policies, script owner, scheduler owner, `on-event`, logs and relevant environment entries without dumping unrelated variables. A manual test, incrementing scheduler `run-count` or a successful single execution cannot establish persistence across invocations. Repeat the relevant state-machine transitions under the actual triggers, checking that monotonic timestamps and counters survive ordinary ticks, reset deliberately on interruption, and initialize correctly after reboot. Do not substitute per-tick persistent configuration/file writes for volatile state merely to hide this permission problem.
- Make hysteresis explainable after the fact. A periodic controller can preserve an existing WAN while resetting its continuous-good/continuous-bad interval on a long tick gap, unknown/error sample, route or lease-generation change, or a failed health probe. Preserve bounded event-level telemetry of the reset reason, previous and new monotonic sample times, qualified health, route/lease generation, and elapsed interval. Measure complete scheduled work, not just ping runtime. Singleton guards can skip scheduled invocations; a configured five-second interval is not proof of a completed observation every five seconds. Use existing diagnostics and the next natural event when available instead of injecting repeated live outages. See [deployment validation](deployment-validation.md).

Official references: [Scripting — variables, scopes and script permissions](https://manual.mikrotik.com/docs/developer-guides/scripting/) and [Scheduler — permissions](https://manual.mikrotik.com/docs/system-information-and-utilities/scheduler/). The exact observed empty-global behavior is a version-specific experimental result, not a universal guarantee derived from the manuals.

### Runtime behavior and host orchestration

- Inspect `:typeof` on real returned properties and arguments; distinguish a missing field, empty value, typed false and string `"false"`. Normalize only according to the field's verified semantics. IP addresses, prefixes, durations, booleans and internal IDs are not interchangeable with their string display. Do not assume `:parse` or `dry-run` exercises functions, parameter passing, runtime types, permissions or packet forwarding. Execute the actual code in a version-matched lab.

The following read-only 7.25.2 CHR invocation printed `str` then `time`. The named `limit=60s` argument was not typed like a local time literal. A type guard in a rate limiter therefore silently skipped throttling until the boundary converted and checked the value.

```routeros
{
    :local inspect do={ :put [:typeof $limit]; :put [:typeof [:totime $limit]] }
    $inspect limit=60s
}
```

- Use the documented direct invocation `$function ...` for a command whose return value is unused; use `:local result [$function ...]` when consuming its result. Avoid a standalone `[$function ...]` as a substitute for a direct call. A RouterOS 7.25.2 CHR rehearsal reproduced an unexpected dispatch to a different handler with that standalone bracket form; parenthesizing a boolean argument did not resolve it, while direct invocation and explicit assignment worked in the affected code. The original minimal reproducer is not yet available, so do not generalize this into a prohibition on valid command substitution. Inspect equivalent call sites in the library, controller and operator, and execute the affected branches on the target version. See [Scripting](https://manual.mikrotik.com/docs/developer-guides/scripting/).
- A structured `print as-value` record may omit a default-valued property. In a RouterOS 7.25.2 CHR rehearsal an enabled NAT rule omitted `disabled`; `disabled=no` filtering missed it. Establish the meaning of absent fields per menu and representation, and compare enumeration against the effective configuration before using selectors to mutate it. Do not globally equate absent with false.
- A RouterOS 7.25.2 CHR `/ping count=1 as-value` returned the row directly, both for a reply and for a timeout. `count=2` returned an array of rows. Verify the structure when changing probe counts; checking `[:len $result]=1` mistook the single row's field count for a result count and classified healthy links as unknown.

```routeros
{
    :local one [/ping address=127.0.0.1 count=1 interval=200ms as-value]
    :local two [/ping address=127.0.0.1 count=2 interval=200ms as-value]
    :put ([:typeof ($one->"seq")] . "|" . [:typeof ($two->0)] . "|" . [:len $two])
}
# Observed on 7.25.2: num|array|2
```

- A route may change its exposed metadata after being moved into another FIB. The 7.25.2 rehearsal observed a DHCP route with `vrf-interface` in `main` but without that field in the probe table. Verify provenance, table, active state and resolved `immediate-gw`, not incidental field presence. Read the [DHCP client](https://manual.mikrotik.com/docs/network-management/dhcp/client/) and [routing decision](https://manual.mikrotik.com/docs/user-guides/routing-and-networking-protocols/routing-decision/) docs.
- Separate small, bounded SSH reads. Require exact expected fields, types, cardinality and a unique completion marker for multi-command output; a zero exit status or a partial response is not proof. For interactive PTY/tmux output, match a unique operation token at its actual boundary, tolerating prompt adjacency without matching echoed commands. Confirm actual ownership independently on the router. Treat timeout/connection loss after a write as unknown, not failed-with-no-side-effects.
- Do not rely on Bash `set -e` inside conditional functions, command substitutions or traps. Check each required result explicitly and return failure; do not let a later `printf` turn a failed predicate into success. Preserve RSC line boundaries when transporting multiline source, use literal shell quoting, and check the source actually installed. Arm recovery before an ambiguous remote write and reconcile after any lost reply.
- Make a reconciliation step write-idempotent, not merely state-idempotent: read the current value and skip a `set`, `enable` or `disable` when the object already has the required state. Repeated writes can consume Safe Mode history even if the final configuration is unchanged. Measure actual floating-undo usage throughout the full deployment and reserve room for recovery; see [Safe Mode](changes.md#safe-mode).
- When reads can lag configuration changes, use a bounded repeat of the same exact invariant with useful expected/observed diagnostics. Distinguish convergence from a wrong predicate. Do not add unbounded delays, ignore a failed assertion, or weaken the invariant. See [deployment validation](deployment-validation.md) for the release gate and conntrack cleanup.

[Scripting](https://manual.mikrotik.com/docs/developer-guides/scripting/) · [Scripting tips](https://manual.mikrotik.com/docs/developer-guides/scripting/scripting-tips-and-tricks/) · [Scheduler](https://manual.mikrotik.com/docs/system-information-and-utilities/scheduler/).

## RouterOS API and REST

- When API access is already provisioned, verify the host and choose the configured transport. For a newly authorized REST integration, use trusted HTTPS on the management network or VPN and a dedicated least-privilege account. Current RouterOS REST reads use `read,api,rest-api`; check target support and restrict source access. Review the web service and input firewall as part of provisioning. Binary `api-ssl` is a separate service.
- REST reads use `GET /rest/<menu>` with `.proplist` to limit output. Normalize string values explicitly, including string booleans. REST `POST` can execute console commands, so inspect the endpoint and arguments when judging side effects. For the binary API, inspect error replies as well as terminal replies and use API query words for filtering.
- Bound calls and keep reads small. The current manual describes a 60-second REST limit and per-user serialization. On timeout or a lost response to a write, re-read before retrying because the router may already have applied the change. Use the same access and rollback discipline as with SSH.

[REST API](https://manual.mikrotik.com/docs/developer-guides/rest-api/) · [Binary API](https://manual.mikrotik.com/docs/developer-guides/api/).
