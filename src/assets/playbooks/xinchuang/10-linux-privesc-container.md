# Linux 提权 / 容器逃逸（信创环境）

## 适用特征

- 拿到低权限 shell，需要提权读 flag/配置。
- 目标是国产 Linux（麒麟/openEuler/UOS）或容器环境。
- 题目允许提权测试；不要破坏系统。

## 前置检查

1. `id`、`sudo -l`、内核/发行版。
2. 确认是否容器：`/.dockerenv`、cgroup、mount。
3. 备份/记录；不要执行不可逆操作。
4. 优先低风险路径（配置/密钥/SUID），再考虑内核漏洞。

## 基础枚举

```bash
id
uname -a
cat /etc/os-release
sudo -l
find / -xdev -perm -4000 -type f 2>/dev/null
find / -xdev -perm -2000 -type f 2>/dev/null
getcap -r / 2>/dev/null
crontab -l 2>/dev/null
ls -la /etc/cron.* /var/spool/cron 2>/dev/null
env
```

## 常见提权

| 路径 | 检查 |
|---|---|
| sudo | `sudo -l` 可执行命令/GTFOBins |
| SUID | 异常 SUID 程序/版本 |
| capabilities | `getcap` 异常 cap |
| cron | 可写脚本/目录 |
| PATH | 可写目录 + root 调用 |
| 服务 | 可写 systemd/启动脚本 |
| 内核 | 版本对应 CVE（谨慎） |
| 配置/密钥 | SSH key、数据库口令、云元数据 |

## 容器逃逸

```bash
ls -la /.dockerenv 2>/dev/null
cat /proc/1/cgroup
mount | head
ls -la /var/run/docker.sock 2>/dev/null
capsh --print 2>/dev/null
```

- Docker socket 可写 → 启特权容器挂载宿主。
- privileged + 设备 → 挂载宿主磁盘。
- 内核漏洞/ cgroup release_agent（按环境）。
- K8s：ServiceAccount token、API 权限、挂载 secret。

## 判据/分支

| 现象 | 下一步 |
|---|---|
| sudo 可执行 | GTFOBins 提权 |
| 异常 SUID | 查版本/利用 |
| cron 可写 | 写 root 任务 |
| docker.sock | 启特权容器 |
| 云元数据 | 拿凭据 |
| 内核漏洞 | 先确认版本/稳定利用 |

## 常见坑

- 内核漏洞可能崩溃；比赛慎用。
- 提权后不要破坏服务；先读 flag/配置。
- 容器内提权≠逃逸；确认边界。
- 不要执行不可信 exp。

## 参考

- `src/assets/skills/xinchuang/SKILL.md`
- `src/assets/playbooks/xinchuang/05-linux-log-forensics.md`
- `src/assets/playbooks/xinchuang/01-kylin-openeuler-hardening.md`
