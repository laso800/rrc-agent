---
id: xc-memory-forensics
title: 内存与镜像取证（Volatility / 磁盘镜像 / 时间线）
kind: xinchuang
triggers: 内存取证、内存镜像、mem dump、Volatility、vol3、vol.exe、磁盘镜像、E01、VMDK、时间线、mactime、fls、icat、注册表、hashdump、malfind、pstree、timeliner
---
# 题型卡 · 内存与镜像取证（Volatility / 磁盘镜像 / 时间线）

## 1. 识别信号

- 附件为 `.raw/.mem/.dmp/.vmem/.img/.dd/.E01/.vmdk/.vhd/.ova`，或题面给「内存/磁盘镜像、快照」，要求查进程、命令、连接、哈希、注入、文件时间。
- 典型问法：「某进程做了什么」「何时落地/删除文件」「挖矿/勒索进程与 C2」「密钥在不在内存」。
- Windows 内存用 `windows.*` 插件，Linux 内存用 `linux.*`，磁盘镜像走分区表 + 文件系统 + 时间线。

## 2. 先读源码/题面，取本题参数

- 认格式：`file "$IMG"`；内存先 `vol.exe -f "$IMG" banners` 判 OS/版本，再 `windows.info`/`linux.pslist` 确认。
- Volatility3 在 `.venv\Scripts\vol.exe`；`vol.exe -h` 看插件名与版本（各版本有差异）；缺符号按内核版本离线放 symbols 或 `--symbol-dirs`，不硬猜 profile。
- 从题面取时间窗、时区、用户/进程/IP 关键词与问题；输出落盘（`> work/xxx.json`）。

## 3. 解题链条（可复用）

1. `mkdir -p work && sha256sum "$IMG" > work/img.sha256`；只在副本上分析，原件只读。
2. 总览：`banners`；Windows 再 `windows.info`（内核/符号/系统时间），`windows.pslist`/`pstree`/`psscan`/`cmdline`/`envars`/`cmdscan`/`consoles`（后三者找启动参数与历史命令；psscan 对比隐藏/已退出）。
3. 注入：`windows.malfind`/`hollowprocesses`/`suspicious_threads`/`svcscan`/`svcdiff`、`windows.handles --pid <PID>`、`yarascan`；命中后回到进程与父进程。
4. 网络/凭据：`windows.netscan`/`netstat`；`windows.hashdump`/`lsadump`；`windows.hivelist`、`windows.printkey --key "<路径>"`、`windows.userassist`/`scheduled_tasks`/`mftscan`。
5. 文件与时间线：`windows.filescan` 过滤目标名/路径；`windows.dumpfiles --physaddr <ADDR>`（或 `-Q`）导出后核对文件头与哈希；`vol.exe -f "$IMG" timeliner`（版本差异以 `-h` 为准）按时间窗过滤。
6. Linux 内存：`linux.pslist`/`psaux`/`psscan`/`pstree`/`bash`/`envars`/`sockstat`/`lsof`/`check_syscall`/`check_modules`/`check_creds`/`malfind`/`elfs`。
7. 磁盘：`mmls "$D"` 或 `fdisk -l "$D"`；E01 用 `ewfinfo`/`ewfexport -t raw`，VMDK 用 `qemu-nbd --read-only` 或 `guestmount -o ro`；分区 `mount -o ro,noatime,noload /dev/loopXpY /mnt/img`。文件系统层：`fls -r -p -o <offset> "$D" > work/body.txt`、`istat -o <offset> "$D" <inode>`、`icat -o <offset> "$D" <inode> > work/out`；删文件看 `fls -d` 的 `*`、`debugfs -R 'lsdel'`，`photorec`/`foremost` 兜底；时间线：`fls -m C: -r -p -o <offset> "$D" > body.txt && mactime -b body.txt -d -z UTC > timeline.csv`。
8. Windows 磁盘：取 `Windows/System32/config/` 下 SAM/SYSTEM/SOFTWARE/SECURITY、`winevt/Logs/*.evtx`、`Users/*/NTUSER.DAT`，hivex/regripper 或 Vol3 插件解析；`$MFT` 用 MFTECmd/analyzeMFT，EVTX 用 EvtxECmd/Hayabusa。
9. 互证：内存时间、磁盘 MACB、EVTX 三线互证，统一时区；输出「问题 → 插件/命令 → 关键输出 → 结论」表。

## 4. 复用边界（相似题怎么套）

- 只给内存 → 第 2–6 步；只给磁盘 → 第 7–8 步；都有 → 先内存后磁盘再合并时间线。
- 只问进程链 → pslist/pstree/psscan/cmdline；只问注入 → malfind + hollowprocesses + yarascan；只问凭据 → hashdump/lsadump + printkey；只问文件何时删 → mftscan + filescan + fls/istat。
- 题给 `vol2` 命令（`--profile=...`）→ 平移为 Vol3 插件名；加密容器/LVM/RAID 先 `lsblk`、`file` 识别，密钥在内存或题面时在副本上解密。

## 5. 常见坑（真实踩过）

- Vol3 依赖内核符号：`windows.info` 报符号缺失时按版本放 symbols 或 `--symbol-dirs`，别硬编 profile。
- 进程名可伪装：看 pstree/ppid、cmdline、exe 路径；psscan 的已退出与隐藏进程要区分。
- `dumpfiles` 按 `filescan` 地址传 `--physaddr`/`-Q`；导出后核对哈希与文件头。
- `malfind` 不全是恶意（JIT/加壳会命中），要结合 yarascan、路径与行为。
- 时间线统一 UTC/本地、FAT/NTFS 精度、EVTX 时区；先按时间窗过滤再下结论。
- 磁盘只读；E01 先 `ewfexport` 转 raw 再挂载；VMDK 用 `qemu-nbd --read-only`。

## 6. 检索关键词

`search_knowledge("Volatility3 内存取证 malfind pstree hashdump 磁盘镜像 E01 时间线 mactime fls")`；`search_skill("内存镜像 磁盘取证")`；playbook：`xinchuang/05-linux-log-forensics.md`；旧卡：xc-06、xc-09。
