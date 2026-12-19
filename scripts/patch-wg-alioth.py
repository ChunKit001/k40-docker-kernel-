#!/usr/bin/env python3
"""Fix WireGuard compat socket.c for Xiaomi's CAF 4.19 tree (alioth).

wireguard-linux-compat assumes mainline >= 4.19 ipv6_stub, i.e.
    ipv6_stub->ipv6_dst_lookup_flow(net, sk, &fl, NULL)
but the alioth-r-oss tree (4.19.113, CAF based) still has the pre-4.18 stub:
    int (*ipv6_dst_lookup)(struct net *net, struct sock *sk,
                           struct dst_entry **dst, struct flowi6 *fl6);

The upstream compat.h works around this for kernels < 4.19.119 via a macro,
but since we pin SUBLEVEL=157 (for vermagic) the version check doesn't fire.
Rewrite the call to the old API directly.

Usage: patch-wg-alioth.py <kernel_root/net/wireguard/socket.c>
"""
import re
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "net/wireguard/socket.c"
src = open(path, encoding="utf-8", errors="replace").read()
pat = re.compile(
    r"dst = ipv6_stub->ipv6_dst_lookup_flow\(sock_net\(sock\), sock, &fl,\s*\n\s*NULL\);"
)
new = (
    "ret = ipv6_stub->ipv6_dst_lookup(sock_net(sock), sock, &dst, &fl);\n"
    "\t\tif (ret < 0)\n"
    "\t\t\tdst = ERR_PTR(ret);"
)
src2, n = pat.subn(new, src)
if n != 1:
    sys.exit("ERROR: expected 1 ipv6_dst_lookup_flow call, patched %d" % n)
open(path, "w", encoding="utf-8", newline="\n").write(src2)
print("patched net/wireguard/socket.c -> ipv6_stub->ipv6_dst_lookup (old CAF API)")
