---
id: xc-persistence
title: 持久化 / 挖矿 / 勒索排查（crontab / systemd / 启动项）
kind: xinchuang
triggers: 持久化、后门、挖矿、xmrig、kinsing、kdevtmpfsi、勒索、ransomware、加密后缀、crontab、systemd、启动项、rc.local、ld.so.preload、authorized_keys、定时任务、应急响应
---
# 题型卡 · 持久化 / 挖矿 / 勒索排查（crontab / systemd / 启动项）

## 1. 识别信号

- 题面：CPU 飙升、异常外联、文件被加密、开机自动重连，或直接问「找出持久化项并清除」。
- 挖矿：CPU 高、进程名伪装系统进程（`kdevtmpfsi`、`kinsing`、`xmrig` 类）、`stratum+tcp` 外联、`/tmp`/`/dev/shm` 可执行、crontab 拉取脚本、`LD_PRELOAD`、`top`/`ps`/`ss` 输出异常（命令被替换）。
- 勒索：勒索信、统一新后缀、文件高熵、时间集中的批量改名、备份/快照被删、`vssadmin`/`bcdedit` 痕迹（Windows）或批量 `openssl enc`（Linux）。
- 持久化面：cron/at/anacron、systemd unit/timer、rc.local/init.d/profile、authorized_keys、LD_PRELOAD、PAM、内核模块、应用启动脚本、容器 entrypoint。

## 2. 先读源码/题面/现场，取参数

- 题面取时间窗、主机或镜像、目标（找 IOC / 清除 / 恢复）；先只读取证，不要先杀进程、删文件或重启。
- 采集基线：`date; uptime; hostname; id; ps -ef --forest; ps -eo pid,user,pcpu,pmem,lstart,cmd --sort=-pcpu | head -20; ss -antp`。
- 记录 `/etc` 关键文件 mtime 留作时间线。

## 3. 解题链条（可复用）

1. cron/at：`crontab -l; cat /etc/crontab; ls -la /etc/cron.d /etc/cron.{hourly,daily,weekly,monthly} /var/spool/cron /var/spool/cron/crontabs 2>/dev/null; atq 2>/dev/null`；全量 grep `@reboot` 与 `curl|wget|base64|/dev/shm` 下载执行；注意 `anacron`、无扩展名文件、`cron.allow|deny`；`stat` 看写入时间。
2. systemd：`systemctl list-timers --all; systemctl list-unit-files --state=enabled; systemctl --failed`；枚举 `/etc/systemd/system`、`/usr/lib/systemd/system`、`/run/systemd/system`、`*.wants/`；可疑 unit 用 `systemctl cat <unit>` 与 `systemctl show -p FragmentPath,ExecStart,ExecStartPre <unit>`；判据：`ExecStart` 指向 `/tmp`/`/dev/shm`、含 base64/`sh -c`、`Restart=always`、`User=root`、短周期 `OnUnitActiveSec`。处置：`systemctl disable --now <unit>`，删 unit 与 `*.wants` 链接，`systemctl daemon-reload`。
3. 启动项/账号/凭据：`/etc/rc.local`、`/etc/init.d`、`/etc/profile`、`/etc/profile.d/*.sh`、`~/.bashrc`、`~/.profile`；`cat /etc/ld.so.preload`、`LD_PRELOAD` 环境；`awk -F: '$3==0' /etc/passwd`、新增账号、`/etc/shadow` 空口令；`~/.ssh/authorized_keys`、`/root/.ssh` 新私钥；`/etc/sudoers.d`。
4. 内核/无文件：`lsmod`、`/proc/modules`；对比 `ps` 与 `/proc` 找隐藏进程；`/proc/<pid>/maps` 异常 so；`/proc/<pid>/exe` 常为 `(deleted)`，存活时先 `cp /proc/<pid>/exe` 留证再分析。
5. 挖矿：定位矿进程与守护（父子、定时拉起、看门狗）；先保全 `/proc/<pid>/exe`、`cmdline`、`environ`、`lsof -p <pid>`、`ss -antp` 中的矿池 IP/端口、cron/unit 文件；再停守护→杀矿→删文件→清 cron/unit→`daemon-reload`→复查；回溯入口（Redis 未授权、SSH 弱口令、Web 漏洞、容器逃逸）。
6. 勒索：先断网隔离、保留内存，不重启、不格式化；按勒索信/扩展名/`strings` 与哈希识别家族，查解密器或备份/快照恢复；Linux 查 `openssl enc`、`.bash_history`、异常 SSH 登录；Windows 查卷影删除、RDP/爆破日志；恢复后补离线备份、补丁、最小权限。
7. 报告：每条持久化项列「位置、命令、时间、哈希、关联进程」，附时间线与处置后复验（`crontab -l`、`systemctl list-timers`、`find` 再查一遍）。

## 4. 复用边界（相似题怎么套）

- 只问 cron → 第 1 步；只问 systemd → 第 2 步；问「有哪些启动点」→ 第 1–4 步清单式答；给镜像/磁盘先转 xc-15 只读挂载。
- Web 入侵后续 → 转 xc-13；挖矿+Web → 入口线与驻留线并行；只要「排查思路」→ 给检查顺序与判据，不动手破坏现场。

## 5. 常见坑（真实踩过）

- 只跑 `crontab -l` 只看当前用户，会漏 `/etc/cron*`、`/var/spool/cron`、`@reboot` 与其它用户。
- 挖矿多有守护/看门狗，直接 kill 会被拉起；先断守护与 cron/unit，再杀；别漏 `LD_PRELOAD` 与被替换的系统命令。
- 先重启/删文件会丢内存与 `/proc/<pid>/exe` 证据；`(deleted)` 的 exe 进程存活时可复制。
- `systemctl disable` 不删 unit，残留 `*.wants` 链接会复活，清完要 `daemon-reload`。
- 隐蔽持久化别漏 `authorized_keys`、`/etc/ld.so.preload`、PAM、`/etc/profile.d`、容器 entrypoint、`cron.d` 无扩展名文件。
- 勒索时不要重启/关电源；先断网、留内存、找解密线索，查快照/离线备份。挖矿/勒索常是症状，入口在 Web/数据库/弱口令，不修入口会复发。

## 6. 检索关键词

`search_knowledge("持久化 crontab systemd 启动项 挖矿 勒索 应急")`；`search_skill("持久化 挖矿 勒索 应急响应")`；知识：`openEuler-systemd持久化后门排查.md`；playbook：`xinchuang/10-linux-privesc-container.md`。
