# RouterOS Deployment Validation and Runtime Pitfalls

This reference applies to multi-stage changes to a live router, especially routing, NAT, firewall, DHCP, failover controllers and remotely orchestrated migrations. It does not turn a routine read, reservation or other bounded change into a laboratory project. Preserve the agreed architecture, performance and service contract.

## Pre-production gate

1. Capture live identity, version, packages, relevant exports, ordered firewall rules, routes, address/lease ownership, current dependencies and the expected post-change state. Retain source and recovery artifacts locally. A documented example is not a live baseline.
2. Identify every phase's allowed writes, observable end state, service impact and inverse. Validate a fresh local management path that does not depend on the changed WAN. Give the operator a short offline recovery instruction with actual backup path, exact SSH/WinBox procedure, expected reboot if applicable and independent verification. Keep secrets in the user's own protected storage.
3. For a complex change that can interrupt access or traffic, use a version-matched [isolated CHR lab](routeros-chr-ubuntu-installation.md). Reconstruct the relevant baseline, interface names, table/rule order, dependencies and existing services. Exercise the **same** library, controller, operator, host activation and rollback scripts intended for production. Parameterize only necessary topology/transport or hardware differences; do not simplify away the branch under review. Record exact versions, input revisions and lab-only substitutions.
4. Execute the full deployment from a clean baseline through staging, isolated data-path pilot, ownership transfer, final commit, ordinary operation, failure/recovery and rollback. Repeat from baseline using the final corrected package without hand edits between phases. Syntax checks, read-only observations and isolated unit invocations are useful but do not substitute for this cycle. If an exact lab is not available, report the capability gap and stop before a disruptive deployment rather than repeatedly experimenting on production.
5. In the lab inject the interruption at each consequential phase boundary: partial import, before/after fence, route/NAT mutation, cleanup, admission, scheduler activation, Safe Mode commit and timer removal. Verify readback, new independent SSH/console access, affected services, restart/retry, and absence of late writes after recovery. Verify both a normal rollback and a recovery triggered by loss of the controlling session. A recovery timer must be armed before the write, survive loss of Internet and stop the identified executor before any inverse can race it. See [changes and recovery](changes.md).
6. Proceed to a controlled hardware pilot only after the applicable lab gates pass and the required physical recovery path is available. Hardware SFP, radio, LTE, bridge offload, CPU performance, actual ISP DHCP/CGNAT and end-to-end service availability require their own observations. CHR does not prove them. Disruptive probes on real networks require authorization within the existing scope.

## Failure handling and evidence

- On a failed production gate, stop dependent writes, restore the last verified working phase and confirm it from an independent client. Record exact failing function/predicate, expected and observed values, elapsed time, type, command status and the last verified phase. A grouped boolean error or successful transport alone is inadequate diagnosis.
- Reproduce the failure in the isolated lab. Check adjacent callers and inverse paths, not just the failed line. Correct the cause and rerun the entire relevant deployment cycle with the final package before the next production attempt. Do not extend deadlines, remove guards, switch to an unapproved architecture, or perform repeated real WAN outages as a debugging technique.
- Distinguish expected asynchronous convergence (bounded polling of the same condition) from a wrong selector, missing output, invalid input or service failure. A lost acknowledgement after a mutation leaves state unknown until read back.
- Do not mark a change verified until the final functional checks succeed. Report not-run, failed, recovered, lab-verified and hardware-verified separately. Include observed time-to-switch and time-to-reconnect rather than just configured timers.

## Conntrack cleanup: bounded, targeted and race-aware

NAT is decided per tracked connection. Switching an egress route does not rewrite its old mapping. Build the departing connection cohorts from actual original/reply tuples, NAT flags, expected WAN generation and any approved marks. Exclude unrelated LAN management and intentional control/probe traffic. Do not flush the entire table as a shortcut.

1. Fence both egress and ingress paths that could recreate affected mappings. Inspect actual packet flow, including pre-routing DNAT, related traffic, local output, LAN exceptions and already FastTracked flows. A routing drop alone may leave a LAN-to-DNAT path open. Verify the fence and table ownership before cleanup.
2. Snapshot the table once per bounded pass, classify candidates, then re-read a selected entry by its internal ID using a supported direct lookup. Compare current ownership and tuple before removal; IDs are handles, not permanent identities. If the current tuple differs, reclassify it instead of deleting based on the old snapshot.
3. On a disappearing row, distinguish a verified absence from a malformed or incomplete result. On a 7.25.2 live router a snapshot could still include an entry for which direct read returned only the ID. Recheck existence and current fields; do not interpret all missing fields as safe absence. If ambiguity remains, abort the transition. The final residual check must perform the same live revalidation, not fail solely on a stale snapshot.
4. Avoid rescanning the entire table for every candidate. Profile snapshot, classification, direct ID read, removal and final verification separately against a representative table. Use narrow supported queries or direct `get` reads; confirm field types and behavior on vanished entries first. Keep a bounded time/entry/pass budget measured against the target device, not an arbitrary unbounded loop.
5. If live conflicting entries remain, diagnose whether ingress, router-originated traffic, legacy DNAT or another path recreates them. Count confirmed and unconfirmed records separately and do not weaken the criteria without demonstrating why a class is irrelevant. Do not release the new WAN on a failed read or unresolved conflicting mapping.

In the 7.25.2 incident that motivated this reference, the old cleanup reached its 10-second limit at entry 47 (11 seconds observed). Direct ID reads inspected 194 records in approximately 2 seconds. A later **read-only** sample of 205 entries measured 0.26 s snapshot, 0.37 s classification, 1.61 s ID verification and 1.07 s control pass; 187 candidates were confirmed. Those timings exclude deletion and do not establish a universal timeout. A later real transition still failed the residual check; a stale-snapshot case and a legacy LAN-to-public DNAT path were subsequently observed. Their role in every previous failure was not established. The final physical deployment outcome was not available when these lessons were captured.

## WAN migration acceptance matrix

| Area | Evidence before proceeding |
| --- | --- |
| Baseline and staging | Existing primary path, local DNS/DHCP and fresh management login survive passive setup; no unintended route ownership changes. |
| Policy and NAT | New TCP/UDP and relevant DNAT reach the intended endpoint and return through the correct NAT; test LAN and router-originated traffic independently. |
| FastTrack | Compatible primary flows show per-flow FastTrack counters in both directions; backup/non-main traffic is not accidentally accelerated; repeat after failback. Avoid Torch/sniffer on the router while measuring FastTrack. |
| Health | Independent directed probes cannot use the other WAN; ordinary client traffic to the same public targets is unaffected. Distinguish soft failure behind an alive gateway from hard link loss; verify agreed hysteresis and cold start. |
| DHCP | Same lease renewal, rebinding, expiry, invalid/overlapping prefix, changed generation (address/prefix/gateway), option 121 with/without default. Read actual native DHCP routes, do not assume the advertised router option determines the effective default. |
| Controller | Stable mode survives controller stop where promised; interruption during cutover remains recoverable; retry and boot use actual committed state rather than only RAM observation history. |
| Rollback | Exact baseline ownership, NAT/filter order and services restored, independent login and external egress verified, no late writer or temporary timer remains. |

## Captured runtime behavior (version-specific evidence)

| Observation | Reusable rule |
| --- | --- |
| 7.25.2 function arguments and IP/default sentinel comparisons differed in type from their displayed values. | Inspect and normalize real values at boundaries; exercise functions rather than only parsing. |
| Active NAT rows in a CHR structured selection could omit `disabled`. | Enumerate the effective rows and validate omitted/default field semantics. |
| DHCP route moved to a probe FIB no longer exposed `vrf-interface`, while DHCP provenance and actual next hop were correct. | Use stable semantic properties, not incidental metadata. |
| Immediate post-write checks sometimes failed; later reads found the guards installed. | Bound convergence polling; verify the same predicates and preserve failure details. |
| An SSH read returned output only up to an expected Safe Mode history count. | Split requests and require completion and typed results; do not accept incomplete output. |
| A confirmation appeared adjacent to a new CLI prompt. | Parse a unique result token without relying on a whole standalone line; cross-check real state. |
| Bash conditional checks fell through to a succeeding output command; flattening RSC newlines altered the inverse source. | Explicit failure returns, preserve source boundaries and run the actual host orchestration in the lab. |
| A timer and active writer could race; a lab experiment terminated the exact owning SSH session and observed undo plus no delayed write. | Verify executor fencing, recovery and timer/Safe Mode interaction, not merely timer firing. |

These observations come from the deployment investigation and version-matched CHR experiments on 2026-12-10, not a promise that every RouterOS release behaves identically. The examples deliberately omit site identifiers, live addresses and private configurations.

Primary references: [RouterOS Scripting](https://manual.mikrotik.com/docs/developer-guides/scripting/), [Configuration Management](https://manual.mikrotik.com/docs/getting-started/configuration-management/), [Scheduler](https://manual.mikrotik.com/docs/system-information-and-utilities/scheduler/), [DHCP Client](https://manual.mikrotik.com/docs/network-management/dhcp/client/), [Routing Decision](https://manual.mikrotik.com/docs/user-guides/routing-and-networking-protocols/routing-decision/), [Packet Flow](https://manual.mikrotik.com/docs/firewall-and-quality-of-service/packet-flow-in-routeros/), [Connection Tracking](https://manual.mikrotik.com/docs/firewall-and-quality-of-service/connection-tracking/), [Address lists](https://manual.mikrotik.com/docs/firewall-and-quality-of-service/firewall/address-lists/).
