#!/usr/bin/env python3
"""Verify a K-Nel K40 kernel .config BEFORE compiling (fast fail).

Checks two things:
  1. Docker / WireGuard / module-ABI options we rely on are enabled.
  2. Every kernel-config requirement of the stock HyperOS VINTF level-5
     framework compatibility matrix is satisfied (captured from the phone's
     /system/etc/vintf/compatibility_matrix.5.xml). Any mismatch makes
     Build.isBuildConsistent() fail and Android shows the "internal problem
     with your device" dialog on every boot.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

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
    # NOTE: IP6_NF_NAT must stay off for VINTF parity (see matrix json).
    "CONFIG_VETH", "CONFIG_BRIDGE", "CONFIG_BRIDGE_NETFILTER", "CONFIG_NF_NAT",
    "CONFIG_IP_NF_NAT", "CONFIG_NETFILTER_XT_MATCH_ADDRTYPE",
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


def load_config(path):
    cfg = {}
    with open(path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if line.startswith("CONFIG_") and "=" in line:
                k, v = line.split("=", 1)
                if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
                    v = v[1:-1]
                cfg[k] = v
    return cfg


def value_ok(typ, got, want):
    if typ == "tristate":
        return got == want or (want == "m" and got in ("y", "m"))
    return got == want


def check_config(cfg):
    problems = []
    for k in required_y:
        v = cfg.get(k)
        if v != "y":
            problems.append(f"{k}=y required (got {v!r})")
    if cfg.get("CONFIG_MODULE_SIG_FORCE") == "y":
        problems.append("CONFIG_MODULE_SIG_FORCE must not be y")

    matrix = os.path.join(HERE, "vintf_matrix5_419.json")
    with open(matrix, encoding="utf-8") as f:
        blocks = json.load(f)
    seen = set()
    for b in blocks:
        active = True
        for k, typ, want in b["conditions"]:
            got = cfg.get(k, "n" if typ == "tristate" else "")
            if not value_ok(typ, got, want):
                active = False
                break
        if not active:
            continue
        for k, typ, want in b["reqs"]:
            got = cfg.get(k, "n" if typ == "tristate" else "")
            if not value_ok(typ, got, want):
                sig = (k, want, got)
                if sig in seen:
                    continue
                seen.add(sig)
                problems.append(
                    f"VINTF {b['version']} level {b['level']} requires {k}={want} (got {got!r})"
                )
    return problems


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: verify_knel_config.py <path-to-.config>")
        sys.exit(2)
    cfg = load_config(sys.argv[1])
    probs = check_config(cfg)
    if probs:
        print(f"CONFIG VERIFY FAILED: {len(probs)} problem(s)")
        for p in probs:
            print("  -", p)
        sys.exit(1)
    print("CONFIG VERIFY PASS: docker/wireguard options + VINTF level-5 kernel matrix satisfied")
