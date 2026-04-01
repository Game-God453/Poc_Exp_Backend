#!/bin/bash
set -e
set -u

SCRIPT_DIR="$(realpath "$(dirname "$0")")"
BASE_DIR="$SCRIPT_DIR/../"
CONTAINER_DIR="$SCRIPT_DIR/container-ubuntu-questing"
OFFLINE_CACHE_DIR="$SCRIPT_DIR/offline_cache"
CONTAINER_CACHE_ARCHIVE="$OFFLINE_CACHE_DIR/container-ubuntu-questing.tar.zst"
PRIMARY_MIRROR="${VMSCAPE_UBUNTU_MIRROR:-http://archive.ubuntu.com/ubuntu/}"
FALLBACK_MIRRORS=(
    "$PRIMARY_MIRROR"
    "https://mirrors.tuna.tsinghua.edu.cn/ubuntu/"
    "https://mirrors.ustc.edu.cn/ubuntu/"
    "http://archive.ubuntu.com/ubuntu/"
)

USER_NAME="$(id -un)"
USER_ID="$(id -u)"
GROUP_ID="$(id -g)"
KVM_NAME="kvm"
KVM_ID="$(getent group "$KVM_NAME" | cut -d: -f3)"

function run-nspawn() {
    sudo --preserve-env=http_proxy,https_proxy,ftp_proxy,no_proxy systemd-nspawn \
        -D "$CONTAINER_DIR" \
        --capability=all \
        --bind "$BASE_DIR":/workspace \
        --bind /dev/kvm \
        --bind /dev/net/tun \
        --bind /dev/fuse \
        --bind /dev/loop-control \
        --chdir /workspace/vmscape \
        -E "http_proxy=${http_proxy:-}" \
        -E "https_proxy=${https_proxy:-}" \
        "$@"
}

# Heal a broken/incomplete container directory from interrupted previous setup.
# systemd-nspawn requires a valid OS tree (e.g. with /usr), otherwise it refuses to start.
if [ -d "$CONTAINER_DIR" ] && ! [ -d "$CONTAINER_DIR/usr" ]; then
    echo "[container] Found incomplete container tree at $CONTAINER_DIR, recreating..."
    sudo rm -rf "$CONTAINER_DIR"
fi

if ! [ -d "$CONTAINER_DIR" ] && [ -f "$CONTAINER_CACHE_ARCHIVE" ]; then
    echo "[container] Restoring container from offline cache: $CONTAINER_CACHE_ARCHIVE"
    sudo mkdir -p "$SCRIPT_DIR"
    if ! sudo tar --zstd -xf "$CONTAINER_CACHE_ARCHIVE" -C "$SCRIPT_DIR"; then
        echo "[container] WARN: failed to extract offline container cache, fallback to debootstrap"
        sudo rm -rf "$CONTAINER_DIR"
    fi
fi

# prepare the actual container

if ! [ -d "$CONTAINER_DIR" ]; then
    # install container dependencies
    sudo --preserve-env=http_proxy,https_proxy,ftp_proxy,no_proxy apt install -y debootstrap systemd-container

    # bootstrap the ubuntu with packages needed for building the virtual machine
    BOOTSTRAP_OK=0
    for mirror in "${FALLBACK_MIRRORS[@]}"; do
        [ -n "$mirror" ] || continue
        echo "[container] Trying debootstrap mirror: $mirror"
        if sudo --preserve-env=http_proxy,https_proxy,ftp_proxy,no_proxy debootstrap \
            --arch amd64 \
            --variant minbase \
            questing "$CONTAINER_DIR" "$mirror" /usr/share/debootstrap/scripts/noble; then
            BOOTSTRAP_OK=1
            break
        fi
        echo "[container] debootstrap failed on mirror: $mirror"
        sudo rm -rf "$CONTAINER_DIR"
    done
    if [ "$BOOTSTRAP_OK" -ne 1 ]; then
        echo "[container] debootstrap failed on all mirrors"
        exit 1
    fi

    # Prefer pinned local qemu packages when provided; otherwise install from apt repository.
    QEMU_LOCAL_DEBS=(
        "./guest/qemu/qemu-system-common_10.0.2+ds-1ubuntu2_amd64.deb"
        "./guest/qemu/qemu-system-x86_10.0.2+ds-1ubuntu2_amd64.deb"
        "./guest/qemu/qemu-system-data_10.0.2+ds-1ubuntu2_all.deb"
        "./guest/qemu/qemu-utils_10.0.2+ds-1ubuntu2_amd64.deb"
    )
    HAVE_ALL_LOCAL_QEMU_DEBS=1
    for deb in "${QEMU_LOCAL_DEBS[@]}"; do
        if ! [ -f "$SCRIPT_DIR/$deb" ]; then
            HAVE_ALL_LOCAL_QEMU_DEBS=0
            break
        fi
    done
    if [ "$HAVE_ALL_LOCAL_QEMU_DEBS" -eq 1 ]; then
        run-nspawn -- apt install -y "${QEMU_LOCAL_DEBS[@]}"
    else
        echo "[container] Local qemu .deb files missing, installing qemu from apt repository..."
        run-nspawn -- apt update
        run-nspawn -- apt install -y qemu-system-x86 qemu-utils
    fi

    # build dependencies required by build.sh / kernel build
    run-nspawn -- apt update
    run-nspawn -- apt install -y \
        wget \
        curl \
        ca-certificates \
        build-essential \
        bc \
        bison \
        flex \
        libssl-dev \
        libelf-dev \
        cpio \
        xz-utils \
        rsync
    # Ubuntu variants may provide either "dwarves" or "pahole".
    # If both are unavailable, continue (kernel config may not require BTF tools).
    if ! run-nspawn -- apt install -y dwarves; then
        if ! run-nspawn -- apt install -y pahole; then
            echo "[container] WARN: neither dwarves nor pahole is available, continuing..."
        fi
    fi

    # for debugging
    # run-nspawn -- apt install -y \
    #     tmux \
    #     vim \
    #     gdb \
    #     ubuntu-dbgsym-keyring \
    #     ./guest/qemu/qemu-system-x86-dbgsym_10.0.2+ds-1ubuntu2_amd64.ddeb
    # for convenient glib hash table parsing in gdb
    # run-nspawn -- sh -c 'echo "deb http://ddebs.ubuntu.com/ubuntu questing main" >> /etc/apt/sources.list'
    # run-nspawn -- apt update
    # run-nspawn -- apt install -y libglib2.0-0t64-dbgsym

    # create user and group matching host to avoid file permissions issues
    run-nspawn -- groupadd \
        --gid "$GROUP_ID" \
        "$USER_NAME"

    run-nspawn -- groupadd \
        --gid "$KVM_ID" \
        "$KVM_NAME"

    run-nspawn -- useradd \
        --uid "$USER_ID" \
        --gid "$GROUP_ID" \
        --shell /bin/bash \
        -G "$KVM_NAME" \
        -m \
        "$USER_NAME"
fi

# we disable numa balancing which is reasonable for hypervisors that schedule a VM inside a single NUMA node.
# "If the target workload is already bound to NUMA nodes then this feature should be disabled." - Linux Docs
# (This is only necessary for CPUs with multiple NUMA nodes on operating systems that enable balancing by default)
echo 0 | sudo tee /proc/sys/kernel/numa_balancing

if [ "$#" -gt "0" ]; then
    run-nspawn "$@"
else
    run-nspawn --user "$USER_NAME" -- bash
fi
