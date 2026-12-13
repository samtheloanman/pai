# PAI OS

Skeleton. Implements PRD section 5.1 (OS-1 … OS-9).

- `ansible/` — playbook that provisions a dev box to the image's state (OS-9). Start here while the image build is chosen.
- `Containerfile` — the image: Fedora bootc 45 pinned by digest, a version marker at `/usr/share/pai/os-version`, `bootc container lint` as the gate. No PAI services in it yet.
- `test/rollback.sh` — builds two versions, boots the first in a throwaway QEMU/KVM VM, updates to the second with `bootc switch`, reboots, then `bootc rollback` and reboots. Passed on the Dell (Ubuntu 24.04, Docker, QEMU 8.2) on 2026-12-12. Needs docker, qemu-system-x86_64 and a writable `/dev/kvm`.

Base decided: **bootc** (PRD §11). Not done yet: automatic rollback on a failed health check (greenboot), signed images, PAI services in the image, the installer ISO.

Hard rules: services bind to localhost or the overlay interface only (OS-5); telemetry off (OS-7); signed A/B updates (OS-1, OS-2).
