# Redmi K40 (alioth) Docker + WireGuard 内核

沿用 [mi6-docker-kernel](../mi6-docker-kernel) 的流程：真机 `boot.img`（含 Magisk ramdisk）+ 真机 `/proc/config.gz` 作为基线 → GitHub Actions 编译 → magiskboot 只替换 kernel → 产出 `boot-docker.img`。

**不能照搬小米6，差异都在这里处理掉了：**

| 项目 | 小米6 (sagit) | K40 (alioth) | 处理方式 |
|---|---|---|---|
| 系统 | MIUI / Android 9 | HyperOS 1 `V816.0.10.0.TKHCNXM` / Android 13 | 不改动系统 |
| 内核源码 | `sagit-p-oss` 4.4.153（与真机一致） | 官方只有 `alioth-r-oss` **4.19.113**；真机是 **4.19.157**-perf-g92c089fc2d37 | `sed SUBLEVEL 113→157` + `.scmversion='-g92c089fc2d37'`，版本串与真机逐字节一致 |
| 工具链 | gcc 4.9 | 真机 `clang 10.0.7 for Android NDK` + GNU ld 2.27 | AOSP clang 12.0.5（LineageOS 20 预编译）+ GNU binutils 2.27（gcc-4.9 预编译）。clang 版本不进 vermagic |
| MMU 包装脚本 | `scripts/gcc-wrapper.py`（python2） | 同样有，`CC = $(PYTHON) scripts/gcc-wrapper.py` | sed 改为 `CC = $(REAL_CC)`，命令行用 `CC=$CLANG_BIN` |
| boot 镜像 | header **v0**，kernel=`Image.gz-dtb`（gzip+追加 dtb），需 `split-gz-dtb.py` 拆分 | header **v3**，kernel=**未压缩 ARM64 Image**，dtb 不在 boot（在 dtbo/vendor_boot），gzip ramdisk | 直接把 `out/arch/arm64/boot/Image` 写入 `kernel`，**不需要拆 dtb**；出现 `kernel_dtb` 直接报错 |
| boot 尾部 | 无 | 分区末尾有 AVB vbmeta/footer | 已裁掉，仓库 `boot.img.gz` = 70705152 字节纯镜像，MD5 `aa7e8a6c99ce8de582a8dfd677f43d02` |
| 分区 | 非 A/B | A/B（`boot_a`/`boot_b`，192MB），当前 slot `_a` | 刷 `boot_a` |
| vendor 模块 | MODVERSIONS CRC 不匹配 → 跳过 `check_version`；`MODULE_SIG_FORCE` 关闭 | 真机 46 个 `.ko`，vermagic `4.19.157-perf-g92c089fc2d37 SMP preempt mod_unload modversions aarch64`；`CONFIG_MODULE_SIG` 未开 | 同样 patch `check_version()` 直接返回 1；vermagic 靠版本串钉死 |
| 源码里的 python2 | Ubuntu 22.04 缺 python2 | 4.19 脚本是 python3，无此问题 | — |
| root 保留 | boot ramdisk 里 Magisk 21.1 | boot ramdisk 里 **Magisk 30.7**（`.backup/`、`overlay.d/sbin/magisk.xz`、`init-ld.xz`、`stub.xz`） | magiskboot repack 保留 ramdisk |

## 真机实测数据

- `uname -a`：`4.19.157-perf-g92c089fc2d37 #1 SMP PREEMPT Wed Oct 29 11:41:46 UTC 2025`
- `/proc/version` 编译器：`clang version 10.0.7 for Android NDK, GNU ld (binutils-2.27-bd24d23f) 2.27.0.20170315`
- 缺失的 Docker 必需项（moby `check-config.sh`）：`PID_NS`、`IPC_NS`、`CGROUP_DEVICE`、`POSIX_MQUEUE`、`DEVPTS_MULTIPLE_INSTANCES`、`BRIDGE_NETFILTER`、`NETFILTER_XT_MATCH_ADDRTYPE`、`IP6_NF_NAT`、`IP6_NF_TARGET_MASQUERADE`
- WireGuard：`CONFIG_WIREGUARD` 不存在（4.19 主线无），workflow 用 `wireguard-linux-compat` 的 `jury-rig.sh` 回移，失败自动降级
- cgroup 挂载点（Android 13 / 4.19）：`blkio=/dev/blkio`、`cpu=/dev/cpuctl`、`memory=/dev/memcg`、`cpuset=/dev/cpuset(noprefix)`、`schedtune=/dev/stune`、`freezer=/sys/fs/cgroup/freezer`；`devices/pids/cpuacct/net_cls/net_prio` 未挂载
- `/proc/config.gz` 可读（`CONFIG_IKCONFIG_PROC=y`），`kernel.config` 即导出内容（6499 行）

## 文件

- `kernel.config`：真机 `/proc/config.gz`
- `docker.config`：Docker + WireGuard + 服务器扩展的覆盖片段
- `boot.img.gz`：真机 `boot_a` 前 70705152 字节（已去 AVB 尾）
- `.github/workflows/build.yml`：CI
- `scripts/patch-modversions.py`：让 `check_version()` 恒返回 1
- `scripts/`：Termux + Alpine chroot 跑 dockerd 的脚本（与小米6相同方案，`dockerd-ns.sh` 的 cgroup 路径已按 K40 改）

## 刷入与回滚（未执行，等产物）

```bash
# 备份（已做过一份在电脑上：boot_a.raw md5 8f8e4291f3594e922771db83e57cf8f9）
adb shell su -c 'dd if=/dev/block/by-name/boot_a of=/data/local/tmp/boot_a.bak bs=4M'
adb pull /data/local/tmp/boot_a.bak

# 刷入（当前 slot = _a）
adb push boot-docker.img /data/local/tmp/
adb shell su -c 'dd if=/data/local/tmp/boot-docker.img of=/dev/block/by-name/boot_a bs=4096'
adb reboot

# 验证
adb shell su -c 'uname -r; zcat /proc/config.gz | grep -E "CONFIG_(PID_NS|IPC_NS|CGROUP_DEVICE|WIREGUARD)="; lsmod | head'
# 回滚
adb shell su -c 'dd if=/data/local/tmp/boot_a.bak of=/dev/block/by-name/boot_a bs=4M'
```

## 构建结果（2026-12-20 首次跑通）

- Run: `50512969071`，Workflow: Build K40 (alioth) Docker Kernel，一次通过（WireGuard 未降级）
- Artifact: `k40-docker-boot`（id 17319599741）
- 产物 `boot-docker.img`：70,705,152 字节，MD5 `6ea0f902276281b72d1e5315a34f6743`
  - header v3 / kernel raw Image 44,292,108 字节 / ramdisk 20,119,080 字节（与原 ramdisk 逐字节一致，Magisk 30.7 的 `.backup/.magisk`、`overlay.d/sbin/magisk.xz`、`init-ld.xz`、`stub.xz` 全在）
  - 内核 Image 内含版本串 `4.19.157-perf-g92c089fc2d37`；`kernel/out/include/config/kernel.release` = `4.19.157-perf-g92c089fc2d37`
  - `out/.config`：`PID_NS/IPC_NS/USER_NS/CGROUP_DEVICE/CGROUP_PIDS/POSIX_MQUEUE/BRIDGE_NETFILTER/NETFILTER_XT_MATCH_ADDRTYPE/IP6_NF_NAT/OVERLAY_FS/MEMCG/MODVERSIONS/WIREGUARD` 全部 `=y`；`MODULE_SIG` 未开

### 为了跑通做出的 5 处适配（与小米6的差异）

1. `scripts/patch-modversions.py`：4.19 的 `check_version()` 是回移后的签名 `check_version(const struct load_info *info, ...)`，改为用正则定位函数体插入 `return 1`。
2. `scripts/patch-kernel-extras.py`：4.19.113 `lib/string.c` 没有 `stpcpy()`，clang 12 把 `tty_io.c:1137` 的 `strcpy` 优化成 `stpcpy` 导致链接失败；补上 mainline 后来加的 `stpcpy`。
3. `scripts/patch-wg-alioth.py`：CAF 4.19 树的 `ipv6_stub` 只有旧接口 `ipv6_dst_lookup`，没有 `ipv6_dst_lookup_flow`；WireGuard compat 的版本兜底宏因 SUBLEVEL 被钉成 157 不生效，直接改 `net/wireguard/socket.c` 调旧 API。
4. `KCFLAGS=-Wno-error=incompatible-function-pointer-types -Wno-error=incompatible-pointer-types`：源码树自带 `-Werror` 针对旧代码，clang 12 在 `fs/nfs/read.c` 断编译，定向降级（NFS/CIFS 保留）。
5. `HOSTCFLAGS=-fcommon`：Ubuntu 22.04 gcc 11 默认 `-fno-common`，`scripts/dtc` 报 `yylloc multiple definition`。
