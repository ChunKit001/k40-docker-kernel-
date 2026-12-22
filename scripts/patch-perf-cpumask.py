#!/usr/bin/env python3
"""Port Xiaomi's perf cpumask / PF_PERF_CRITICAL helpers into munch-s-oss.

munch-s-oss 4.19.157 is the exact open-source base for the device's
4.19.157-perf-g92c089fc2d37 kernel, but its public tree omits the
techpack/display driver. After transplanting techpack/display from
K-Nel-Alioth (hyper-2), msm_drv.c needs four Xiaomi scheduler/kthread
helpers that exist in K-Nel but not in munch-s-oss:

    cpu_lp_mask / cpu_perf_mask / cpu_prime_mask / PF_PERF_CRITICAL /
    kthread_run_perf_critical

This patch backports their definitions verbatim (with config guards so
that on a config without BIG/PRIME_CPU_MASK they fall back to
cpu_possible_mask, exactly as K-Nel does).
"""
import sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
changes = 0


def patch(rel, anchor, addition, label, marker=None):
    global changes
    p = root / rel
    s = p.read_text(encoding="utf-8", errors="replace")
    if (marker or label) in s:
        print("idempotent skip:", rel, label)
        return
    if anchor not in s:
        raise SystemExit("ERROR: anchor not found in %s for %s" % (rel, label))
    p.write_text(s.replace(anchor, anchor + addition, 1), encoding="utf-8")
    changes += 1
    print("patched:", rel, label)


patch(
    "include/linux/cpumask.h",
    '#define cpu_isolated_mask ((const struct cpumask *)&__cpu_isolated_mask)\n',
    "extern const struct cpumask *const cpu_lp_mask;\n"
    "extern const struct cpumask *const cpu_perf_mask;\n"
    "extern const struct cpumask *const cpu_prime_mask;\n",
    "cpu_*_mask declarations",
    "extern const struct cpumask *const cpu_prime_mask;",
)

patch(
    "kernel/cpu.c",
    "struct cpumask __cpu_isolated_mask __read_mostly;\nEXPORT_SYMBOL(__cpu_isolated_mask);\n",
    "\n"
    "#if defined(CONFIG_LITTLE_CPU_MASK)\n"
    "static const unsigned long lp_cpu_bits = CONFIG_LITTLE_CPU_MASK;\n"
    "const struct cpumask *const cpu_lp_mask = to_cpumask(&lp_cpu_bits);\n"
    "#else\n"
    "const struct cpumask *const cpu_lp_mask = cpu_possible_mask;\n"
    "#endif\n"
    "EXPORT_SYMBOL(cpu_lp_mask);\n"
    "\n"
    "#if defined(CONFIG_BIG_CPU_MASK)\n"
    "static const unsigned long perf_cpu_bits = CONFIG_BIG_CPU_MASK;\n"
    "const struct cpumask *const cpu_perf_mask = to_cpumask(&perf_cpu_bits);\n"
    "#else\n"
    "const struct cpumask *const cpu_perf_mask = cpu_possible_mask;\n"
    "#endif\n"
    "EXPORT_SYMBOL(cpu_perf_mask);\n"
    "\n"
    "#if defined(CONFIG_PRIME_CPU_MASK)\n"
    "static const unsigned long prime_cpu_bits = CONFIG_PRIME_CPU_MASK;\n"
    "const struct cpumask *const cpu_prime_mask = to_cpumask(&prime_cpu_bits);\n"
    "#else\n"
    "const struct cpumask *const cpu_prime_mask = cpu_possible_mask;\n"
    "#endif\n"
    "EXPORT_SYMBOL(cpu_prime_mask);\n",
    "cpu_*_mask definitions",
    "const struct cpumask *const cpu_prime_mask =",
)

patch(
    "include/linux/sched.h",
    "#define PF_MEMSTALL\t\t0x01000000\t/* Stalled due to lack of memory */\n",
    "#define PF_PERF_CRITICAL\t0x02000000\t/* Thread is performance-critical */\n",
    "PF_PERF_CRITICAL",
)

patch(
    "include/linux/kthread.h",
    "#define kthread_run(threadfn, data, namefmt, ...)			   \\\n"
    "({									   \\\n"
    "\tstruct task_struct *__k						   \\\n"
    "\t\t= kthread_create(threadfn, data, namefmt, ## __VA_ARGS__); \\\n"
    "\tif (!IS_ERR(__k))						   \\\n"
    "\t\twake_up_process(__k);					   \\\n"
    "\t__k;								   \\\n"
    "})\n",
    "\n"
    "#define kthread_run_perf_critical(perfmask, threadfn, data, namefmt, ...)  \\\n"
    "({									   \\\n"
    "\tstruct task_struct *__k						   \\\n"
    "\t\t= kthread_create(threadfn, data, namefmt, ## __VA_ARGS__); \\\n"
    "\tif (!IS_ERR(__k)) {						   \\\n"
    "\t\t__k->flags |= PF_PERF_CRITICAL;				   \\\n"
    "\t\tBUILD_BUG_ON(perfmask != cpu_perf_mask &&		   \\\n"
    "\t\t\t     perfmask != cpu_prime_mask);		   \\\n"
    "\t\tkthread_bind_mask(__k, perfmask);			   \\\n"
    "\t\twake_up_process(__k);					   \\\n"
    "\t}								   \\\n"
    "\t__k;								   \\\n"
    "})\n",
    "kthread_run_perf_critical",
)

print("perf-cpumask patch complete: %d files modified" % changes)
