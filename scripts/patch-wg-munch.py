#!/usr/bin/env python3
"""WireGuard compat fixes for Xiaomi munch-s-oss 4.19.157 (CAF backports).

Xiaomi's 4.19.157 tree backported two helpers that upstream WireGuard's
wireguard-linux-compat still defines as static inlines for < 5.3:

  - ktime_get_coarse_boottime_ns()  (already in include/linux/timekeeping.h)
  - ip_tunnel_parse_protocol()      (already declared in include/net/ip_tunnels.h)

Remove the compat definitions for these two so the kernel's own versions are used.

Usage: patch-wg-munch.py <net/wireguard/compat/compat.h>
"""
import re
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "net/wireguard/compat/compat.h"
src = open(path, encoding="utf-8", errors="replace").read()


def remove_static_fn(text, header_regex, label):
    m = re.search(header_regex, text)
    if not m:
        print("INFO: %s not found, skipping" % label)
        return text, 0
    brace = text.find("{", m.start())
    if brace < 0:
        raise SystemExit("ERROR: no body for %s" % label)
    depth = 0
    end = brace
    while end < len(text):
        c = text[end]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                end += 1
                break
        end += 1
    if depth != 0:
        raise SystemExit("ERROR: unbalanced braces for %s" % label)
    body = text[m.start():end]
    # Both helpers' internal #if/#endif are self-contained inside the function body,
    # so replacing the entire body cannot unbalance preprocessor conditionals.
    repl = "/* [%s] removed: provided by Xiaomi munch-s-oss 4.19.157 */" % label
    print("patched %s (%d bytes neutralized)" % (label, len(body)))
    return text[:m.start()] + repl + text[end:], 1


src, n1 = remove_static_fn(
    src,
    r"static inline u64 ktime_get_coarse_boottime_ns\(void\)\s*\{",
    "ktime_get_coarse_boottime_ns",
)
src, n2 = remove_static_fn(
    src,
    r"static inline __be16 ip_tunnel_parse_protocol\(const struct sk_buff \*skb\)\s*\{",
    "ip_tunnel_parse_protocol",
)
if n1 + n2 == 0:
    raise SystemExit("ERROR: neither compat helper was found; check compat.h path")
open(path, "w", encoding="utf-8", newline="\n").write(src)
print("patch-wg-munch.py done")
