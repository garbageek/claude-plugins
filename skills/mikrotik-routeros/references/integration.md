# Management Tools

## Choose a working transport

1. Discover available tools and prefer a configured RouterOS MCP with authorized access and a verified SSH trust configuration. Inspect schemas before calling tools. On WireSage MCP, `list_devices` takes no device argument and lists configured titles and tags. Pass the exact title in `device` on subsequent calls and confirm identity with device reads. Inventory output alone requires no router connection.
2. Use the existing permitted SSH path for unavailable operations or when MCP is absent or fails the trust requirement. Use a known alias and verify the pinned host key. [Bounded SSH reads](diagnostics.md).
3. Use an already provisioned trusted HTTPS REST endpoint only when the host can reach it and supports the needed command. REST requests do not hold a persistent Safe Mode session. [REST workflow](automation.md#routeros-api-and-rest).
4. When no path is configured or reachable, report the exact blocker and give offline guidance where applicable. A cloud session needs its own reachable connector. A `stdio` process on another machine is local to its host.

## SSH transport during guarded deployment

Keep three checks distinct: the interactive Safe Mode owner, a separate authenticated transport for short readbacks, and a genuinely new key-authenticated connection before committing. Two SSH transports on the same LAN do not constitute two independent physical recovery paths. Keep the tested local/MAC/console recovery path available.

- Establish the effective client configuration with `ssh -G <alias>` in the actual execution environment (including its user, namespace and identity/agent configuration). Verify the pinned host key, chosen identity and router identity. If authentication fails, distinguish client key selection/agent availability, transport failure, server rejection and service/session restrictions using bounded client diagnostics and router logs/state. Do not infer that Safe Mode caused a rejection just because it occurred after entering Safe Mode.
- If the target supports OpenSSH multiplexing, use a deployment-owned control socket for repeated short verification commands, separate from the Safe Mode owner. Explicitly verify that the master is live; OpenSSH can fall back to a new connection if the socket is missing, so a successful command alone does not prove reuse. Keep requests bounded, validate complete responses, and treat a missing or failed control transport as a failed gate requiring recovery/reconciliation, not permission to skip checks. Rehearse the actual transport with the target version and execution environment.
- A command through an existing master only verifies that the authenticated connection still works. Before committing Safe Mode or disarming rollback, require a genuinely new SSH connection with sharing disabled (`-S none -o ControlMaster=no`), the intended public-key authentication, pinned host key, and fresh router readback. Also verify client Internet/service access separately. If this fresh login fails, stop and retain the recovery mechanism; do not use the existing master as a substitute for a new login.
- Scope socket ownership and lifetime to the deployment. Close only the owned readback master after the relevant verification/recovery phase; do not terminate the Safe Mode owner's transport or other operator sessions accidentally. Keep transport failure and target state separate, especially after writes.

For an already configured OpenSSH alias, the following is an illustrative read-only transport smoke check, not a replacement for the guarded change workflow. Run as the same authorized local user and network context as the deployment, using a private, short socket path. Stop on errors and remove only the directory created for this example after its master exits.

```bash
(
  set -e
  ctl_dir=$(mktemp -d /tmp/ros-ssh.XXXXXXXX)
  ctl="$ctl_dir/control"
  cleanup() {
    if [ -S "$ctl" ]; then
      timeout 5s ssh -S "$ctl" -O exit router-alias || return 1
    fi
    rmdir "$ctl_dir"
  }
  trap 'rc=$?; cleanup || rc=1; exit "$rc"' EXIT
  timeout 12s ssh -fNT -M -S "$ctl" -o ControlMaster=yes -o ControlPersist=no -o BatchMode=yes -o StrictHostKeyChecking=yes -o PreferredAuthentications=publickey -o ConnectTimeout=5 router-alias
  timeout 5s ssh -S "$ctl" -O check router-alias
  timeout 12s ssh -T -S "$ctl" -o ControlMaster=no -o ProxyCommand=false -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=5 router-alias '/system identity print'
  timeout 5s ssh -S "$ctl" -O check router-alias
  timeout 12s ssh -T -S none -o ControlMaster=no -o BatchMode=yes -o StrictHostKeyChecking=yes -o PreferredAuthentications=publickey -o ConnectTimeout=5 router-alias '/system identity print'
)
```

The shared read deliberately sets `ProxyCommand=false` so loss of the socket fails rather than silently establishing a new network connection. The fresh read retains the configured transport. Verify the expected router identity in both outputs. If cleanup cannot close the owned master, retain its socket directory and report the failure. The command options above are from [OpenSSH ssh(1)](https://man.openbsd.org/ssh.1) and [ssh_config(5)](https://man.openbsd.org/ssh_config.5); see [RouterOS SSH](https://manual.mikrotik.com/docs/management-tools/ssh/) and [User](https://manual.mikrotik.com/docs/authentication-authorization-accounting/user/) for server-side behavior. Verify the installed OpenSSH client and RouterOS release. The generic example has not been executed on a RouterOS host here.

### Diagnose intermittent authentication failures

A RouterOS `system,error,critical login failure ... via ssh` record establishes a failed login, but does not establish a wrong key, a concurrency limit, overload, or a particular firmware defect. A reported RouterOS 7.22.3 case even shows public-key acceptance followed by an authentication timeout ([community report](https://forum.mikrotik.com/t/ssh-public-key-accepted-but-login-fails-requires-password-despite-password-authentication-no/270765)). Correlate the full server and client event sequence before assigning a cause.

- First inspect existing logs around the failure, including successful logins, disconnects and any authentication timeout, the SSH service's restrictions and session limit, active users, and the public-key fingerprints. Use `/ip/ssh/print`, `/ip/service/print detail where name=ssh`, `/user/active/print detail`, and `/user/ssh-keys/print detail`. These reads do not change configuration. Record CPU observations separately; a high load observed later does not establish load at failure time.
- Inspect the effective SSH configuration in both the ordinary host context and any deployment namespace. Compare user, identity files, agent availability, and fingerprints. Capture a bounded `ssh -vvv -E <log-file>` trace of a fresh public-key-only login using the actual configured alias and pinned host key. Use a private log file. Preserve the command status and elapsed time. The OpenSSH `ConnectTimeout` bounds connection establishment and initial protocol handshake/key exchange; a separate shell `timeout` can terminate the entire process, including authentication. Distinguish server rejection, unsuccessful key selection/signing, timeout, and post-authentication command failure; do not equate exit status 255 with a rejected key.
- For an unresolved concurrency hypothesis, reproduce first on the isolated CHR with the same RouterOS release, SSH client, authentication settings, and execution context. Compare a few sequential fresh connections with a bounded pair of concurrent fresh connections, without changing the keys or algorithms. Do not generate an authentication storm against a live router during guarded changes. If needed and approved, briefly enable narrow SSH debug logging in the lab, correlate the key fingerprint and terminal authentication outcome, and remove the temporary rule afterward.
- Check the release notes before proposing a firmware explanation. RouterOS [7.25.3 stable](https://forum.mikrotik.com/t/7-25-3-stable-is-released/274980) mentions changes to failed-login delay handling and a fix for Dropbear clients; the latter does not establish an OpenSSH defect. The [7.26rc announcement](https://forum.mikrotik.com/t/7-26rc-testing-is-released/274918) also describes fixes for hanging short commands, session closure, and incorrect command exit status. These are investigation leads, not proof of the incident's root cause. Do not upgrade or change authentication on the production router mid-deployment merely to test the hypothesis. Compare releases on CHR first and preserve the independent fresh-login commit gate.

See [RouterOS log documentation](https://manual.mikrotik.com/docs/diagnostics-monitoring-and-troubleshooting/log/), [SSH](https://manual.mikrotik.com/docs/management-tools/ssh/), and [OpenSSH configuration reference](https://man.openbsd.org/ssh_config.5).

## WireSage capabilities

This table describes the reviewed upstream source, not a guarantee about an installed release. Compare it with the active tool catalog and device permissions. Evaluate actual side effects even when a tool is labeled read-only. For example, a Wi-Fi scan can disconnect stations. Treat login failure, command error and genuinely empty output as different outcomes.

| Need | Found in the reviewed MCP | Inspect through SSH if fields or tools are missing |
| --- | --- | --- |
| Inventory, identity and resources | `list_devices`, `get_system_resource`, `get_system_routerboard`, `get_system_clock`, `list_system_packages`, `list_interfaces`, `get_logs` | `/system identity print`, full port counters, Ethernet/SFP monitors |
| Topology and DHCP | `list_arp_entries`, `list_dhcp_servers`, `list_dhcp_leases`, `list_bridge_ports`, `list_bridge_vlans` | L2 discovery, bridge host table, RSTP state, reservation writes |
| Packet path | `list_routes`, `get_routing_table`, `list_filter_rules`, `list_raw_rules`, `list_nat_rules`; targeted rule updates where supported | Policy rules, mangle, conntrack and missing counters |
| Wi-Fi, DNS, VPN, queues | `get_wireless_registration_table`, `get_dns_settings`, `list_wireguard_peers`, selected IPsec reads, queue tools | Driver-specific radio fields, LTE, IPsec configuration, omitted peer counters |
| Probes | `ping` with `address`, bounded `count` and optional `device`; `traceroute`; bounded `torch` and `sniff_packets` on reviewed source | Missing probe options, authorized persistent captures and client-side tests |
| Recoverable writes | `enable_safe_mode`, `safe_mode_status`, `commit_safe_mode`, `rollback_safe_mode`, each with optional `device` | Router-side confirmation or an interactive guarded SSH session |

Safe Mode tools hold an interactive shell per device in the MCP process. Use one backend instance and explicit title throughout. In the reviewed implementation `safe_mode_status` reads a process flag. Rollback closes the shell and commit interprets its response. Neither result establishes actual router state. Confirm router ownership/history when possible and re-read configuration and access after commit or rollback. On disconnect or server restart, stop writes, reconnect and verify state before continuing. [WireSage source at 13c7a2c](https://github.com/wiresage/mikrotik-mcp/tree/13c7a2c326fffc70ca195a8aa32cf6dd25aad722) · [Coverage](https://github.com/wiresage/mikrotik-mcp/blob/13c7a2c326fffc70ca195a8aa32cf6dd25aad722/docs/api-coverage.md).

## Optional setup

- Keep [operator metadata](../assets/network.example.yaml) separate from the [WireSage inventory example](../assets/mikrotik-mcp.inventory.example.yaml). Use the latter as a starting point for the actual YAML list passed via `MIKROTIK_INVENTORY_FILE`. Store it outside the skill with mode 0600. Use a reachable management hostname/IP, an existing authorized account and a key path on the machine running the server. OpenSSH alias configuration is separate.
- Before enabling this backend with real credentials, review host verification on the chosen release. The reviewed source creates a Paramiko client with `AutoAddPolicy()` and does not load host keys in `connect()`. Prefer the existing pinned SSH path until the backend provides equivalent verification. [SSH client source](https://github.com/wiresage/mikrotik-mcp/blob/13c7a2c326fffc70ca195a8aa32cf6dd25aad722/src/mcp_mikrotik/mikrotik_ssh_client.py).
- For an approved installation, use the upstream `mcp-server-mikrotik` stdio package with a reviewed version. In Codex the registration form is `codex mcp add --env MIKROTIK_INVENTORY_FILE=/absolute/path/inventory.yaml mikrotik -- uvx mcp-server-mikrotik@VERSION`. In Claude Code use `claude mcp add --transport stdio mikrotik --env MIKROTIK_INVENTORY_FILE=/absolute/path/inventory.yaml -- uvx mcp-server-mikrotik@VERSION`. Replace `VERSION` with the reviewed release and choose host scope as needed. After configuration, inspect the loaded catalog and run inventory and a bounded identity/resource read before using write tools. [Upstream installation](https://www.mikrotik-mcp.com/docs/).

