# Stack scout: running PAI OS on owners' existing computers (dual-boot, side-by-side, host agent)

Date: 2026-11-27. Fixed constraint: PAI OS = Fedora bootc image + greenboot-rs + Podman Quadlets + SELinux. This doc fits around that choice; it does not reopen it.

Health data pulled live via `gh api` on 2026-11-27. Doc links are official project docs; items marked UNVERIFIED need a hands-on test before we rely on them.

## 1. Health table (live)

| Project | Stars | Last push | Latest release | License | Verdict |
|---|---|---|---|---|---|
| bootc-dev/bootc | 2.4k | 2026-11-27 | v1.17.5 (2026-11-20) | Apache-2.0/MIT dual | Adopt (core) |
| osbuild/bootc-image-builder (BIB) | 458 | 2026-11-28 | rolling container tags | Apache-2.0 | Adopt (disk images) |
| osbuild/image-builder (CLI; `image-builder-cli` repo archived 2026-09, moved here) | 93 | 2026-11-27 | — | Apache-2.0 | Trial (installer ISOs) |
| fedora-iot/greenboot-rs | 39 | 2026-11-24 | v0.16.7 (2026-11-24) | BSD-3 | Keep (already chosen) |
| AsahiLinux/asahi-installer | 961 | 2026-11-24 | no GH releases | MIT | Adopt for Mac lane, with caveats |
| utmapp/UTM | 37k | 2026-11-18 | v5.0.9-2 | Apache-2.0 | Adopt (Mac GUI VM) |
| lima-vm/lima (CNCF) | 22k | 2026-11-27 | v2.3.0 (2026-11-06) | Apache-2.0 | Adopt (Mac headless VM) |
| openai/tart (was cirruslabs/tart) | 8k | 2026-11-17 | 2.42.0 | "Other" (Fair Source, paid above usage tier) | Reject (license, org churn) |
| containers/podman (now podman-container-tools org) | 33k | 2026-11-27 | v6.2.1 (2026-11-24) | Apache-2.0 | Adopt for dev only |
| libvirt/libvirt | 1.8k | 2026-11-26 | tags only | LGPL-2.1 | Adopt (Linux VM) |
| microsoft/WSL | 34k | 2026-11-27 | 3.0.5 (2026-11-03) | MIT | Fallback only (no systemd-boot of bootc) |
| osquery/osquery (LF) | 24k | 2026-11-25 | 5.24.1 (2026-10-29) | Apache-2.0 / GPL-2.0 dual | Adopt (read-only inventory) |
| fleetdm/fleet | 7.3k | 2026-11-28 | v4.96.0 | MIT core + commercial EE dirs | Trial (multi-host only) |
| wazuh/wazuh | 18k | 2026-11-28 | v4.14.11 | GPL-2.0 | Defer (heavy server stack) |
| crowdsecurity/crowdsec | 16k | 2026-11-27 | v1.8.2 | MIT | Adopt (Linux/PAI side), opt-in on host |
| CISOfy/lynis | 17k | 2026-11-20 | 3.1.7 (2026-06) | GPL-3.0 | Adopt as on-demand audit (exec, not linked) |
| northpolesec/santa (maintained fork) | 0.9k | 2026-11-24 | 2026.10 | Apache-2.0 | Trial (macOS allowlisting) |
| google/santa | 4.5k | 2025-02 | archived | Apache-2.0 | Reject (archived) |
| latchset/clevis | 1.3k | 2026-11-18 | v25 | GPL-3.0 | Prefer systemd-cryptenroll instead |

## 2. Lane (a): true dual-boot

### Install mechanism
- **`bootc install to-filesystem`** (docs: https://bootc-dev.github.io/bootc/bootc-install.html). Installs the image into an already-prepared, mounted root filesystem. This is the right primitive for dual-boot: we partition (shrink + create), then bootc only writes into our partitions. `to-disk` wipes the whole disk: never use it in this lane. `to-existing-root` replaces the running OS: not this lane either.
- **Anaconda / image-builder ISO with `ostreecontainer` kickstart** (Fedora docs: https://docs.fedoraproject.org/en-US/bootc/bare-metal/). Anaconda has a mature, tested "install alongside / shrink" partitioning UI and handles shim + Secure Boot + ESP sharing. **Recommended for x86_64**: build an installer ISO with BIB `--type anaconda-iso` (or image-builder), kickstart `ostreecontainer --url=<our image>`, manual partitioning so the user picks free space. Lower risk than writing our own partitioner.
- **Partition shrink safety**: never shrink from our own code. Windows: user shrinks C: in Disk Management (handles NTFS, BitLocker-aware) after suspending BitLocker and saving the recovery key. macOS: Asahi installer does the APFS resize. Linux: shrink offline from the installer only, ext4 only (XFS cannot shrink). Mandatory: full backup prompt + verified recovery key before any partition step.
- **Secure Boot**: Fedora's shim is Microsoft-signed, so Fedora bootc images boot with Secure Boot on x86_64 (bootupd manages shim/grub; https://github.com/coreos/bootupd). Custom kernel modules (e.g. NVIDIA) need MOK enrollment: avoid for v1. Windows 11 PCs with "Secured-core" / 3rd-party CA disabled need the user to enable "Microsoft UEFI CA" in firmware: document.
- **TPM2 LUKS**: use `systemd-cryptenroll --tpm2-device=auto --tpm2-pcrs=7` (systemd built-in, https://www.freedesktop.org/software/systemd/man/systemd-cryptenroll.html) rather than clevis. PCR 7 only (Secure Boot state) so bootc updates of kernel/initrd do not break unlock; keep a recovery key. Pitfall: on dual-boot, Windows BitLocker also seals to PCR 7/11; firmware updates can trigger both to ask for recovery keys. UNVERIFIED with bootc composefs/UKI path.

### Per OS
| Host | Path | Status |
|---|---|---|
| x86_64 Windows PC | User shrinks C: + suspends BitLocker → boot PAI installer USB (BIB anaconda-iso) → install to free space, share existing ESP → grub/shim menu chains Windows Boot Manager | Recommended. Mature (same as Fedora Workstation dual-boot). |
| x86_64 Linux (Dell) | Same installer ISO, free space from live shrink; or `bootc install to-filesystem` onto a spare disk/partition from the running Linux via `podman run --privileged ... bootc install to-filesystem` | Recommended. Spare-disk variant is lowest risk. |
| Apple Silicon (mbp-2023) | Asahi installer (`curl https://alx.sh | sh` from macOS) creates APFS-resized partition + stub macOS for boot policy; Fedora Asahi Remix 42+ installs. Then **convert to bootc**: Asahi publishes no official bootc base. Options: (1) build our image `FROM` a community Asahi bootc base (Universal Blue / "asahi-atomic" efforts, UNVERIFIED maturity), or (2) install Fedora Asahi Remix, then `bootc install to-existing-root` into that Asahi partition only. Needs Asahi kernel + m1n1/U-Boot firmware handling, which bootupd does not manage. | **Experimental**. M3 (2023 MBP may be M2 or M3): Asahi supports M1/M2 only; **M3 is unsupported** as of last check (https://asahilinux.org/fedora/#device-support). Check `sysctl machdep.cpu.brand_string` first. No Secure Boot / TPM on Asahi; LUKS by passphrase only. |

## 3. Lane (b): side-by-side VM / container (recommended default)

Build artifacts once with BIB: `--type qcow2` (KVM/UTM/Lima), `--type raw`, `--type vhd`/`vhdx` UNVERIFIED for Hyper-V (BIB supports `vhd`; check), `--type iso`. Docs: https://osbuild.org/docs/bootc/.

| Host | Pick | Boots bootc image directly? | Notes |
|---|---|---|---|
| macOS arm64 | **Lima** (headless, scriptable, CNCF; Apple Virtualization.framework `vmType: vz`) with our arm64 qcow2/raw | Yes: custom image via `images:` in lima yaml; bootc updates work inside guest (real systemd, SELinux enforcing) | Default for "PAI next to macOS". Metal GPU not passed through; llama.cpp runs CPU or via host llama.cpp over network. |
| macOS arm64 GUI | **UTM** (QEMU or Apple VZ backend), import qcow2 | Yes | For non-technical owners; can ship a .utm bundle. |
| macOS | Podman Machine | No (runs FCOS machine image; not our image) | Dev only: run the Compose/Quadlet prototype. `podman-bootc` (containers/podman-bootc) can boot bootc images in a VM for dev, UNVERIFIED on macOS current. |
| macOS | Tart | Yes | Reject: Fair Source license, moved to openai org. |
| x86_64 Linux | **libvirt/KVM** + virt-install of BIB qcow2; or `podman-bootc run` for dev | Yes | Full SELinux, greenboot, GPU passthrough possible. Best perf lane. |
| Windows | **Hyper-V** (Pro/Enterprise) with VHDX converted from BIB raw (`qemu-img convert -O vhdx`), Gen2 VM, Secure Boot template "Microsoft UEFI Certificate Authority" | Yes (UNVERIFIED end-to-end) | Home edition lacks Hyper-V: fall back to WSL2 or VirtualBox. |
| Windows | WSL2 | No: WSL boots Microsoft's kernel with its own init; bootc/ostree deployments, greenboot, SELinux enforcing do not apply | Fallback only: run the app containers (Quadlet/compose) in a Fedora WSL distro, lose OS guarantees. Label as "PAI Lite". |

## 4. Lane (c): PAI operating and securing the host OS

Design rule: host agent is **read-only by default**; every write goes through PAI's approval gate + audit chain.

Architecture:
1. **Observe (read-only)**: `osqueryd` on the host (macOS/Linux/Windows) with a PAI-owned config; PAI queries via osquery's extension socket or a scheduled-query log file shipped to PAI. osquery tables are read-only by design (a few writable tables exist under extensions only; keep extensions disabled except ours). Docs: https://osquery.readthedocs.io/.
2. **Audit (on demand)**: Lynis run as a subprocess (GPL-3.0 tool, executed not linked: no license contamination), results parsed into PAI findings. Linux/macOS only.
3. **Detect/respond**: CrowdSec on Linux hosts and inside PAI OS (MIT, community blocklists). Bouncers that change firewall rules = writes → gated. macOS: Santa (northpolesec fork) in MONITOR mode only; switching to LOCKDOWN = gated write.
4. **Act (gated)**: no generic shell. A small allowlisted action catalog (e.g. "enable firewall", "install update", "add Santa rule") each mapped to a typed command; PAI proposes → owner approves in UI → host helper executes → result + hash appended to audit chain. Helper runs as a separate privileged daemon (launchd / systemd / Windows service) with a narrow local socket; the AI process itself never holds root.
5. **Fleet**: only if owners have many hosts. Fleet (MIT core) manages osquery at scale; adds MySQL+Redis server. Defer.
6. **Wazuh**: full SIEM (indexer+manager+dashboard, GPL-2.0); too heavy for a personal box. Defer; revisit for business tier.

## 5. Recommendation

- **Default lane = (b) side-by-side VM**: Lima on Mac, libvirt on Linux, Hyper-V on Windows Pro, all from one BIB build pipeline (qcow2 / raw / vhdx). Zero partition risk, keeps bootc+greenboot+SELinux guarantees.
- **(a) dual-boot = opt-in "power" lane**: x86_64 via BIB anaconda-iso with manual "install alongside" partitioning, shim Secure Boot, TPM2 LUKS via systemd-cryptenroll PCR7 + recovery key. Apple Silicon = experimental, M1/M2 only via Asahi; not for v1.
- **WSL2 = "PAI Lite"** fallback, clearly labelled without OS guarantees.
- **(c) host agent = osquery (read) + Lynis (on-demand) + CrowdSec (Linux) + Santa monitor (macOS)** behind a typed, approval-gated action helper writing to the audit chain. Fleet/Wazuh deferred.

## 6. Risks

- Asahi: no M3+ support, no Secure Boot/TPM, no official bootc base; firmware updates from macOS can affect Linux boot. Highest-risk target.
- Data loss during shrink: mitigated by delegating shrink to OS-native tools + backup gate. Still a support burden.
- BitLocker/PCR recovery prompts after firmware updates on dual-boot.
- VM lanes: no GPU acceleration for llama.cpp on Mac VMs (Apple VZ has no Metal passthrough); performance hit. Mitigation: optional host-native llama.cpp endpoint reached over LiteLLM.
- image-builder CLI repo moved/archived recently: pin versions; prefer BIB container which is stable.
- Tart license/ownership change; google/santa archived: rely on maintained forks only.
- Privileged host helper is the largest attack surface: keep it tiny, typed, signed, separately audited.

## 7. Next steps (concrete)

1. `sysctl machdep.cpu.brand_string` on mbp-2023 → decide if Asahi is even possible (M3 = drop Mac dual-boot).
2. Add BIB build target in `os/` producing qcow2 (arm64 + x86_64), raw, anaconda-iso; pin BIB image digest.
3. Lima template `os/lima/pai.yaml` booting the arm64 qcow2 with vz; verify `bootc status`, greenboot rollback, SELinux enforcing inside.
4. libvirt `virt-install` script for Dell; same checks.
5. Hyper-V test: raw → vhdx, Gen2 + MS UEFI CA, confirm boot + Secure Boot.
6. Dual-boot spike on a spare x86_64 machine (not Dell prod): anaconda-iso alongside Windows 11 with BitLocker; test systemd-cryptenroll PCR7 across one `bootc upgrade` and one firmware update.
7. Host agent spike: osquery on mbp-2023 with PAI config, read-only; design typed action catalog + approval/audit schema in `docs/superpowers/specs`.
8. Write "PAI Lite (WSL2)" scope note: which guarantees are lost.
