# AWD 日志监控 / 攻击告警

## 适用特征

- AWD 需要实时发现对手攻击、封 IP、定位入口。
- 有 Web/SSH/中间件/数据库日志。
- 目标：快速告警 + 取证 + 阻断。

## 前置检查

1. 确认日志路径/轮转/时区。
2. 先 tail 观察正常流量，避免误报。
3. 不要直接清空日志；先备份。
4. 只监控授权目标。

## Web 访问日志

```bash
# 高频 IP / 4xx/5xx / 敏感路径
tail -f /var/log/nginx/access.log
grep -E 'union|select|eval|base64|\.\./|/etc/passwd|cmd=' /var/log/nginx/access.log | tail -50
awk '{print $1}' /var/log/nginx/access.log | sort | uniq -c | sort -nr | head
```

- 关注：上传、`/shell`、`/.git`、`/backup`、异常 UA、异常长度。
- 对手可能用 200 隐藏成功；结合响应大小/时间。

## SSH / 认证

```bash
grep -Ei 'Failed|Accepted|Invalid' /var/log/auth.log /var/log/secure 2>/dev/null | tail -100
last -a | head
```

- 暴力破解 → 封 IP/改口令/key。
- 成功登录但陌生 IP → 重点。

## 中间件 / 数据库

- Tomcat/TongWeb：`localhost_access_log`、`catalina.out`、管理控制台日志。
- MySQL/达梦：慢日志/审计/错误日志。
- Redis：`redis.log`、未授权访问。

## 快速阻断

```bash
# 示例：iptables 封 IP（确认不是队友/平台）
iptables -I INPUT -s <IP> -j DROP
# 或 firewalld rich rule
firewall-cmd --permanent --add-rich-rule='rule family=ipv4 source address=<IP> reject'
firewall-cmd --reload
```

- 封 IP 前确认来源；避免封网关/平台。
- 记录封禁时间/原因。

## 告警脚本（示例）

```python
import re
import time
from pathlib import Path

log = Path("/var/log/nginx/access.log")
pat = re.compile(r"(union|select|eval|base64|\.\./|/etc/passwd|cmd=)", re.I)
seen = set()
while True:
    try:
        lines = log.read_text(errors="ignore").splitlines()[-200:]
    except OSError:
        time.sleep(2); continue
    for line in lines:
        if pat.search(line) and line not in seen:
            seen.add(line)
            print("[ALERT]", line[:300])
    time.sleep(2)
```

## 判据/分支

| 现象 | 下一步 |
|---|---|
| 高频 404/500 | 扫描/爆破；看路径 |
| SQLi 关键字 | 找注入点/表/flag |
| 上传请求 | 查落地文件/WebShell |
| 成功登录陌生 IP | 改口令/key，封 IP |
| 日志被清 | 用备份/其他日志补 |

## 常见坑

- 只看 access.log，忽略中间件/数据库。
- 误封队友/平台。
- 日志轮转/压缩；查 `.gz`。
- 对手慢速/低频率；看行为不是只看关键词。

## 参考

- `src/agent/troubleshoot.py`、`src/agent/traffic.py`
- `src/assets/playbooks/awd/01-opening-defense.md`
- `src/assets/playbooks/awd/04-traffic-analysis.md`
