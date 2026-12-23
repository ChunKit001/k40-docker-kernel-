#!/usr/bin/env python3
"""Static verification of the K-Nel-based K40 kernel build output.
Runs inside GitHub Actions right after the build, before repacking the boot image.
Fails loudly if any Docker/WireGuard-critical option, the VINTF parity, or the
raw Image / dtb is off.
"""
import os
import re
import sys

ROOT = os.getcwd()
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from verify_knel_config import check_config, load_config  # noqa: E402

errors = []


def check(cond, msg):
    if cond:
        print("[ OK ]", msg)
    else:
        print("[FAIL]", msg)
        errors.append(msg)


cfg = load_config(os.path.join(ROOT, "kernel", "out", ".config"))
cfg_problems = check_config(cfg)
for p in cfg_problems:
    check(False, p)
if not cfg_problems:
    check(True, "docker/wireguard options + VINTF level-5 kernel matrix satisfied")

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
