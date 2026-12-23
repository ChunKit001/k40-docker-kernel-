#!/usr/bin/env python3
"""Static verification of the K-Nel-based K40 kernel build output.
Runs inside GitHub Actions right after the build, before repacking the boot image.
Fails loudly if any Docker/WireGuard-critical option or the raw Image is off.
"""
import os
import re
import struct
import sys

ROOT = os.getcwd()
errors = []


def check(cond, msg):
    if cond:
        print("[ OK ]", msg)
    else:
        print("[FAIL]", msg)
        errors.append(msg)


cfg_path = os.path.join(ROOT, "kernel", "out", ".config")
cfg = {}
with open(cfg_path, encoding="utf-8", errors="ignore") as f:
    for line in f:
        line = line.strip()
        if line.startswith("CONFIG_") and "=" in line:
            k, v = line.split("=", 1)
            cfg[k] = v

required_y = [
    # namespaces / cgroups for Docker & containerd
    "CONFIG_PID_NS", "CONFIG_IPC_NS", "CONFIG_UTS_NS", "CONFIG_USER_NS",
    "CONFIG_CGROUP_DEVICE", "CONFIG_CGROUP_PIDS", "CONFIG_CGROUP_FREEZER",
    "CONFIG_CGROUP_CPUACCT", "CONFIG_CGROUP_SCHED", "CONFIG_CGROUP_BPF",
    "CONFIG_MEMCG", "CONFIG_CFS_BANDWIDTH", "CONFIG_BLK_DEV_THROTTLING",
    "CONFIG_CPUSETS",
    # overlay / storage
    "CONFIG_OVERLAY_FS", "CONFIG_TMPFS", "CONFIG_EXT4_FS", "CONFIG_BLK_DEV_LOOP",
    # netfilter / virtual net for docker bridge + port mapping
    "CONFIG_VETH", "CONFIG_BRIDGE", "CONFIG_BRIDGE_NETFILTER", "CONFIG_NF_NAT",
    "CONFIG_IP_NF_NAT", "CONFIG_IP6_NF_NAT", "CONFIG_NETFILTER_XT_MATCH_ADDRTYPE",
    "CONFIG_NETFILTER_XT_MATCH_CONNTRACK", "CONFIG_NF_CONNTRACK",
    # IPC
    "CONFIG_POSIX_MQUEUE", "CONFIG_KEYS",
    # WireGuard
    "CONFIG_WIREGUARD",
    # K-Nel docker extras
    "CONFIG_DOCKER", "CONFIG_DOCKER_OVERLAY_FS", "CONFIG_DOCKER_STATISTICS",
    # module ABI compatibility with stock vendor modules
    "CONFIG_MODULES", "CONFIG_MODVERSIONS", "CONFIG_MODULE_FORCE_LOAD",
    # kernel-side kmsg dump (diagnostics)
    "CONFIG_PSTORE", "CONFIG_PSTORE_RAM", "CONFIG_PSTORE_CONSOLE",
    "CONFIG_MTD_OOPS",
]
for k in required_y:
    v = cfg.get(k)
    check(v == "y", f"{k}=y (got {v!r})")

# things that must NOT be forced on
for k in ("CONFIG_MODULE_SIG_FORCE",):
    check(cfg.get(k) != "y", f"{k} must not be y (got {cfg.get(k)!r})")

# Kernel configs that stock HyperOS VINTF level-5 (framework compatibility_matrix.5,
# kernel 4.19.110) requires to be disabled. If any is y/m, Build.isBuildConsistent()
# fails (VintfObject.verifyWithoutAvb error=1) and Android shows the
# "internal problem with your device" dialog on every boot.
for k in ("CONFIG_FHANDLE", "CONFIG_IP6_NF_NAT", "CONFIG_RT_GROUP_SCHED",
          "CONFIG_VHOST", "CONFIG_VHOST_NET"):
    v = cfg.get(k)
    check(v not in ("y", "m"), f"{k} must be disabled for VINTF parity (got {v!r})")

img_path = os.path.join(ROOT, "kernel", "out", "arch", "arm64", "boot", "Image")
img = open(img_path, "rb").read()
check(len(img) > 10 * 1024 * 1024, f"Image size {len(img)} > 10MiB")
check(img[0x38:0x3c] == b"ARMd", "Image has ARM64 magic at 0x38")
check(b"\x1f\x8b" != img[:2], "Image is raw (not gzip)")

m = re.search(rb"Linux version [ -~]{10,220}", img)
ver = m.group(0).decode("latin1") if m else ""
print("     version banner:", ver[:200])
check("Linux version 4.19." in ver, "version banner present")
check("-K-Nel-" in ver or "-K-Nel" in ver, "K-Nel localversion present")

dtb_path = os.path.join(ROOT, "dtb")
if not os.path.exists(dtb_path):
    check(False, "dtb file exists")
else:
    dtb = open(dtb_path, "rb").read()
    check(len(dtb) > 64 * 1024, f"dtb size {len(dtb)} > 64KiB")
    check(dtb[:4] == b"\xd0\x0d\xfe\xed", "dtb starts with FDT magic d00dfeed")
    print("     dtb size:", len(dtb))

print()
if errors:
    print(f"VERIFY FAILED: {len(errors)} problem(s)")
    sys.exit(1)
print("VERIFY PASS: config + Image + dtb all sane")
