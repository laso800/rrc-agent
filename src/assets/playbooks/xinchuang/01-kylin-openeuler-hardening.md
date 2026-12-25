# 麒麟 / openEuler 基线加固检查

## 适用特征

- 题目给一台麒麟/openEuler/国产 Linux 主机（SSH 或本地 shell）。
- 要求：安全加固、基线检查、关闭高危服务、账号/SSH/权限/审计。
- 可能是运维题，也可能是 AWD 防守题。

## 前置检查

1. 确认发行版/版本：`cat /etc/os-release`、`uname -a`。
2. 确认权限：`id`、`sudo -l`。
3. 备份关键配置：`cp -a /etc/ssh/sshd_config /root/sshd_config.bak`。
4. 默认只检查；fix 前确认影响，不要把自己锁在门外。

## 一键检查脚本（只读）

```bash
#!/bin/bash
echo "== OS =="
cat /etc/os-release 2>/dev/null | head -5
uname -a

echo "== 账号 =="
awk -F: '($3==0){print "UID0:",$1}' /etc/passwd
awk -F: '($2==""){print "EMPTY_PASS:",$1}' /etc/shadow 2>/dev/null
echo "sudo:"
sudo -l 2>/dev/null || true
echo "cron:"
crontab -l 2>/dev/null || true

echo "== SSH =="
grep -Ei '^\s*(PermitRootLogin|PasswordAuthentication|MaxAuthTries|Protocol|X11Forwarding)' /etc/ssh/sshd_config 2>/dev/null
sshd -t 2>&1 || true

echo "== SUID/SGID =="
find / -xdev -perm -4000 -type f 2>/dev/null | head -50
find / -xdev -perm -2000 -type f 2>/dev/null | head -30

echo "== 服务/端口 =="
systemctl list-unit-files --state=enabled 2>/dev/null | head -50
ss -lntup 2>/dev/null

echo "== 防火墙/审计 =="
firewall-cmd --list-all 2>/dev/null || true
auditctl -l 2>/dev/null || true
systemctl is-active auditd 2>/dev/null || true

echo "== 麒麟安全 =="
security-switch --get 2>/dev/null || true
getstatus 2>/dev/null || true
security-reinforce --help 2>/dev/null | head -20 || true

echo "== 文件权限 =="
ls -ld /tmp /var/tmp /home 2>/dev/null
find / -xdev -type f -perm -0002 2>/dev/null | head -30
```

## 常见加固项（fix 示例，谨慎）

```bash
# SSH：禁止 root 登录、关闭密码登录（先确认有密钥/其他账号）
sed -i 's/^#\?PermitRootLogin.*/PermitRootLogin no/' /etc/ssh/sshd_config
sed -i 's/^#\?PasswordAuthentication.*/PasswordAuthentication no/' /etc/ssh/sshd_config
sshd -t && systemctl reload sshd

# umask
echo "umask 0077" >> /etc/profile

# 登录失败锁定（不同发行版工具不同）
# RHEL/麒麟系：faillock / pam_tally2
# Debian/openEuler 系：pam_faillock

# 关闭高危服务
systemctl disable --now telnet.socket rlogin.socket 2>/dev/null || true

# 防火墙
firewall-cmd --permanent --add-service=ssh
firewall-cmd --reload
```

## 麒麟专用

```bash
security-switch --get
security-reinforce --help
# 按官方 184 项指南逐项检查；不要直接全量 fix
```

## 预期输出

- 检查脚本输出：UID0 账号、空口令、SSH 配置、SUID、监听端口、防火墙、审计、麒麟安全状态。
- 加固后：高危项消失/配置符合基线。

## 判据/分支

| 现象 | 下一步 |
|---|---|
| 有空口令/UID0 | 优先修账号；记录证据 |
| SSH root 可登录 | 题目允许则关；否则记风险 |
| 高危服务开启 | 关闭/限制 |
| 防火墙关闭 | 开启并放行必要端口 |
| auditd 未运行 | 启动/配置 |
| 麒麟安全未开 | `security-switch`/`security-reinforce` |

## 常见坑

- 改 SSH 配置前先保留一个可用会话；避免锁死。
- 不同发行版服务名/工具不同（firewalld/ufw、faillock/pam_tally2）。
- 不要全量 `security-reinforce`；先看修改影响。
- AWD 中 fix 可能影响业务；默认只检查，确认后再改。

## 参考

- `reference/XinChuang/pdf/Kylin-Security-Hardening-Guide.pdf`（184 项）
- `reference/XinChuang/pages/Kylin-Security-Center-Manual.md`、`Kylin-Security-Guide.md`
- `reference/XinChuang/pages/openEuler-SecHarden-*.html`
- `src/assets/skills/xinchuang/SKILL.md`
