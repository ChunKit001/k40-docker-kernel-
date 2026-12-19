#!/usr/bin/env python3
"""K40/alioth specific fixups for stale 4.19.113 code built with clang 12.

1) lib/string.c has no stpcpy(). clang 12 turns some strcpy() calls whose
   result is used into stpcpy() (seen at drivers/tty/tty_io.c:1137 ->
   "undefined reference to `stpcpy'"). Add the same helper mainline added
   later (commit 70dbe03d3d31).

Usage: patch-kernel-extras.py <kernel_root>
"""
import os
import sys

root = sys.argv[1] if len(sys.argv) > 1 else "."
path = os.path.join(root, "lib", "string.c")
src = open(path, encoding="utf-8", errors="replace").read()
if "char *stpcpy(" in src:
    print("lib/string.c already has stpcpy(), skipping")
    sys.exit(0)

addition = r'''
#ifndef __HAVE_ARCH_STPCPY
/**
 * stpcpy - Copy a string from src to dest returning a pointer to the new end
 * @dest: Where to copy the string to
 * @src: Where to copy the string from
 */
char *stpcpy(char *dest, const char *src)
{
	size_t len = strlen(src);

	memcpy(dest, src, len + 1);
	return dest + len;
}
EXPORT_SYMBOL(stpcpy);
#endif
'''
if not src.endswith("\n"):
    src += "\n"
src += addition
open(path, "w", encoding="utf-8", newline="\n").write(src)
print("added stpcpy() to lib/string.c")
