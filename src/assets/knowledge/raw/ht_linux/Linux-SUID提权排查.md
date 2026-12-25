# Linux SUID 提权与异常 SUID 文件排查

适用：Linux 应急/CTF「SUID 提权」「异常 SUID 后门」；等保「最小权限」。

## 一、枚举命令
```bash
# 全盘 SUID / SGID（排除无关挂载，避免噪音）
find / -xdev -perm -4000 -type f -ls 2>/dev/null
find / -xdev -perm -2000 -type f -ls 2>/dev/null
# 仅看权限位与路径
find / -xdev -perm -4000 -type f -printf '%m %u %g %TY-%Tm-%Td %p\n' 2>/dev/null
# 能力位（capabilities）与 sudo 权限
getcap -r / 2>/dev/null
sudo -l 2>/dev/null
```
- 系统自带 SUID 清单基线：`su`, `sudo`, `passwd`, `chsh`, `gpasswd`, `newgrp`, `mount`, `umount`, `pkexec`, `fusermount`, `polkit-agent-helper-1`（发行版略有差异）。
- **异常信号**：SUID 文件位于 `/tmp`、`/var/tmp`、`/home`、`/opt`、源码目录；文件名伪装（`.bash`、`backup`、`root`）；修改时间与入侵时间吻合；`rpm -qf <path>`/`dpkg -S <path>` 不属于任何软件包；`rpm -V` 校验失败。
- 常见提权链（GTFOBins）：`find . -exec /bin/sh -p \; -quit`、`vim`/`less`/`nano` 的 `:!/bin/sh`、`python -c 'import os;os.system("/bin/sh")'`、`perl`/`ruby`/`awk`/`nmap --interactive`、`tar`/`cp`/`env`/`chmod`/`bash -p` 等——按 `find` 结果中具体程序对照 GTFOBins 验证是否可提权。
- 后门脚本特征：SUID root 的 sh/bash 副本（`cp /bin/bash /tmp/.b; chmod u+s /tmp/.b`）、SUID 的 `msfvenom`/`nc`/自定义 ELF；`strings` 看是否绑定反连；`stat` 与创建时间。

## 二、排查步骤
1. 运行 `find ... -perm -4000` 得到清单，与发行版基线对比，重点看非包管理、非标准路径、近期 mtime。
2. 用 `rpm -qf`/`dpkg -S` 验证归属；`rpm -V` 检查完整性；`stat` 查看时间；`sha256sum` 记录。
3. 对可执行文件用 `strings`/`file` 判断是否后门（如绑定 shell/外联）；对照 GTFOBins 判断可提权风险。
4. 查谁创建：`/var/log/secure`、auditd（`ausearch -f <path>`）、bash history、`find / -mmin` 同期文件。
5. 检查 `capabilities`（`getcap -r /`）与 `sudoers` 配置是否存在 `NOPASSWD` 等提权面。

## 三、处置
- 留证：记录路径、权限、属主、mtime、sha256、`rpm -qf` 结果、`strings` 输出；复制到隔离目录。
- 清除：`chmod u-s <file>` / `chown root:root <file>`（属主错误时）或删除后门文件（先留副本）；按需重装被篡改软件包（`rpm -V` 失败时 `dnf reinstall`）。
- 加固：定期 SUID 基线核查；最小权限/去除非必要 SUID；限制 sudo；审计 write/exec（auditd）。
- 复核：重新 `find` 清单无异常；`getcap` 干净；提权尝试应失败。

## 四、答题要点
`find / -perm -4000` 列 SUID → 与基线/包管理比对找异常 → 识别后门或 GTFOBins 可用项 → 读取 flag/验证提权 → 记录证据 → 清除与基线复核。
