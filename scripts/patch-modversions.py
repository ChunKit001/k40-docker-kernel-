#!/usr/bin/env python3
"""Make the module loader ignore MODVERSIONS CRC mismatches (K40 / alioth).

Stock /vendor/lib/modules/*.ko were built by Xiaomi's private 4.19.157 tree
(builder@pangu-build-component-vendor-..., Oct 2025). Their exported-symbol
CRCs cannot match a kernel built from the public alioth-r-oss tree (4.19.113)
with a changed config, so vendor modules (qca_cld3_wlan, audio_*, exfat, ...)
would fail with "disagrees about version of symbol module_layout".

Patch check_version() to always succeed. CONFIG_MODULE_SIG is already unset
in the stock config, so there is no signature check to bypass.

Handles both signatures:
  4.19.113 (backported): static int check_version(const struct load_info *info, ...)
  older style          : static int check_version(Elf_Shdr *sechdrs, ...)

Usage: patch-modversions.py <path/to/kernel/module.c>
"""
import re
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "module.c"
src = open(path, encoding="utf-8", errors="replace").read()
m = re.search(r"static\s+int\s+check_version\s*\([^)]*\)\s*\{", src, re.S)
if not m:
    sys.exit("ERROR: check_version() not found in %s" % path)
insert_at = m.end()
patch = (
    "\n\t/* [k40-docker] vendor modules were built from Xiaomi's private\n"
    "\t * 4.19.157 tree; their MODVERSIONS CRCs never match public\n"
    "\t * alioth-r-oss (4.19.113) builds. Accept them. */\n"
    "\treturn 1;\n"
)
src = src[:insert_at] + patch + src[insert_at:]
open(path, "w", encoding="utf-8").write(src)
print("patched check_version() -> always returns 1 (at offset %d)" % insert_at)
