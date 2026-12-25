# AWD 开场 10 分钟防守清单

## 适用特征

- AWD 红蓝攻防，开局需要同时「保服务 + 防失分 + 找 flag」。
- 目标：先活下来，再谈攻击。
- 默认只检查；fix 前备份/确认。

## 0-2 分钟：备份与基线

```bash
# 网站/配置/数据库目录（按题目路径改）
tar czf /tmp/backup_$(date +%s).tgz /var/www /etc/nginx /etc/ssh 2>/dev/null
cp -a /var/www/html /tmp/html.bak 2>/dev/null
```

- 记录当前端口/进程/用户，作为后续对比基线。
- 不要覆盖比赛提供的备份脚本。

## 2-4 分钟：账号与入口

```bash
awk -F: '($3==0){print "UID0:",$1}' /etc/passwd
awk -F: '($2==""){print "EMPTY:",$1}' /etc/shadow 2>/dev/null
cat /etc/passwd | tail -10
find / -xdev -name authorized_keys -ls 2>/dev/null
crontab -l 2>/dev/null
ls -la /etc/cron.* 2>/dev/null
systemctl list-unit-files --state=enabled 2>/dev/null | head -30
```

- 发现陌生用户/key/cron/systemd → 记录并评估删除。
- 不要直接删比赛服务账号。

## 4-6 分钟：WebShell 与文件

```bash
find /var/www -type f \( -name '*.php' -o -name '*.jsp' -o -name '*.aspx' -o -name '*.jspx' \) -mmin -120 -ls 2>/dev/null
grep -RIlE 'eval\(|assert\(|system\(|passthru\(|base64_decode\(|Runtime\.getRuntime|ProcessBuilder' /var/www 2>/dev/null | head -50
find /tmp /var/dev/shm /var/tmp -type f -perm -111 -ls 2>/dev/null
```

- 可疑文件先复制到隔离目录，再删除/替换。
- 对比备份/原始源码；比赛可能故意留后门。

## 6-8 分钟：进程与网络

```bash
ps aux --sort=-%cpu | head -20
ss -lntup
ss -antp | head -50
lsof -i -P -n 2>/dev/null | head -30
```

- 陌生监听/外联 → 查进程/文件/启动项。
- 不要一上来杀全部进程；先确认业务。

## 8-10 分钟：加固与 flag

```bash
# 权限/配置（按题目）
chmod 600 /etc/shadow
# 防火墙只放行必要端口（谨慎）
# 修改默认口令/密钥（按题目）
```

- 读 flag：`/flag`、`/flag.txt`、环境变量、Web 目录、数据库。
- 记录并提交；批量轮询见 `03-batch-flag.md`。

## 判据/分支

| 现象 | 下一步 |
|---|---|
| 陌生 UID0/key/cron | 先备份，再移除 |
| WebShell | 隔离样本，替换/删除，查入口 |
| 陌生外联 | 查进程/文件/定时任务 |
| 服务被改 | 用备份恢复，改口令 |
| 找不到漏洞 | 看流量/日志，找对手 payload |

## 常见坑

- 直接删文件导致服务挂 → 先备份/替换。
- 改 SSH/防火墙把自己锁死 → 保留会话。
- 只防守不拿 flag → 分数不够。
- 不记录证据 → 复盘/申诉困难。

## 参考

- `src/agent/awd.py`（scan_webshells/backup_dir/extract_flags/scan_ports）
- `src/assets/playbooks/awd/02-webshell-hunt.md`
- `src/assets/playbooks/awd/03-batch-flag.md`
