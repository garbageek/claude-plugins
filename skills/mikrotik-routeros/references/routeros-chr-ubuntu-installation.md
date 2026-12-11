# RouterOS CHR on Ubuntu Server — Installation and Isolated WAN Lab

The topology below uses example addresses, not a site configuration. Its two-router path was exercised on Ubuntu 24.04.3 with QEMU/KVM 8.2.2 from LXD, dnsmasq 2.91, and clean CHR 7.25.2 and 7.19.3 RAW images converted to QCOW2. The DHCP lease, namespace isolation, keys, PRIMARY/BACKUP/PRIMARY HTTP checks and offline snapshot commands were observed in that replay. The explicit shell failure handling in this revision has not been re-executed against CHR. This minimal baseline does not itself implement autonomous failover. Follow the [deployment validation gate](deployment-validation.md) for a real staged change.

## Select the runtime

This native QEMU walkthrough uses x86_64 CHR virtual machines. For declarative Docker/Containerlab labs and image platform options, see [CHR with Docker and Containerlab](chr-containerlab.md). Prefer an existing suitable runtime. For the native setup, use a working QEMU/KVM installation, including an existing LXD-hosted QEMU if it can safely access KVM and TAP in an isolated network. Do not install a second hypervisor or change the host's physical interfaces merely to build a lab. Match the target RouterOS release, not the latest release. A two-router lab can use two vCPUs and 1024 MiB RAM per guest; the free CHR tier's documented egress cap is sufficient for functional checks, not hardware throughput estimates.

On an Ubuntu x86_64 host, check:

```bash
uname -m; cat /etc/os-release; free -h; df -h "$HOME"
command -v qemu-system-x86_64 qemu-img dnsmasq ip curl unzip ssh ssh-keygen ssh-keyscan timeout python3
ls -l /dev/kvm /dev/net/tun
```

Only if prerequisites are absent, install the required packages after reviewing the package transaction:

```bash
sudo apt update
sudo apt install qemu-system-x86 qemu-utils unzip curl cpu-checker iproute2 dnsmasq-base python3 openssh-client
kvm-ok
qemu-system-x86_64 --version
```

If KVM is unavailable, inspect host virtualization support/permissions. Where appropriate, obtain access via the host's KVM group and a new login, or use QEMU TCG (`-accel tcg -cpu max` in place of KVM/host CPU). Do not compare TCG performance to a physical router.

If reusing an LXD snap on the host, its QEMU may not be on `PATH`. Check the actual binary, shared libraries and firmware directory; exact snap layout is package-specific. On the verified host the following worked for the namespaced guests:

```bash
snap=/snap/lxd/current
libs="$snap/lib:$snap/lib/x86_64-linux-gnu:$snap/lib/x86_64-linux-gnu/ceph"
env LD_LIBRARY_PATH="$libs" "$snap/bin/qemu-system-x86_64" --version
env LD_LIBRARY_PATH="$libs" "$snap/bin/qemu-img" --version
sudo runuser -u "$USER" -g "$(id -gn)" -G kvm -- test -w /dev/kvm
```

For commands below, invoke `qemu-img` through that `env` and path. In the namespaced QEMU commands, the verified launcher prefix was:

```bash
sudo ip netns exec ros-lab runuser -u "$USER" -g "$(id -gn)" -G kvm -- \
  env LD_LIBRARY_PATH="$libs" "$snap/bin/qemu-system-x86_64" -L "$snap/share/qemu"
```

Append the guest arguments below to that prefix. Do not modify global library paths or group membership merely to run a one-off lab. Verify TAP ownership separately.

## Obtain and boot CHR

The following examples pin the versions used in the original experiment (primary 7.25.2, backup 7.19.3); change them to the observed target releases for a different lab. Download official x86_64 RAW disk archives from [CHR downloads](https://mikrotik.com/download/chr) or [the archive](https://mikrotik.com/download/archive). A RAW image already contains RouterOS; no installation onto the Ubuntu system disk is needed.

Use a fresh private directory. These examples use `~/routeros-chr-lab` in every terminal; choose another unused directory consistently if that one already exists. Reusing an old working disk does not validate installation from an official image.

```bash
mkdir -m 700 "$HOME/routeros-chr-lab" && cd "$HOME/routeros-chr-lab" || exit 1
for v in 7.25.2 7.19.3; do (set -e; f="chr-$v.img.zip"; curl -fL --retry 2 -o "$f" "https://download.mikrotik.com/routeros/$v/$f"; unzip -t "$f"; unzip -n "$f"; test -f "chr-$v.img"; sha256sum "$f" "chr-$v.img") || exit 1; done
test ! -e primary.qcow2 && qemu-img convert -f raw -O qcow2 chr-7.25.2.img primary.qcow2 || exit 1
test ! -e backup.qcow2 && qemu-img convert -f raw -O qcow2 chr-7.19.3.img backup.qcow2 || exit 1
qemu-img info primary.qcow2 && qemu-img info backup.qcow2 || exit 1
```

Do not overwrite existing disks. Verify the archive and compare vendor checksums if published; locally computed hashes identify the downloaded bytes. Verify image/boot requirements of the chosen version. If the official archive is unavailable, do not silently substitute a different release.

For a disposable one-VM smoke check, use its own disk and an unused loopback port:

```bash
test ! -e smoke.qcow2 && qemu-img convert -f raw -O qcow2 chr-7.25.2.img smoke.qcow2 || exit 1
qemu-system-x86_64 -name ros-smoke -enable-kvm -cpu host -smp 2 -m 1024 -drive file=smoke.qcow2,format=qcow2,if=virtio -nic user,model=virtio-net-pci,restrict=on,ipv6=off,hostfwd=tcp:127.0.0.1:22222-:22 -display curses -serial none -monitor none
```

Use the guest console for initial login/password setup and verify `/system/resource/print`, `/system/identity/print`, `/ip/address/print` and `/ip/dhcp-client/print detail`. From another terminal, try `ssh -p 22222 admin@127.0.0.1` after the guest has an address. `restrict=on` blocks ordinary guest access to host/external networks; an explicit port forward is the intended exception. This is a CLI smoke check, not a failover environment. If boot fails, check the selected image and firmware requirements. For UEFI, use the host's matching OVMF CODE/VARS files with a private writable VARS copy per guest; inspect `dpkg -L ovmf` rather than guessing paths. If serial output is absent, inspect the guest VGA console. Shut down the guest cleanly before reusing its disk.

The fresh 7.25.2 and 7.19.3 RAW images in the replay showed their initial login on VGA while the headless serial-only sessions stayed silent. Start with VGA on an interactive host terminal or a tmux pane (`-display curses`, if present in `qemu-system-x86_64 -display help`). If curses is unavailable, use another local VGA frontend or a private Unix-socket viewer; do not expose a VNC port on the LAN. Check the visible prompts after entering `admin` with the initial empty password, answering the license prompt, and setting a unique password. Wait for each prompt; pasting a batch of CLI lines into a VGA console can lose input. If serial access is needed, enable it in the new guest from VGA, verify it, and then use `-display none -chardev stdio,id=serial0,signal=off -serial chardev:serial0` on the next boot. `signal=off` sends control keys to RouterOS instead of terminating QEMU.

## Isolated two-router topology

Three bridges and two provider namespaces exist entirely outside the host's root network namespace. Use synthetic endpoints in both provider namespaces so the same destination can be reached through either path and return a distinct label. Never connect any bridge or veth here to the real LAN.

```text
ros-link (DHCP, 192.0.2.1/24) -- br-link -- primary CHR WAN
                                             primary LAN 10.200.0.4/16
ros-lab client 10.200.0.30/16 -- br-lan -----+
                                             backup LAN 10.200.0.2/16
ros-lte (198.51.100.1/24) ------- br-lte ---- backup CHR WAN
```

Both provider namespaces own 203.0.113.10 and 203.0.113.11 on loopback. These are documentation addresses used as synthetic health endpoints, not Internet servers. The client stays on the primary gateway during actual failover evaluation. For an exact project whose probe IPs or addresses differ, duplicate them **only** within verified isolated namespaces and adapt the fixtures accordingly.

### Create the isolated network

Capture root-namespace `ip -j link show`, `ip -j address show` and `ip -j route show table all` output before setup for the later isolation comparison. Inspect `sudo ip netns list` first. The three names below must be unused; if they already exist, inspect ownership and resume or clean up the known lab rather than overwriting it. Run the following only for a new lab, as the normal management user with sudo:

```bash
(
  set -e
  ns_list=$(sudo ip netns list)
  if printf '%s\n' "$ns_list" | awk '$1 ~ /^(ros-lab|ros-link|ros-lte)$/ { exists=1 } END { exit !exists }'; then
    printf '%s\n' 'One or more lab namespace names are in use; stop and identify them.' >&2
    exit 1
  fi
  for ns in ros-lab ros-link ros-lte; do sudo ip netns add "$ns"; sudo ip -n "$ns" link set lo up; done
  for br in br-lan br-link br-lte; do sudo ip -n ros-lab link add "$br" type bridge; sudo ip -n ros-lab link set "$br" up; done
  for pair in p-lan:br-lan p-wan:br-link b-lan:br-lan b-wan:br-lte; do
    tap="${pair%:*}"; br="${pair#*:}"
    sudo ip -n ros-lab tuntap add dev "$tap" mode tap user "$USER"
    sudo ip -n ros-lab link set "$tap" master "$br"
    sudo ip -n ros-lab link set "$tap" up
  done
  sudo ip -n ros-lab link add v-link type veth peer name wan0 netns ros-link
  sudo ip -n ros-lab link set v-link master br-link
  sudo ip -n ros-lab link set v-link up
  sudo ip -n ros-link link set wan0 up
  sudo ip -n ros-lab link add v-lte type veth peer name wan0 netns ros-lte
  sudo ip -n ros-lab link set v-lte master br-lte
  sudo ip -n ros-lab link set v-lte up
  sudo ip -n ros-lte link set wan0 up
  sudo ip -n ros-lab address add 10.200.0.30/16 dev br-lan
  sudo ip -n ros-link address add 192.0.2.1/24 dev wan0
  sudo ip -n ros-lte address add 198.51.100.1/24 dev wan0
  for ns in ros-link ros-lte; do
    sudo ip -n "$ns" address add 203.0.113.10/32 dev lo
    sudo ip -n "$ns" address add 203.0.113.11/32 dev lo
  done
)
```

Check `sudo ip -n ros-lab -br address`, `sudo ip -n ros-lab link show`, and the routes/interfaces in both provider namespaces. No physical interface or external default route should appear. Compare root-namespace interfaces and routes to the preflight snapshot. Do not proceed if isolation is not established.

### Emulate the primary DHCP provider

Run dnsmasq in a separate terminal, within its provider namespace (not a new system-wide service). `dnsmasq-base` supplies the binary without requiring the system daemon.

```bash
cd "$HOME/routeros-chr-lab" || exit 1
sudo ip netns exec ros-link dnsmasq --conf-file=/dev/null --keep-in-foreground --port=0 --interface=wan0 --bind-interfaces --dhcp-range=192.0.2.66,192.0.2.66,255.255.255.0,5m --dhcp-option=3,192.0.2.1 --dhcp-leasefile="$PWD/link.leases" --pid-file="$PWD/link-dhcp.pid" --log-dhcp
```

For rebind/option 121 scenarios alter only this lab DHCP server and record actual received options/routes. Consult the local `dnsmasq --help dhcp` and man page to construct classless-route fixtures; verify with the guest's lease and RIB. Do not perturb an actual ISP DHCP server.

### Boot the two guests

Run each command in a separate terminal/tmux session in the lab namespace. Use different disks, stable MACs and explicit TAP attachments; do not attach the real WAN interface.

```bash
cd "$HOME/routeros-chr-lab" || exit 1
sudo ip netns exec ros-lab runuser -u "$USER" -- qemu-system-x86_64 -name ros-primary -enable-kvm -cpu host -smp 2 -m 1024 -drive file=primary.qcow2,format=qcow2,if=virtio -netdev tap,id=wan,ifname=p-wan,script=no,downscript=no -device virtio-net-pci,netdev=wan,mac=52:54:00:fa:01:01,romfile= -netdev tap,id=lan,ifname=p-lan,script=no,downscript=no -device virtio-net-pci,netdev=lan,mac=52:54:00:fa:01:02,romfile= -display curses -serial none -monitor none
```

```bash
cd "$HOME/routeros-chr-lab" || exit 1
sudo ip netns exec ros-lab runuser -u "$USER" -- qemu-system-x86_64 -name ros-backup -enable-kvm -cpu host -smp 2 -m 1024 -drive file=backup.qcow2,format=qcow2,if=virtio -netdev tap,id=wan,ifname=b-wan,script=no,downscript=no -device virtio-net-pci,netdev=wan,mac=52:54:00:fa:02:01,romfile= -netdev tap,id=lan,ifname=b-lan,script=no,downscript=no -device virtio-net-pci,netdev=lan,mac=52:54:00:fa:02:02,romfile= -display curses -serial none -monitor none
```

### Minimal guest baseline

Only in the consoles of the newly created, isolated guests. Set distinct lab credentials. Confirm the observed version and map interfaces by MAC before any writes. These snippets assume a clean CHR with no custom bridge, NAT, addresses or rules, and replace its initial DHCP client. Never run them on a production router.

Primary:

```routeros
/system/identity/set name=primary-lab
/ip/dhcp-client/remove [find]
/interface/ethernet/set [find where mac-address="52:54:00:FA:01:01"] name=sfp1
/interface/ethernet/set [find where mac-address="52:54:00:FA:01:02"] name=lan1
/interface/bridge/add name=bridge
/interface/bridge/port/add bridge=bridge interface=lan1
/ip/address/add address=10.200.0.4/16 interface=bridge
/interface/list/add name=LAN
/interface/list/add name=WAN
/interface/list/member/add list=LAN interface=bridge
/interface/list/member/add list=WAN interface=sfp1
/ip/dhcp-client/add interface=sfp1 add-default-route=yes use-peer-dns=no use-peer-ntp=no disabled=no
/ip/firewall/nat/add chain=srcnat action=src-nat to-addresses=192.0.2.66 out-interface-list=WAN ipsec-policy=out,none
/ip/firewall/filter/add chain=forward action=fasttrack-connection connection-state=established,related
/ip/firewall/filter/add chain=forward action=accept connection-state=established,related,untracked
/ip/firewall/filter/add chain=forward action=drop connection-state=invalid
/ip/firewall/filter/add chain=forward action=drop connection-state=new connection-nat-state=!dstnat in-interface-list=WAN
```

Confirm the DHCP lease actually matches 192.0.2.66/24 and gateway 192.0.2.1 before relying on fixed SNAT. DHCP retries may be in progress immediately after configuring the interface; wait for `bound`, then verify the active route and resolved next hop. Observe the actual DHCP client name, not an assumed default name. Keep the same NIC MACs after restoring a snapshot: changing them on a reused CHR disk can create new interface records; old bindings need not follow.

Backup:

```routeros
/system/identity/set name=backup-lab
/ip/dhcp-client/remove [find]
/interface/ethernet/set [find where mac-address="52:54:00:FA:02:01"] name=lte1
/interface/ethernet/set [find where mac-address="52:54:00:FA:02:02"] name=lan1
/interface/bridge/add name=bridge1
/interface/bridge/port/add bridge=bridge1 interface=lan1
/ip/address/add address=10.200.0.2/16 interface=bridge1
/ip/address/add address=198.51.100.66/24 interface=lte1
/ip/route/add dst-address=0.0.0.0/0 gateway=198.51.100.1 distance=2
/interface/list/add name=WAN
/interface/list/member/add list=WAN interface=lte1
/ip/firewall/nat/add chain=srcnat action=masquerade out-interface-list=WAN ipsec-policy=out,none
/ip/firewall/filter/add chain=forward action=fasttrack-connection connection-state=established,related
/ip/firewall/filter/add chain=forward action=accept connection-state=established,related,untracked
/ip/firewall/filter/add chain=forward action=drop connection-state=invalid
/ip/firewall/filter/add chain=forward action=drop connection-state=new connection-nat-state=!dstnat in-interface-list=WAN
```

Here `sfp1` and `lte1` are names of virtual Ethernet devices, not actual SFP or LTE hardware. For the production-package rehearsal reconstruct all relevant baseline objects (including DNAT, script names, LAN DHCP, lists, rules and LED/Netwatch dependencies) from a sanitized text export. Never load a physical router's binary backup into CHR. Make substitutions explicit and check the exact preflight requirements; do not strip checks merely to make a minimal lab pass.

### Verify reachability and path selection

```bash
sudo ip -n ros-lab route add default via 10.200.0.4 dev br-lan
sudo ip netns exec ros-lab ping -c 2 10.200.0.4
sudo ip netns exec ros-lab ping -c 2 10.200.0.2
sudo ip netns exec ros-lab ping -c 2 203.0.113.10
```

Use a new lab-only SSH key and host-key file, never the real router alias or login key. Establish the guest addresses and NIC identities from their consoles first. With only the expected lab participants present, enroll both host keys on the isolated segment. A key scan on an untrusted or production network would not establish identity. In the exercise, 7.25.2 presented an Ed25519 host key and the fresh 7.19.3 guest presented an RSA host key; the login key was Ed25519 on both.

```bash
cd "$HOME/routeros-chr-lab" || exit 1
test ! -e lab_ed25519 && ssh-keygen -q -t ed25519 -N '' -f lab_ed25519 || exit 1
(umask 077; set -C; sudo ip netns exec ros-lab ssh-keyscan -T 4 -t ed25519,rsa 10.200.0.4 10.200.0.2 > known_hosts) || exit 1
ssh-keygen -lf known_hosts
ssh-keygen -F 10.200.0.4 -f known_hosts >/dev/null || exit 1
ssh-keygen -F 10.200.0.2 -f known_hosts >/dev/null || exit 1
```

Display the public key on the host with `cat lab_ed25519.pub`. In each guest's local console, use the entire public-key line in place of the placeholder below. This enrollment needs no SSH password access and does not expose the private key to the guest.

```routeros
/file/add name=lab_ed25519.pub type=file contents="PUBLIC KEY LINE FROM lab_ed25519.pub"
/user/ssh-keys/import user=admin public-key-file=lab_ed25519.pub
/user/ssh-keys/print where user=admin
/file/remove [find where name="lab_ed25519.pub"]
```

Verify the expected identity (`primary-lab` at 10.200.0.4 and `backup-lab` at 10.200.0.2) through a fresh, public-key-only connection to each guest; do not weaken strict checking when a host key is missing:

```bash
cd "$HOME/routeros-chr-lab" || exit 1
for guest in 10.200.0.4 10.200.0.2; do
  sudo ip netns exec ros-lab runuser -u "$USER" -- timeout 12s ssh -T -F /dev/null -S none -o ControlMaster=no -o BatchMode=yes -o PreferredAuthentications=publickey -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=5 -o GlobalKnownHostsFile=/dev/null -o UserKnownHostsFile="$PWD/known_hosts" -i "$PWD/lab_ed25519" "admin@$guest" '/system/identity/print' || exit 1
done
```

Create distinct HTTP endpoints and run the two servers in separate foreground terminals:

```bash
mkdir -p "$HOME/routeros-chr-lab/link-www" "$HOME/routeros-chr-lab/lte-www"
printf 'PRIMARY\n' > "$HOME/routeros-chr-lab/link-www/index.html"
printf 'BACKUP\n' > "$HOME/routeros-chr-lab/lte-www/index.html"
sudo ip netns exec ros-link runuser -u "$USER" -- python3 -m http.server 8080 --bind 203.0.113.10 --directory "$HOME/routeros-chr-lab/link-www"
```

```bash
sudo ip netns exec ros-lte runuser -u "$USER" -- python3 -m http.server 8080 --bind 203.0.113.10 --directory "$HOME/routeros-chr-lab/lte-www"
```

```bash
sudo ip netns exec ros-lab curl --noproxy '*' -fsS --max-time 5 http://203.0.113.10:8080/
```

Expect PRIMARY. For the initial fixture check only, the following validates PRIMARY, temporarily changes the **lab client** default to 10.200.0.2, checks BACKUP, restores 10.200.0.4 and rechecks PRIMARY. On an intermediate error it attempts to restore the primary route and reports failure. The actual failover rehearsal must leave the client default unchanged.

```bash
(
  set -e
  check_path() {
    body=$(sudo ip netns exec ros-lab curl --noproxy '*' -fsS --max-time 5 http://203.0.113.10:8080/) || return 1
    printf '%s\n' "$body"
    [ "$body" = "$1" ]
  }
  check_path PRIMARY
  trap 'rc=$?; sudo ip -n ros-lab route replace default via 10.200.0.4 dev br-lan || rc=1; exit "$rc"' EXIT
  sudo ip -n ros-lab route replace default via 10.200.0.2 dev br-lan
  check_path BACKUP
  sudo ip -n ros-lab route replace default via 10.200.0.4 dev br-lan
  trap - EXIT
  check_path PRIMARY
)
```

### Exercise the real deployment

Use the [acceptance matrix](deployment-validation.md) and add local UDP, DNS and authorized DNAT fixtures relevant to the actual package. Record original and reply tuples on both routers. HTTP labels identify the path but do not prove real public DNS/TLS or operator CGNAT.

For timing work, distinguish full packet loss behind an intact gateway from making only ICMP fail. In the latter case, filter only echo-request for the selected synthetic destinations inside the provider namespace; preserve HTTP as an independent ground-truth check. Apply latency/loss to that namespace's veth using `tc netem`. Record each impairment and remove only the lab-owned qdisc/rules before comparing profiles. See [WAN health and timing](wan-health-timing.md).

For soft outage, remove only the primary provider's synthetic addresses, leaving its gateway and DHCP alive:

```bash
sudo ip -n ros-link address del 203.0.113.10/32 dev lo
sudo ip -n ros-link address del 203.0.113.11/32 dev lo
```

Restore them:

```bash
sudo ip -n ros-link address add 203.0.113.10/32 dev lo
sudo ip -n ros-link address add 203.0.113.11/32 dev lo
```

For hard outage, disable and re-enable `sfp1` **inside primary-lab**, verify the guest's actual observed state, and measure switching. Removing a TAP backend need not produce the same guest carrier state as unplugging a physical cable. Exercise failure/rollback and DHCP generation changes using local fixtures. Never unplug the real host WAN to emulate a lab fault.

## Preserve and reset the lab

Shut down both guests from their consoles with `/system/shutdown` and confirm the shutdown prompt. Confirm QEMU has exited before taking or restoring disk snapshots. If snapshot creation fails on either disk, reconcile both snapshot lists before retrying; do not assume the pair was created:

```bash
cd "$HOME/routeros-chr-lab" || exit 1
qemu-img snapshot -c baseline primary.qcow2 && qemu-img snapshot -c baseline backup.qcow2 || exit 1
qemu-img snapshot -l primary.qcow2 && qemu-img snapshot -l backup.qcow2 || exit 1
```

A reset discards subsequent guest changes; do not use it on running disks. Confirm that both baseline snapshots exist before applying either. If either operation fails, stop and reconcile both disks before booting either guest:

```bash
cd "$HOME/routeros-chr-lab" || exit 1
qemu-img snapshot -l primary.qcow2 && qemu-img snapshot -l backup.qcow2 || exit 1
```

Only after confirming the expected baseline in both lists, run:

```bash
cd "$HOME/routeros-chr-lab" || exit 1
qemu-img snapshot -a baseline primary.qcow2 && qemu-img snapshot -a baseline backup.qcow2 || exit 1
```

If using UEFI, retain the corresponding per-VM VARS state as well. Save the lab setup, sanitized baseline, versions, observed host paths and exact script revision in user-owned project documentation. Keep it reusable across sessions; no automatic service is required. Stop only owned lab processes; check `sudo ip netns pids ros-lab`, `ros-link` and `ros-lte` before deleting namespaces. Delete only those confirmed to belong to this lab, after the associated processes stop. Retain disks and archive as appropriate.

## References and limits

- MikroTik: [CHR installation](https://manual.mikrotik.com/docs/getting-started/installation-and-upgrade/install/chr-installation/), [CHR downloads](https://mikrotik.com/download/chr), [version archive](https://mikrotik.com/download/archive).
- QEMU: [network emulation](https://www.qemu.org/docs/master/system/devices/net.html), [invocation reference](https://www.qemu.org/docs/master/system/qemu-manpage.html).
- Ubuntu: [ip-netns(8)](https://manpages.ubuntu.com/manpages/jammy/man8/ip-netns.8.html), [dnsmasq(8)](https://manpages.ubuntu.com/manpages/jammy/man8/dnsmasq.8.html).
- Practical examples: [mikropkl QEMU guide](https://github.com/tikoci/mikropkl/blob/main/Files/QEMU.md), [quickchr](https://github.com/tikoci/quickchr). Reuse relevant virtual-machine techniques, not networking commands that attach to a live LAN.

CHR provides real RouterOS scripting, routing and firewall behavior. It is not an emulator of a particular switch ASIC, SFP, LTE modem, radio backbone, CPU timing or operator. Match software versions and report the remaining hardware/ISP verification separately.
