# openEuler 加固 基线 SSH umask auditd firewalld SecHarden

> 来源：openEuler 官方 SecHarden 文档。
> 本地原文：`reference/XinChuang/pages/openEuler-SecHarden-Auth.html`、`openEuler-SecHarden-FilePermissions.html`、`openEuler-SecHarden-SystemServices.html`

## 适用

openEuler/Anolis/国产 Linux 加固、等保基线、SSH/权限/服务检查。

## 检查项

- 授权认证：`umask 0077/0027`、密码策略、登录失败锁定、root 登录限制。
- 文件权限：关键目录/文件权限、SUID/SGID、world-writable。
- 系统服务：关闭 telnet/rlogin/ftp 等；SSH 客户端/服务端算法加固。
- 内核参数：`sysctl`、ASLR、SYN flood、IP 转发。
- 审计/日志：`auditd`、`rsyslog`/`journald`。
- 防火墙：`firewalld`/`nftables`。

## 常用命令

```bash
grep -R "umask" /etc/profile /etc/bashrc /etc/profile.d/ 2>/dev/null
grep -Ei 'PermitRootLogin|PasswordAuthentication|MaxAuthTries|KexAlgorithms|Ciphers' /etc/ssh/sshd_config
systemctl list-unit-files --state=enabled
ss -lntup
firewall-cmd --list-all
auditctl -l
```

## 参考

- `reference/XinChuang/pages/openEuler-SecHarden-*.html`
- `reference/XinChuang/pages/secScanner-Gitee.html`（openEuler secScanner：基线/漏洞/rootkit）
