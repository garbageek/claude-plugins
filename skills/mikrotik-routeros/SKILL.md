---
name: mikrotik-routeros
description: Inspect, diagnose, configure, and verify MikroTik RouterOS networks through available MCP, SSH or RouterOS API tools. Use for MikroTik inventory, topology, client connectivity, Wi-Fi, VLANs, routing, firewall and NAT, DHCP and DNS, VPNs, LTE failover, backups, upgrades, Safe Mode, RouterOS scripting, or isolated CHR/QEMU lab setup and deployment rehearsal.
---

# MikroTik RouterOS

Live work requires a configured management transport with access to the target. Offline RouterOS guidance uses the same references.

## Select the workflow

- Use the bundled [RouterOS CLI cheat sheet](references/mikrotik-routeros-cheat-sheet.md) to select actual commands by menu. It includes inspection commands and separately marked configuration examples. No site documents or network access are needed to read it.
- For live work, use [tool selection and setup](references/integration.md) to resolve an available transport. For device inventory, client identification, topology or snapshots, use [discovery](references/discovery.md).
- For incidents and performance, use [diagnostics](references/diagnostics.md). For NAT, policy routing, firewall or VLAN packet paths, use [packet paths](references/packet-paths.md).
- For authorized changes, backup, migration, upgrades or recovery, use [changes and recovery](references/changes.md).
- For RouterOS scripts, scheduled jobs, or API integrations, read [automation](references/automation.md).
- For WAN health checks, slow failback or flapping, read [WAN health and timing](references/wan-health-timing.md).
- Before designing or applying a multi-step change that can interrupt WAN, LAN management, routing, firewall/NAT, DHCP or controller recovery, read [deployment validation and runtime pitfalls](references/deployment-validation.md). Rehearse the actual deployment and inverse on a version-matched isolated CHR lab before production; see [RouterOS CHR on Ubuntu](references/routeros-chr-ubuntu-installation.md). The lab guide also applies to standalone CHR installation. Simple bounded reads and routine low-impact changes do not require a lab.
- For a specific network, identify the site and use its supplied inventory, topology or recovery runbook. Look for relevant files in the active workspace documentation when no paths are given. Treat these files as optional site inputs, separate from this package. Verify live state before using settings from a snapshot. If a missing site input prevents verification or recovery, say exactly what remains unknown and continue with the supported portion of the task.

## Operational workflow

1. Classify the request as explanation, inspection/diagnosis, configure/fix, or disruptive operation. For diagnosis, use status reads and bounded, low-impact probes. Treat captures, scans, load tests, file creation, counter resets and existing scripts according to their actual side effects. Perform disruptive operations such as reboot, upgrade or broad migration only within explicitly requested scope and with a feasible recovery path.
2. Resolve the exact device or set of devices from configured names, tags and live role evidence. Check identity, version and the capabilities relevant to the task. An inventory entry identifies a configured target. Confirm reachability with a live read. For an offline question or a missing transport provide documentation-based guidance and state the missing evidence.
3. Read the smallest surface that distinguishes plausible causes. Label facts observed, inferred or unverified. Use live configuration for site facts, target help and the RouterOS manual for command semantics, and the active tool schema for callable parameters.
4. For an authorized change, compare current and desired state and identify the exact object, impact, recovery and verification. Skip writes when the requested state already exists. Before a remote write that can cut management access, verify a recovery method that still works if that access drops. If none is available, stop before the write, report the missing recovery prerequisite, and finish any safe reads. For multi-step changes with a plausible loss of service or management, establish a usable offline recovery procedure and pass the relevant lab gate before production writes. If the necessary lab or recovery path is unavailable, report the specific blocker; do not use a live gateway for repeated exploratory deployments. Otherwise apply the smallest recoverable increment.
5. Re-read the changed object, check fresh management access when relevant and verify the affected service from the right vantage point. Repair or revert an unsuccessful change within scope and confirm the outcome. If a staged deployment fails, identify the exact failed predicate, expected/actual values and last verified state; stop repeated production attempts and reproduce the failure on the lab before continuing. A successful parse/import preview is not runtime verification.
6. Report verified devices, the finding, actual changes, observed checks and material gaps. Distinguish configured, verified working, externally unverified, unsupported, not run, failed and confirmed rolled back. Use per-device outcomes when work spans multiple routers. Retain the final applied scripts, versioned deployment/rollback instructions, and observed compatibility findings in the user's documentation. For a requested skill improvement, generalize reusable lessons and link primary sources; keep site-specific addresses, credentials and backups outside the shared skill.

Typical requests include listing MikroTik routers, tracing a UDP port, diagnosing Wi-Fi roaming or adding a DHCP reservation. General networking theory, shopping and code that merely mentions a router belong to their respective workflows. [RouterOS CLI reference](https://manual.mikrotik.com/docs/cli-reference/).

Use the [MikroTik manual index](https://manual.mikrotik.com/llms.txt) to locate a specific guide, CLI menu or hardware page. Follow the primary sources in each reference and check the installed version. See [third-party notices](../../THIRD_PARTY_NOTICES.md) for adapted material.
