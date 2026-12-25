# Linux 日志取证 / 时间线

## 适用特征

- 题目给 Linux 主机/日志包/内存镜像，要求找入侵路径、攻击者 IP、异常命令、flag。
- 信创应急响应题常见 auditd/journald/auth.log/中间件日志。

## 前置检查

1. 确认系统/版本：`/etc/os-release`、`uname -a`。
2. 确认日志范围：`/var/log/`、`journalctl`、`auditd`、应用日志。
3. 不要修改原始日志；先复制/只读分析。
4. 记录时间范围/时区。

## 采集命令

```bash
# 登录/认证
last -a | head -30
lastb | head -30
grep -Ei 'Failed|Accepted|Invalid|sudo' /var/log/auth.log /var/log/secure 2>/dev/null | tail -100

# systemd/journal
journalctl --since "2026-11-01" --until "2026-11-30" -o short-iso | tail -200
journalctl _COMM=sshd --since today | tail -100

# auditd
ausearch -m USER_LOGIN,USER_AUTH,EXECVE -ts recent 2>/dev/null | tail -100
aureport -au -i 2>/dev/null | tail -50

# 进程/网络/文件
ps aux --sort=-%cpu | head -20
ss -lntup
find /tmp /var/tmp /dev/shm -type f -mtime -7 -ls 2>/dev/null
find / -xdev -type f -newermt '2026-11-20' 2>/dev/null | head -50
```

## 时间线

- 把登录、命令执行、文件创建/修改、网络连接按时间排序。
- 关注：
  - 异常 IP/国家/时间段；
  - 新用户/SSH key/cron/systemd 服务；
  - `/tmp`/`/dev/shm` 可执行文件；
  - Web 目录新文件/WebShell；
  - 数据库/中间件异常日志。

## IOC 提取

```bash
grep -Eo '([0-9]{1,3}\.){3}[0-9]{1,3}' auth.log | sort | uniq -c | sort -nr | head
grep -Eo 'https?://[^ "]+' *.log | sort -u | head
```

## 预期输出

- 攻击者 IP、入口（SSH/Web/DB）、执行的命令、落地文件、持久化方式、flag。

## 判据/分支

| 现象 | 下一步 |
|---|---|
| 暴力破解 | 找成功登录 IP/时间 |
| 新用户/key | 查家目录/authorized_keys |
| cron/systemd 异常 | 查服务文件/执行内容 |
| Web 目录新文件 | 查 WebShell/上传日志 |
| 数据库异常 | 查慢日志/审计/备份 |

## 常见坑

- 日志被轮转/删除；查 `.gz`/`journal`/内存镜像。
- 时区不一致；统一 UTC/本地时间。
- 攻击者清理日志；用 auditd/EDR/流量交叉验证。
- 不要直接改原始日志。

## 参考

- `reference/XinChuang/pages/openEuler-SecHarden-SystemServices.html`
- `src/assets/skills/xinchuang/SKILL.md`
- `Tool/hayabusa-4.4.0-win-x64/`（Windows evtx）
