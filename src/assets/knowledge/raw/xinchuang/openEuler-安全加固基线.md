# openEuler 安全加固基线（账号 / SSH / 服务 / 文件权限 / 审计）

适用：信创安全场景「openEuler 安全加固」「等保基线核查」；与 `openEuler-SecHarden-*` 页面配套。

## 一、账号与口令
```bash
awk -F: '($3==0){print "UID0:",$1}' /etc/passwd          # 仅 root 应为 UID 0
awk -F: '($2==""){print "EMPTY:",$1}' /etc/shadow         # 空口令账号
awk -F: '($2 ~ /^!/ || $2 ~ /^\*/){print "LOCKED:",$1}' /etc/shadow
chage -l root; chage -l <user>                            # 口令有效期
grep -E '^(PASS_MAX_DAYS|PASS_MIN_DAYS|PASS_MIN_LEN|PASS_WARN_AGE)' /etc/login.defs
grep -E 'pam_pwquality|pam_faillock|pam_tally' /etc/pam.d/system-auth /etc/pam.d/password-auth 2>/dev/null
```
- 基线：无空口令、无多余 UID 0 账号、口令≥8 位含三类字符、90 天更换、失败 5 次锁定；`/etc/shadow` 权限 600、`/etc/passwd` 644。
- 锁定/解锁：`passwd -l <user>` / `passwd -u <user>`；`faillock --user <user>` 查看/重置 `faillock --user <user> --reset`。

## 二、SSH 加固
```bash
sshd -T | grep -Ei 'permitrootlogin|passwordauthentication|maxauthtries|port|permitemptypasswords|banner'
```
`/etc/ssh/sshd_config` 基线：`PermitRootLogin no`（或 `prohibit-password`）、`PasswordAuthentication no`（用密钥）、`PubkeyAuthentication yes`、`MaxAuthTries 4`、`PermitEmptyPasswords no`、`ClientAliveInterval 300`、`ClientAliveCountMax 3`、改默认端口（可选）；改完 `sshd -t && systemctl reload sshd`。排查 `~/.ssh/authorized_keys`、`/etc/ssh/sshd_config.d/`、`AllowUsers`。

## 三、服务与网络
```bash
systemctl list-unit-files --state=enabled
systemctl --failed
systemctl status firewalld --no-pager; firewall-cmd --list-all
ss -lntup
```
- 关闭/禁用非必要服务（telnet、rsh、ftp、nfs、rpcbind 等）；开启 firewalld，仅放行必需端口；`ss -lntup` 核对监听地址（DB 不监听 0.0.0.0）。
- 内核参数（`/etc/sysctl.conf` / `sysctl -a`）：`net.ipv4.ip_forward=0`（非路由）、`net.ipv4.conf.all.accept_redirects=0`、`net.ipv4.tcp_syncookies=1`、`kernel.randomize_va_space=2`、`fs.protected_hardlinks=1`、`fs.protected_symlinks=1`。
- SELinux：`getenforce`（Enforcing 为佳）；`/etc/selinux/config`。

## 四、文件权限与审计
```bash
stat -c '%a %n' /etc/shadow /etc/passwd /etc/group /etc/sudoers
find / -xdev -perm -4000 -type f -ls 2>/dev/null          # SUID 清单
find / -xdev -perm -0002 -type f -ls 2>/dev/null | head   # 全局可写文件
find / -xdev -type d \( -name '*.git' -o -name 'backup*' \) 2>/dev/null
systemctl status auditd --no-pager; auditctl -l; ausearch -m USER_LOGIN -ts recent | tail -20
```
- 关键文件权限收口：`/etc/shadow` 600、`/etc/gshadow` 600、`/etc/sudoers` 440；`/tmp` 加 sticky（1777）。
- 开启 auditd 并对账号变更、提权、sudo、关键文件写入配置规则（`auditctl -w /etc/passwd -p wa -k passwd_watch`）。
- 日志：`journalctl -p err -b`、`/var/log/secure`、`/var/log/messages` 复核。

## 五、验收
无空口令/多余 UID0；`sshd -T` 符合基线；enabled 服务清单已最小化；firewalld 运行且规则最少；SUID 清单已核对；auditd 运行并有规则；`/etc/shadow` 权限 600。每项留 `Before/After` 输出或截图作为证据。
