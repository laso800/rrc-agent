# SSH 暴力破解（爆破）与公钥登录取证：Linux auth.log / Failed password / Accepted publickey / 证据链

适用：Linux 应急「SSH 爆破后成功登录」「Accepted publickey 溯源」；等保「入侵防范/安全审计」。

## 一、日志与命令
```bash
# 失败尝试统计（来源 IP Top）
grep -E 'Failed password|Invalid user|Failed publickey' /var/log/auth.log /var/log/secure 2>/dev/null | head
grep 'Failed password' /var/log/auth.log | awk '{for(i=1;i<=NF;i++) if($i=="from") print $(i+1)}' | sort | uniq -c | sort -rn | head
grep -E 'Invalid user' /var/log/auth.log | awk '{print $8}' | sort | uniq -c | sort -rn | head
# 成功登录（重点看 publickey / password、源 IP、用户、时间）
grep -E 'Accepted (publickey|password|keyboard-interactive)' /var/log/auth.log | tail -30
last -a | head -20; lastb | head -20; lastlog
# 会话与提权
grep -E 'session opened|sudo:|COMMAND=' /var/log/auth.log | tail -30
journalctl -u sshd --since '-2 days' --no-pager | grep -E 'Accepted|Failed|Invalid'
ausearch -m USER_LOGIN,USER_AUTH,CRED_ACQ -i 2>/dev/null | tail -30
```
- 时间线：失败尝试集中于某 IP/某时段 → 是否出现同一 IP 或同一时段的 `Accepted`（爆破成功）或 `Accepted publickey`（新公钥被加/合法登录）。
- 成功登录后行为：`sudo` 命令、`~/.bash_history`、`/var/log/secure`、新增进程/网络连接、cron/systemd/authorized_keys 变更。

## 二、确认是否被入侵
```bash
# 公钥与账号变更
ls -la --time-style=full-iso ~/.ssh/ /root/.ssh/ 2>/dev/null; cat ~/.ssh/authorized_keys 2>/dev/null
stat /etc/passwd /etc/shadow /etc/sudoers /etc/sudoers.d/* 2>/dev/null
awk -F: '($3==0){print}' /etc/passwd; awk -F: '($2==""){print $1}' /etc/shadow
grep -RIl 'ssh-rsa\|ssh-ed25519\|ecdsa-sha2' /home /root 2>/dev/null | head
# 近期文件/持久化
find / -xdev -mmin -240 -type f -not -path '/proc/*' -not -path '/sys/*' 2>/dev/null | head -40
crontab -l; ls -lt /etc/cron.d /etc/cron.daily 2>/dev/null; systemctl list-unit-files --state=enabled | head
```
- 结论判定：若爆破失败 IP 随后出现 `Accepted` → 口令被猜中/泄露；若 `Accepted publickey` 对应**未知公钥**（authorized_keys mtime 与登录时间接近）→ 攻击者植入公钥；若来自运维白名单/堡垒机 IP → 可能为合法运维，需核实。
- 来源：`Accepted publickey for <user> from <ip> port <port> ssh2: <keytype> <fingerprint>`；用指纹定位 `authorized_keys`。

## 三、处置
1. 留证：保存 auth.log/secure 相关行、`last`/`lastb` 输出、authorized_keys 副本与哈希、时间线。
2. 阻断：防火墙/安全组封禁攻击 IP（先确认非队友/平台）；`iptables -I INPUT -s <IP> -j DROP`（按现场）。
3. 清除：删除未知公钥（备份原文件）、改密（`passwd`）、禁用口令登录 `PasswordAuthentication no`、`PermitRootLogin no`、`systemctl reload sshd`。
4. 查后门：新增 UID0/账号、sudoers、cron、systemd、`ld.so.preload`、webshell、异常外联；必要时重装。
5. 复核：`sshd -T`、重新登录测试（新证书/新口令）、日志无异常；报告给用户。

## 四、答题要点
统计失败尝试（IP/账号/次数）→ 找成功登录（Accepted，尤其爆破 IP 后续成功）→ 查登录后行为/公钥/账号变更 → 判定是否入侵 → 留证+封禁+改密/删公钥+查持久化→复核。
