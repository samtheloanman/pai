#!/bin/sh
# Proves the update and rollback path of the PAI OS image in a throwaway VM:
#   build v1 and v2 -> disk image from v1 -> boot -> bootc switch to v2 -> reboot -> expect v2
#   -> bootc rollback -> reboot -> expect v1.
# Needs: docker, qemu-system-x86_64, a writable /dev/kvm, ssh. Run on Linux x86_64 from the repo root:
#   os/test/rollback.sh            (work dir: $PAI_OS_TEST_DIR or ~/.cache/pai-os-test)
# Leaves nothing running. Uses host ports 127.0.0.1:5055 (registry, PAI_OS_TEST_REGISTRY_PORT) and 127.0.0.1:2229 (VM ssh).
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
WORK=${PAI_OS_TEST_DIR:-$HOME/.cache/pai-os-test}
PODMAN_IMAGE=quay.io/podman/stable:latest
BIB_IMAGE=quay.io/centos-bootc/bootc-image-builder:latest  # ponytail: pin both by digest once this runs in CI
REGISTRY_IMAGE=registry:2
STORE=pai-os-test-storage
SSH_PORT=2229
REG_PORT=${PAI_OS_TEST_REGISTRY_PORT:-5055}
mkdir -p "$WORK/out"
[ -f "$WORK/key" ] || ssh-keygen -q -t ed25519 -N '' -f "$WORK/key"
SSH="ssh -q -i $WORK/key -p $SSH_PORT -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=5 pai@127.0.0.1"

cleanup() {
  [ -f "$WORK/qemu.pid" ] && kill "$(cat "$WORK/qemu.pid")" 2>/dev/null || true
  docker rm -f pai-os-test-registry >/dev/null 2>&1 || true
}
trap cleanup EXIT
cleanup

pod() { docker run --rm --privileged --network host -v "$STORE":/var/lib/containers/storage -v "$ROOT/os":/os:ro "$PODMAN_IMAGE" "$@"; }

echo "[1/6] build v1 and v2 (+ test layer)"
for v in v1 v2; do
  pod podman build -q --build-arg PAI_OS_VERSION=$v -t localhost/pai-os:$v /os
  pod podman build -q --build-arg BASE=localhost/pai-os:$v --build-arg REGISTRY=10.0.2.2:$REG_PORT -f /os/test/Containerfile.test -t localhost/pai-os-test:$v /os/test
done

echo "[2/6] local registry with v2"
docker run -d --name pai-os-test-registry -p 127.0.0.1:$REG_PORT:5000 "$REGISTRY_IMAGE" >/dev/null
sleep 2
pod podman push -q --tls-verify=false localhost/pai-os-test:v2 localhost:$REG_PORT/pai-os-test:v2

echo "[3/6] disk image from v1"
cat > "$WORK/config.toml" <<TOML
[[customizations.user]]
name = "pai"
key = "$(cat "$WORK/key.pub")"
groups = ["wheel"]
TOML
# --cgroupns=host: the builder runs podman inside; under Docker a private cgroup namespace hides the pids controller
docker run --rm --privileged --cgroupns=host --security-opt label=type:unconfined_t -v "$STORE":/var/lib/containers/storage \
  -v "$WORK/out":/output -v "$WORK/config.toml":/config.toml:ro "$BIB_IMAGE" \
  --type qcow2 --rootfs ext4 --chown "$(id -u):$(id -g)" --config /config.toml localhost/pai-os-test:v1

echo "[4/6] boot"
qemu-system-x86_64 -enable-kvm -cpu host -m 4096 -smp 2 -display none -daemonize -pidfile "$WORK/qemu.pid" \
  -drive file="$WORK/out/qcow2/disk.qcow2",if=virtio,format=qcow2 \
  -nic user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:$SSH_PORT-:22 -serial file:"$WORK/serial.log"

wait_for() {  # wait_for <version>: until the VM answers and reports that version
  i=0
  while [ $i -lt 90 ]; do
    got=$($SSH cat /usr/share/pai/os-version 2>/dev/null || true)
    [ "$got" = "$1" ] && return 0
    i=$((i + 1)); sleep 4
  done
  echo "FAIL: expected $1, last saw '${got:-no answer}'" >&2; return 1
}
wait_for v1; echo "  booted: v1"

echo "[5/6] update to v2"
$SSH sudo bootc switch 10.0.2.2:$REG_PORT/pai-os-test:v2
$SSH sudo systemctl reboot || true
sleep 5; wait_for v2; echo "  after update: v2"

echo "[6/6] rollback"
$SSH sudo bootc rollback
$SSH sudo systemctl reboot || true
sleep 5; wait_for v1; echo "  after rollback: v1"
$SSH sudo bootc status | head -20
echo "PASS: update v1 -> v2 and rollback v2 -> v1"
