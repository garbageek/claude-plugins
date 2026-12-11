# MikroTik RouterOS CHR Laboratory with Docker and Containerlab

**Purpose:** Reusable technical reference for the MikroTik agent skill.  
**Scope:** Local, disposable RouterOS laboratories for configuration development, troubleshooting, routing, automation, and controlled network-failure reproduction.  
**Reference revision:** 1 · 2026-12-10  
**Verification status:** Official documentation and image metadata reviewed. Runtime examples have not been executed on a Docker/KVM host in this session.

## 1. Recommended approach

For declarative multi-node labs, use the official `mikrotik/chr` image with Containerlab's `mikrotik_chr` node kind on a Linux host with Docker and preferably KVM when it supports the required RouterOS version and lab behavior. Reuse an existing suitable runtime; the [native QEMU/KVM lab](routeros-chr-ubuntu-installation.md) is an execution-verified alternative for the documented baseline. For disruptive production changes, follow the common [deployment validation gate](deployment-validation.md) regardless of runtime. Describe the topology in YAML, keep RouterOS configuration in `.rsc` files, and use ordinary Linux containers for clients, upstream routers, traffic sources, and network services.

Containerlab introduced this integration in [release 0.82](https://containerlab.dev/rn/0.82/) on 2026-10-22. Unlike the older `mikrotik_ros` kind, it does not require building a vrnetlab image. Use a maintained Containerlab release, no older than 0.82, and record its exact version. Later features and fixes described by the current manual must not be assumed to exist in every 0.82 release.

| Approach | Appropriate use |
| --- | --- |
| `mikrotik_chr` with the official image | Default for reproducible multi-node labs |
| Official image launched directly with Docker | Standalone experiments and image inspection |
| Native QEMU/KVM virtual machine | Low-level hypervisor, NIC, or disk experiments |
| `mikrotik_ros` with a vrnetlab-built image | Existing legacy laboratories that require this integration |
| Physical MikroTik device | Final validation of hardware-dependent behavior |

CHR is a virtual RouterOS installation, not a Linux application that shares the container host's kernel. The official Docker package wraps a bootable CHR disk and QEMU in a small Linux userspace. Containerlab supplies its own launcher for attaching links and configuring the guest. See the [CHR kind manual](https://containerlab.dev/manual/kinds/mikrotik_chr/).

```text
Linux host
  Docker + Containerlab
    CHR node container
      Linux launcher + QEMU
        RouterOS guest (KVM or TCG)
          ether1: management
          ether2+: data interfaces
    Linux node containers
      clients, upstream routers, DHCP, DNS, HTTP, traffic capture
```

## 2. Platforms, resources, and versions

### 2.1 Host selection

Prefer a native Linux AMD64 host with hardware virtualization and an available `/dev/kvm`. Linux ARM64 is also an option. The official image has builds for both architectures. A Linux virtual machine can host the lab if its hypervisor exposes the required virtualization facilities; otherwise QEMU may use slower TCG emulation.

On Apple Silicon, an ARM64 image is available, but Containerlab still requires a Linux execution environment. Do not infer KVM availability from the Mac's CPU architecture or the existence of Docker Desktop. Check inside the actual Linux environment. For timing-sensitive experiments, prefer native Linux with KVM.

### 2.2 Resource sizing

| Item | Reference value | Interpretation |
| --- | --- | --- |
| CHR RAW disk image | 128 MiB | Virtual system disk, not actual used filesystem bytes |
| Minimum CHR disk | 128 MB or more | Vendor requirement |
| Minimum CHR RAM | 256 MB | Vendor requirement |
| Recommended CHR RAM | 512 MB | Vendor starting recommendation |
| Small lab allocation | 512 MiB RAM, 1–2 vCPUs, 256 MiB disk | Suggested baseline, not a requirement |
| Whole lab: one CHR and four small Linux nodes | Approximately 1–2 GiB available RAM | Planning estimate; measure actual usage |

The vendor's sizing guideline for RouterOS v7, in MiB, is:

```text
RAM = 512 + 8 × CPU_COUNT × (INTERFACE_COUNT - 1)
```

For comparison, the current Containerlab launcher uses a smaller automatic memory baseline and increases it with the provisioned port count and CPU count. Set memory explicitly for comparable experiments. The Docker container itself also needs memory for QEMU and the launcher; a Docker cgroup memory limit equal to the guest allocation may be insufficient.

Distinguish compressed download size, unpacked image layers, guest disk capacity, guest filesystem usage, and host-side writable storage. These are different quantities. A ZIP-compressed standalone CHR download is commonly only tens of MiB; measure the specific release if an exact value matters.

Example: `mikrotik/chr:7.25.2`, [registry metadata](https://hub.docker.com/r/mikrotik/chr/tags) checked on 2026-12-10:

| Platform | Compressed registry size | Digest prefix reported by registry |
| --- | ---: | --- |
| `linux/amd64` | 77.48 MB | `d6f8ebf3cd16` |
| `linux/arm64/v8` | 52.09 MB | `56b24c2b5fd0` |

These are historical reference values, not permanent image metadata or full immutable digests. RouterOS 7.25.2 is an example baseline matching a known target device version, not a recommendation to install that version universally. Match the version and relevant package set of the device under investigation. Pin exact image versions and capture resolved digests; avoid moving tags such as `latest` and `stable` for repeatable experiments.

Inside RouterOS:

```routeros
/system resource print
/system package print
/system license print
```

Compute used guest filesystem space as `total-hdd-space - free-hdd-space`. For host consumption, use `docker system df -v`, `docker image inspect`, and `docker stats --no-stream` as appropriate.

The free CHR tier caps transmitted traffic at 1 Mbit/s per interface. It is sufficient for many functional scenarios but not representative throughput or congestion measurements above that rate. Record the active tier in performance evidence. See [CHR installation](https://manual.mikrotik.com/docs/getting-started/installation-and-upgrade/install/chr-installation/) and [CHR operational limits](https://manual.mikrotik.com/docs/getting-started/routeros-licensing/chr/chr-licensing/).

## 3. Host preparation

Check the actual execution environment before installing or deploying anything:

```bash
uname -m
cat /etc/os-release
lscpu
ls -l /dev/kvm
docker version
docker info
containerlab version
```

A missing `/dev/kvm` does not necessarily prevent CHR startup, but indicates that hardware acceleration may not be available. Confirm the acceleration mode used by the running QEMU process before relying on its timing results.

If Docker is already installed, install only Containerlab using its [official installation instructions](https://containerlab.dev/install/):

```bash
bash -c "$(curl -fsSL https://get.containerlab.dev)"
```

For an explicitly selected version, the documented installer accepts `-- -v VERSION` after the script argument. Select a published version containing the required fixes; record it alongside the topology. Use the host's existing package management and Docker installation rather than reinstalling them unnecessarily.

Pull and inspect the target CHR image:

```bash
docker pull mikrotik/chr:7.25.2
docker image inspect mikrotik/chr:7.25.2 --format '{{json .RepoDigests}}'
docker image inspect mikrotik/chr:7.25.2 --format '{{.Os}}/{{.Architecture}} {{.Size}}'
```

Ensure the Linux kernel supports the network namespaces, veth interfaces, bridging, and NetEm facilities required by the selected lab. Run privileged Containerlab commands with the access required by the installed release; the examples below use `sudo`.

## 4. Standalone Docker execution

MikroTik publishes the following basic invocation on [Docker Hub](https://hub.docker.com/r/mikrotik/chr/):

```bash
docker network create chr -d bridge --ipam-driver=none --interface-name=br1
docker run -it --privileged --network chr --name chr mikrotik/chr:7.25.2
```

Run these only with unused network, bridge, and container names. Check `docker network create --help` if the installed Docker CLI does not accept the documented `--interface-name` option. Do not assume the standalone image provides Containerlab's management setup, credentials, interface mapping, startup import, or link lifecycle. Inspect the image entrypoint when investigating standalone behavior.

For multi-node experiments, use Containerlab rather than manually building Docker bridges and QEMU TAP wiring. Do not run the standalone example and the Containerlab example as one combined deployment.

## 5. Containerlab CHR behavior

The following describes the current [kind-specific manual](https://containerlab.dev/manual/kinds/mikrotik_chr/); check the installed release if behavior differs.

### 5.1 Guest resource parameters

Set these under the node's `env`, not as Docker resource limits:

| Variable | Documented default | Meaning |
| --- | --- | --- |
| `MEM` | 256 MiB base, scaled by ports and CPUs | Guest RAM, e.g. `512` or `1G` |
| `CPUS` | `1` | Guest vCPU count |
| `DISK` | `128M` | Minimum virtual disk capacity; expansion only |
| `CHR_INTF_WAIT` | `60` | Link attachment timeout, seconds |
| `CHR_BOOT_WAIT` | `300` | RouterOS startup and management-operation timeout, seconds |

These are guest parameters, not guaranteed host usage or boot duration. Use contiguous interface indices unless sparse numbering is necessary. Additional unconnected intermediate NICs may consume guest resources.

### 5.2 Interface mapping

| Linux wrapper | RouterOS guest | Role |
| --- | --- | --- |
| `eth0` | `ether1` | Management |
| `eth1` | `ether2` | First data port |
| `eth2` | `ether3` | Second data port |
| `eth3` | `ether4` | Third data port |
| `ethN` | `ether(N+1)` | Subsequent data ports |

Declare links using RouterOS `etherX` names. Never attach a data link to `ether1`. The current manual documents maximum tested/accepted indices of `ether64` on AMD64 and `ether30` on ARM64; these limits and high-port-count handling are implementation-version dependent. For ordinary labs, use only the ports required. Set link MTU explicitly when it is relevant.

### 5.3 Management and access

Current implementations place `ether1` in a dedicated RouterOS `mgmt` VRF. Preserve that VRF and launcher-owned `clab-mgmt` objects. Keep tested data routes separate. Management reachability is not proof of data-plane reachability.

The official kind uses `admin:admin` by default; this is distinct from a factory CHR's default credentials. The supported `credentials` node configuration can change lab credentials. Use the actual management IP from `containerlab inspect`, or the node name if it resolves from the execution environment.

```bash
ssh admin@clab-chr-smoke-r1
curl -fsS -u admin:admin http://clab-chr-smoke-r1/rest/system/resource
docker exec -it clab-chr-smoke-r1 nc 127.0.0.1 5000
docker exec -it clab-chr-smoke-r1 sh
```

The first three commands reach the guest via SSH, REST, and serial console, respectively. The last opens the Linux wrapper, not RouterOS. Likewise, `containerlab exec` is not a RouterOS command executor. WinBox is available on TCP 8291 and the RouterOS API on TCP 8728/8729 where the corresponding guest services are enabled and reachable.

Keep bootstrap-dependent management services and credentials compatible with the launcher. If a startup configuration changes service VRF bindings, access may differ. DNS, NTP, remote logging, and other router-originated traffic require explicit consideration of the relevant routing table; do not assume their management path is automatically configured. Inspect the live VRF and service bindings rather than assuming older releases behave identically.

## 6. Minimal two-node smoke laboratory

This is an illustrative runnable configuration to validate basic CHR boot, configuration import, and one data link. It has not been executed in this session. It is deliberately independent of any production device configuration.

Create a directory containing the following two files.

`chr-smoke.clab.yml`:

```yaml
name: chr-smoke

topology:
  nodes:
    r1:
      kind: mikrotik_chr
      image: mikrotik/chr:7.25.2
      startup-config: r1.rsc
      env:
        MEM: "512"
        CPUS: "1"
        DISK: "256M"

    client:
      kind: linux
      image: alpine:3.22
      network-mode: none
      cmd: sleep 2147483647
      exec:
        - ip link set eth1 up
        - ip addr add 192.0.2.2/24 dev eth1

  links:
    - endpoints: ["r1:ether2", "client:eth1"]
      mtu: 1500
```

`r1.rsc`:

```routeros
/ip address add address=192.0.2.1/24 interface=ether2 comment="lab-smoke"
```

From that directory:

```bash
sudo containerlab deploy -t chr-smoke.clab.yml
sudo containerlab inspect -t chr-smoke.clab.yml
docker logs clab-chr-smoke-r1
docker inspect clab-chr-smoke-r1 --format '{{json .State.Health}}'
docker exec clab-chr-smoke-client ip addr show dev eth1
docker exec clab-chr-smoke-client ping -c 3 192.0.2.1
```

Check the reverse direction in RouterOS:

```routeros
/interface print detail
/ip address print detail
/ping 192.0.2.2 interface=ether2 count=3
```

Success means the expected RouterOS version is running, the node reaches its expected readiness state, the address exists on `ether2`, and both directions of ICMP work. A healthy container by itself is not a successful data-plane smoke check. Verify that the client has no management interface or alternative path; `network-mode: none` removes Docker-managed networking and Containerlab provides the explicit data link. See the [Linux kind](https://containerlab.dev/manual/kinds/linux/) and [node configuration](https://containerlab.dev/manual/nodes/) documentation.

The Alpine tag is an example; pin its digest when preserving a baseline. If the chosen Linux image has different tools or entrypoint behavior, adapt the Linux-side startup commands and record the change.

## 7. Configuration and lifecycle management

### 7.1 Import and configuration ownership

A CHR `startup-config` is an `.rsc` script applied to a prepared guest. It is not a transaction or an implicit reset to factory defaults. A failed command can leave earlier changes applied; inspect the reported line and recreate a clean node before repeating an experiment. Do not blindly retry a non-idempotent import.

Use version-matched RouterOS configuration semantics. Where available, an uploaded file can be syntax-checked with:

```routeros
/import file-name=configuration.rsc verbose=yes dry-run
```

A syntax dry run cannot demonstrate that a command is valid against the live state or that the complete configuration behaves as intended. See [RouterOS configuration management](https://manual.mikrotik.com/docs/getting-started/configuration-management/).

Before adapting a physical-router export to CHR:

- Preserve the original export unchanged. Record its source, RouterOS version, and SHA-256.
- Maintain a separate lab configuration or explicit transformation. Map production port names and roles to `ether2+` without changing the behavior being investigated.
- Account for bridges, VLANs, interface lists, route tables, VRFs, DHCP clients, firewall rules, scripts, schedulers, and literal interface references.
- Avoid importing device-specific switch-chip, radio, LTE modem, RouterBOARD, or hardware-offload configuration that CHR cannot reproduce.
- Preserve management bootstrap ownership. Do not reset the node or overwrite the management VRF as a side effect of a startup import.
- Determine which certificates, files, keys, and other external dependencies are necessary; a text export is not a complete disk backup.

Containerlab may reuse saved lab-directory configuration rather than the original startup file. Treat generated state as distinct from the source of truth. For a deterministic new experiment, use a clean lab directory and verify the configuration actually loaded. See [Containerlab configuration management](https://containerlab.dev/manual/config-mgmt/).

### 7.2 Operational commands

Use the topology filename explicitly when more than one lab exists.

| Operation | Command |
| --- | --- |
| Deploy | `sudo containerlab deploy -t chr-smoke.clab.yml` |
| Inspect | `sudo containerlab inspect -t chr-smoke.clab.yml` |
| Save guest configuration | `sudo containerlab save -t chr-smoke.clab.yml` |
| Restart CHR node | `sudo containerlab restart -t chr-smoke.clab.yml --node r1` |
| Restart whole lab | `sudo containerlab restart -t chr-smoke.clab.yml` |
| Stop and remove lab, retaining lab files | `sudo containerlab destroy -t chr-smoke.clab.yml` |
| Remove lab and generated lab directory | `sudo containerlab destroy -t chr-smoke.clab.yml --cleanup` |
| Fresh redeploy (after preserving evidence) | `sudo containerlab redeploy -t chr-smoke.clab.yml --cleanup` |

The current kind stores the saved RouterOS configuration under `clab-<lab-name>/<node-name>/ftpboot/config.auto.rsc`. Its save implementation filters launcher-owned management state and certain interface-specific settings; do not treat that file as a lossless snapshot. For complete investigative evidence, capture independent exports and relevant runtime state before destruction.

A RouterOS `/system reboot` exercises the guest reboot path. Use `containerlab restart` for a container-level restart that reconstructs topology links. Plain `docker restart` can remove veth links without recreating them. Recheck peer connectivity and Linux-node startup configuration after any restart; do not assume arbitrary Linux runtime state persists.

Keep `--cleanup` away from the original source configuration and evidence directories. It removes generated lab files, which may contain the only copy of a saved state. See the official [restart](https://containerlab.dev/cmd/restart/), [save](https://containerlab.dev/cmd/save/), [destroy](https://containerlab.dev/cmd/destroy/), and [redeploy](https://containerlab.dev/cmd/redeploy/) references.

## 8. Reference topology: dual-WAN failover

The following is a reusable design pattern, not an implementation of a particular failover controller. All simulated endpoints should be reachable through the intended data path. Use an isolated lab rather than production interfaces.

```text
                            Internet simulator
                   ICMP / DNS / HTTP / traffic sink
                       eth1             eth2
                        |                |
                      eth2             eth2
                   ISP primary       ISP backup
                      eth1             eth1
                        |                |
                     ether2           ether3
                      +------------------+
                      |   RouterOS CHR   |--- ether1: management VRF
                      +------------------+
                            ether4
                               |
                              eth1
                           LAN client
```

`wan-failover.clab.yml` topology scaffold:

```yaml
name: wan-failover

topology:
  nodes:
    chr:
      kind: mikrotik_chr
      image: mikrotik/chr:7.25.2
      startup-config: configs/chr.rsc
      env:
        MEM: "512"
        CPUS: "2"
        DISK: "256M"

    primary:
      kind: linux
      image: alpine:3.22
      network-mode: none
      cmd: sleep 2147483647

    backup:
      kind: linux
      image: alpine:3.22
      network-mode: none
      cmd: sleep 2147483647

    internet:
      kind: linux
      image: alpine:3.22
      network-mode: none
      cmd: sleep 2147483647

    client:
      kind: linux
      image: alpine:3.22
      network-mode: none
      cmd: sleep 2147483647

  links:
    - endpoints: ["chr:ether2", "primary:eth1"]
      mtu: 1500
    - endpoints: ["chr:ether3", "backup:eth1"]
      mtu: 1500
    - endpoints: ["chr:ether4", "client:eth1"]
      mtu: 1500
    - endpoints: ["primary:eth2", "internet:eth1"]
      mtu: 1500
    - endpoints: ["backup:eth2", "internet:eth2"]
      mtu: 1500
```

The scaffold is incomplete until addresses, DHCP servers, routes, upstream services, and the target RouterOS configuration are supplied. Linux nodes declare their own `network-mode` and `cmd` explicitly so these settings do not accidentally override the CHR launcher or remove its management network. A production-quality fixture should use an image with the required tools already installed, especially when Linux nodes have no Docker management network or package-download path.

Suggested isolated addressing plan (example only):

| Segment | Prefix | Endpoint convention |
| --- | --- | --- |
| Primary WAN | `192.0.2.0/24` | ISP `.1`; CHR DHCP lease in `.100–.199` |
| Backup WAN | `198.51.100.0/24` | ISP `.1`; CHR DHCP lease in `.100–.199` |
| LAN | `10.10.10.0/24` | CHR `.1`; client `.10` |
| Primary upstream | `10.255.1.0/30` | ISP `.1`; Internet simulator `.2` |
| Backup upstream | `10.255.2.0/30` | ISP `.1`; Internet simulator `.2` |
| Simulated probe targets | `203.0.113.10/32`, `203.0.113.11/32` | Loopback addresses on Internet simulator |

Implement the two provider nodes as Linux routers using `iproute2`, IPv4 forwarding, `dnsmasq` or another DHCP server, and NAT only when required by the production behavior. Ensure the simulated Internet node returns traffic via the correct upstream, using explicit routes or provider-side NAT where appropriate. Avoid overlapping subnets and ambiguous return routes. The client should have no unintended management-network default route; confirm its actual route and source address for every probe. For realistic LTE emulation, include a downstream gateway and relevant double-NAT behavior rather than assuming CHR can emulate an actual modem.

When using real configured probe IPs in an isolated replica, either adapt them explicitly or provide local simulated reachability to those addresses. Never send fault-injection traffic toward live upstream infrastructure inadvertently. Keep test endpoints deterministic and independently controllable.

### 8.1 DHCP and policy routing

A provider may advertise a gateway using DHCP option 3 or classless routes using option 121. RFC 3442 gives option 121 precedence when both are present. RouterOS `add-default-route=yes` follows that behavior; `special-classless` also installs the gateway from option 3. In supported RouterOS versions, `default-route-tables` selects the tables for lease-derived routes. Verify the exact property support, dynamic flags, route distances, and gateway resolution in the target release. See the [DHCP client reference](https://manual.mikrotik.com/docs/network-management/dhcp/client/).

Test the real controller's expectations against DHCP offer, renewal, rebinding, gateway replacement, lease loss, option 121 with and without a default route, and multiple route owners. Keep a separate management table from provider-specific probe and forwarding tables. Confirm router-originated as well as forwarded traffic uses the expected path.

FastTrack processes traffic through `main`; connections using non-main routing tables must not be treated as ordinary main-table FastTrack traffic. Verify route selection and established-flow behavior across transitions using counters and traffic evidence, not only the presence of a rule. See [RouterOS packet flow](https://manual.mikrotik.com/docs/firewall-and-quality-of-service/packet-flow-in-routeros/).

## 9. Fault injection and observability

### 9.1 Network impairment commands

Containerlab supports Linux NetEm through [`tools netem`](https://containerlab.dev/manual/impairments/). Operate on a Linux node's data interface, where the direction is explicit and the guest does not need `tc` installed. The official CHR image's wrapper is intentionally minimal and does not ship `tc`.

The following commands assume the dual-WAN scaffold has been fully configured and deployed. They target the primary provider's upstream egress (`eth2`), leaving the CHR-facing interface, DHCP server, and gateway reachable unless separately impaired.

```bash
sudo containerlab tools netem set -t wan-failover.clab.yml -n primary -i eth2 --loss 100
sudo containerlab tools netem show -t wan-failover.clab.yml
sudo containerlab tools netem set -t wan-failover.clab.yml -n primary -i eth2 --loss 25 --delay 300ms --jitter 50ms
sudo containerlab tools netem set -t wan-failover.clab.yml -n primary -i eth2 --rate 500
sudo containerlab tools netem reset -n clab-wan-failover-primary -i eth2
```

`--loss` and `--corruption` take percentages; `--rate` uses kbit/s. The delay is an egress delay, not a guaranteed end-to-end RTT. To impair the reverse direction, apply the corresponding rule to the Internet simulator's `eth1`. For a symmetric upstream blackout:

```bash
sudo containerlab tools netem set -t wan-failover.clab.yml -n primary -i eth2 --loss 100
sudo containerlab tools netem set -t wan-failover.clab.yml -n internet -i eth1 --loss 100
```

Reset both impaired interfaces after the experiment:

```bash
sudo containerlab tools netem reset -n clab-wan-failover-primary -i eth2
sudo containerlab tools netem reset -n clab-wan-failover-internet -i eth1
```

Each `netem set` invocation replaces the impairment set, rather than incrementally changing just the named property. Specify all required impairment values together. Use `netem show` and independent traffic measurements to verify effective state. Impairments are runtime state; reapply and verify after node recreation or interface replacement. The documented syntax is available in the [set](https://containerlab.dev/cmd/tools/netem/set/) and [reset](https://containerlab.dev/cmd/tools/netem/reset/) references.

### 9.2 Failure scenarios

| Scenario | Injection or observation |
| --- | --- |
| Upstream outage with Ethernet still up | Drop provider-to-Internet traffic; check local gateway remains reachable |
| Partial loss, latency, jitter, rate limit | NetEm on one or both directions; record applied values |
| Physical link failure approximation | Disable the peer's lab data interface; confirm the guest's reported running/carrier state |
| RouterOS administrative interface failure | Disable and re-enable the intended guest data port; distinguish from physical link loss |
| Probe-specific failure | Filter only selected simulated destinations or ICMP; verify unrelated services remain reachable |
| DHCP failure | Stop/reconfigure the simulated provider DHCP server; observe lease transitions |
| Flapping recovery | Alternate impairment/reset with recorded timestamps |
| Controller stop/restart | Exercise scheduler or script lifecycle without altering unrelated routes |
| Guest reboot | `/system reboot`; observe state reconstruction |
| Lab recreation | Rebuild from recorded baseline and compare observed behavior |
| Both WANs unavailable | Independently impair both providers and check failure/recovery behavior |
| Established sessions during switching | Observe continuous flows, new connections, NAT and conntrack behavior |

Example peer-interface operation (only within the lab):

```bash
docker exec clab-wan-failover-primary ip link set eth1 down
docker exec clab-wan-failover-primary ip link set eth1 up
```

This may not propagate carrier loss through the QEMU/TAP path in the same way as unplugging a real cable. Check `/interface ethernet monitor ether2 once` and interface flags in CHR. If the guest does not observe the required link state, classify the scenario as a data-path failure, not a proven physical carrier-down reproduction.

### 9.3 Timing and causal evidence

For failover/failback experiments, capture these events separately:

1. Actual fault or recovery applied at the simulator.
2. First observed failed or successful health probe.
3. Completion of the configured failure/recovery confirmation window.
4. Controller decision and route, policy, firewall, or connection-state changes.
5. First successful traffic on the selected path and any subsequent disruption.

The configured hysteresis window is not an end-to-end switching latency. Scheduler cadence, probe duration, missing observation intervals, route updates, conntrack behavior, and client recovery contribute additional time. Record a common UTC timeline and monotonic elapsed intervals where available. Do not infer a cause merely because two log timestamps are close.

Useful RouterOS observations:

```routeros
/system resource print
/interface print detail
/interface ethernet monitor ether2 once
/ip dhcp-client print detail
/ip vrf print detail
/routing table print detail
/routing rule print detail
/ip route print detail
/routing route print detail
/ip firewall mangle print stats
/ip firewall filter print stats
/ip firewall nat print stats
/ip firewall connection print detail
/system script print detail
/system scheduler print detail
/log print
```

Select only commands relevant to the investigation, and inspect the actual release's CLI if a property differs. For network evidence, use `tcpdump` on the Linux simulator/client images or host-side veth endpoints, and use controlled ICMP, DNS, HTTP, and persistent TCP/UDP flows. Collect packet captures on both sides of the relevant forwarding boundary if the selected egress or return path is disputed.

Be aware that RouterOS traffic inspection tools can alter the fast-path behavior being observed. Check counters and capture externally when measuring FastTrack effects. Compare measurements with and without instrumentation if it materially affects the result.

## 10. Reproducibility and evidence layout

Suggested layout inside an existing MikroTik project; adapt it to the project's established structure instead of creating parallel configuration sources:

```text
mikrotik/
  baseline/
    routeros-version.txt
    production-export.rsc
    SHA256SUMS
  lab/
    wan-failover.clab.yml
    configs/
      chr.rsc
    simulators/
      ...
  evidence/
    <run-id>/
      environment.txt
      timeline.log
      routeros-export.rsc
      runtime-state.txt
      traffic.pcap
      ...
```

Retain immutable inputs separately from generated laboratory state. Record the host architecture, kernel, Docker and Containerlab versions, guest RouterOS version and packages, resolved image digests, acceleration mode, resource settings, topology/configuration checksums, and simulated endpoint definitions. Keep run-specific outputs outside the generated `clab-*` directory if they must survive cleanup.

For each investigation:

- State the question, expected behavior, relevant production baseline, and lab adaptations.
- Establish initial reachability and routing before applying a fault.
- Capture observations that can distinguish the competing explanations.
- Restore the original lab state or recreate it and repeat when results are ambiguous.
- Preserve relevant commands, logs, exact configuration changes, and observed outcomes.
- Separate direct observations, supported conclusions, unresolved hypotheses, and recommended changes.

Do not label a topology, configuration, or repair as validated solely because it parses, imports, or reaches a healthy container state. Report the exact runtime checks performed and their outcomes. The examples in this reference are documentation-reviewed, not execution-certified.

## 11. Laboratory fidelity and limitations

| Capability | Expected fidelity / limitation |
| --- | --- |
| RouterOS scripts, schedulers, routing, firewall, DHCP and NAT | Suitable for version-matched functional experiments; validate the exact feature and configuration |
| VRFs, PBR, recursive routing, failover and failback | Suitable for controlled logic reproduction, subject to management isolation and realistic upstream behavior |
| Connection tracking and FastTrack | Functional validation may be possible; do not extrapolate hardware forwarding performance |
| Physical Ethernet link state | Requires explicit proof of propagation through virtual NICs |
| Switch-chip forwarding, hardware offload, hardware counters | Not a substitute for the target RouterBOARD device |
| LTE modem, radio, PHY and electrical link faults | Model their network-visible effects; use physical hardware for device-specific behavior |
| CPU utilization, throughput and latency | Influenced by virtual CPU scheduling, KVM/TCG, host load, CHR traffic cap and virtual NICs |
| Reboot and persistence | Guest, container and complete lab recreation are distinct failure modes |
| Production export portability | Hardware references and launcher-owned management configuration require adaptation |

Use CHR primarily to establish software behavior and causal relationships. A discrepancy observed on CHR may be a genuine RouterOS/configuration issue or an artifact of the virtual environment. For device-specific conclusions, correlate with observations from the physical target.

## 12. Troubleshooting quick reference

| Symptom | Investigation |
| --- | --- |
| `mikrotik_chr` kind is unknown | Check Containerlab version; use a release that supports the official image |
| Image cannot run | Check registry tag, architecture, Docker runtime, and available virtualization support |
| Slow boot | Inspect QEMU acceleration, host memory/CPU pressure, and launcher timeout logs |
| Node running but not ready | Inspect `docker logs`, health state, management reachability, import failures, and missing NIC messages |
| `docker exec` cannot execute RouterOS CLI | Enter the guest through SSH, REST or serial console |
| Startup config partially applied | Locate first failed command; repair the fixture and start from a known clean state |
| Changed startup file appears ignored | Inspect generated/saved configuration precedence; perform a clean redeploy when required |
| Management unreachable after import | Check reserved VRF, interface, service binding and credentials; recover via serial console if possible |
| Management works but simulated Internet fails | Check data-plane route tables, interface roles, addressing, forwarding, firewall, and reverse routes |
| Failure scenario has no effect | Confirm probe traverses the impaired interface, direction, applied qdisc, and lack of alternative path |
| Links disappear after container restart | Restore using Containerlab lifecycle commands; recheck interface and Linux node configuration |
| Throughput near 1 Mbit/s | Check CHR tier before diagnosing forwarding performance |

## 13. Integration guidance for the MikroTik skill

Use this file as a supporting reference, not as the primary skill instruction file. Load it when a task benefits from reproducing RouterOS behavior in a local lab: configuration changes, scripting, DHCP, routing, firewall rules, PBR, failover, or regression investigation.

The agent should select the smallest topology capable of answering the question, prefer a suitable existing runtime, and match the target RouterOS version. Containerlab is a declarative option, not a replacement for verified native QEMU procedures or an exemption from the common deployment and recovery gates. Inspect existing project artifacts and host facilities before introducing a new lab. Do not hard-code the example WAN roles, addresses, image version, or filesystem paths as universal requirements. Do not change the physical device merely to reproduce a failure. A successful virtual lab experiment does not authorize a production rollout or prove hardware equivalence.

Keep this reference updated when the official image, Containerlab kind, RouterOS import semantics, or runtime behavior changes. Resolve implementation-specific claims against the installed versions and report any unverified assumptions.

## 14. Primary references

All links were reviewed on 2026-12-10. Living documentation may describe capabilities newer than an installed release.

- MikroTik: [Official CHR Docker image](https://hub.docker.com/r/mikrotik/chr), [image tags and platform metadata](https://hub.docker.com/r/mikrotik/chr/tags).
- MikroTik: [CHR installation and resource requirements](https://manual.mikrotik.com/docs/getting-started/installation-and-upgrade/install/chr-installation/), [CHR operational limits](https://manual.mikrotik.com/docs/getting-started/routeros-licensing/chr/chr-licensing/).
- Containerlab: [Release 0.82](https://containerlab.dev/rn/0.82/), [official CHR node kind](https://containerlab.dev/manual/kinds/mikrotik_chr/), [installation](https://containerlab.dev/install/).
- Containerlab: [Linux nodes](https://containerlab.dev/manual/kinds/linux/), [node configuration](https://containerlab.dev/manual/nodes/), [configuration management](https://containerlab.dev/manual/config-mgmt/).
- Containerlab: [deploy](https://containerlab.dev/cmd/deploy/), [restart](https://containerlab.dev/cmd/restart/), [save](https://containerlab.dev/cmd/save/), [destroy](https://containerlab.dev/cmd/destroy/), [redeploy](https://containerlab.dev/cmd/redeploy/), [exec](https://containerlab.dev/cmd/exec/).
- Containerlab: [link impairments](https://containerlab.dev/manual/impairments/), [netem set](https://containerlab.dev/cmd/tools/netem/set/), [netem reset](https://containerlab.dev/cmd/tools/netem/reset/), [management networks](https://containerlab.dev/manual/network/).
- MikroTik: [RouterOS configuration management](https://manual.mikrotik.com/docs/getting-started/configuration-management/), [DHCP client](https://manual.mikrotik.com/docs/network-management/dhcp/client/), [DHCP server](https://manual.mikrotik.com/docs/network-management/dhcp/server/), [RouterOS packet flow](https://manual.mikrotik.com/docs/firewall-and-quality-of-service/packet-flow-in-routeros/).
