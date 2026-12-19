#!/data/data/com.termux/files/usr/bin/bash
# Runs INSIDE `unshare -m` (private mount namespace), launched by start-dockerd.sh
# K40 / alioth (Android 13, 4.19): cgroup 布局与小米6不同，见下方注释
set -u
CHROOT=/data/docker/alpine
log() { echo "[ns $(date +%H:%M:%S)] $*"; }

mkdir -p "$CHROOT/proc" "$CHROOT/dev" "$CHROOT/sys" "$CHROOT/dev/pts" "$CHROOT/dev/shm" "$CHROOT/dev/mqueue"
# Make the chroot root itself a mountpoint (dockerd layer extractor does
# mount("", "/", "", MS_SLAVE|MS_REC) which fails with EINVAL otherwise).
mount "$CHROOT" "$CHROOT" && log "chroot self-bind ok" || log "chroot self-bind FAILED"
mount -t proc proc "$CHROOT/proc" && log "proc ok" || log "proc FAILED"
mount /dev "$CHROOT/dev" && log "dev ok" || log "dev FAILED"
mount /sys "$CHROOT/sys" && log "sys ok" || log "sys FAILED"
mount -t mqueue mqueue "$CHROOT/dev/mqueue" && log "mqueue ok" || log "mqueue FAILED"
mount -t devpts devpts "$CHROOT/dev/pts" && log "devpts ok" || log "devpts FAILED"
mount -t tmpfs tmpfs "$CHROOT/dev/shm" && log "shm ok" || log "shm FAILED"

# --- private cgroup v1 view at $CHROOT/sys/fs/cgroup ---
# K40 实测挂载点：
#   blkio -> /dev/blkio, cpu -> /dev/cpuctl, memory -> /dev/memcg,
#   cpuset -> /dev/cpuset (noprefix), schedtune -> /dev/stune,
#   freezer -> /sys/fs/cgroup/freezer
#   未挂载：devices / pids / cpuacct / net_cls / net_prio
# cpuset 与 schedtune 故意不暴露：cpuset 是 noprefix 挂载（文件叫 cpus）runc 不认，
# schedtune 不是 runc 认识的控制器；容器继承 root cgroup（全核）。
CGC="$CHROOT/sys/fs/cgroup"
mount -t tmpfs tmpfs "$CGC" || log "cgroup tmpfs FAILED"

for spec in \
  "memory:/dev/memcg" \
  "cpu:/dev/cpuctl" \
  "blkio:/dev/blkio" \
  "freezer:/sys/fs/cgroup/freezer"; do
  name=${spec%%:*}; src=${spec#*:}
  if [ -d "$src" ]; then
    mkdir -p "$CGC/$name"
    mount "$src" "$CGC/$name" && log "bind cgroup $name" || log "bind cgroup $name FAILED"
  else
    log "source missing for $name ($src)"
  fi
done
for name in devices pids cpuacct net_cls net_prio; do
  mkdir -p "$CGC/$name"
  mount -t cgroup -o "$name" cgroup "$CGC/$name" && log "mount cgroup $name" || log "mount cgroup $name FAILED"
done

log "starting dockerd..."
exec chroot "$CHROOT" /usr/bin/env -i PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin HOME=/root TERM=linux \
  /usr/bin/dockerd --host=unix:///var/run/docker.sock --data-root=/var/lib/docker
