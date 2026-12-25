---
id: xc-linux-hardening
title: 麒麟/openEuler Linux 安全基线加固与核查
kind: xinchuang
triggers: 麒麟加固、openEuler 基线、银河麒麟、KySEC、等保三级、安全加固、基线核查、sshd_config、账号口令策略、auditd、firewalld、SUID 检查、security-reinforce、麒麟安全中心
---
# 题型卡 · 麒麟/openEuler Linux 安全基线加固与核查

## 1. 识别信号
- 题面：银河麒麟 V10、openEuler、UOS、等保三级/四级、基线核查、加固报告、整改前后对比。
- `/etc/os-release` 含 Kylin/openEuler；有 KySEC、security-reinforce、security-switch、secScanner。
- 动作“查配置→列差距→整改→复验”；高频：空口令、UID 0、root 远程登录、口令策略、SSH、SUID、世界可写、telnet/ftp、防火墙、auditd、时间同步。
- 邻类：提权看 sudo/SUID/内核，systemd 后门看异常 unit，日志题还原时间线；`openeuler/kylin` 是 Apache Kylin 非麒麟 OS。

## 2. 先读源码/题面，取本题参数
- 主机/发行版/权限：读题面与 `/etc/os-release`、`uname -a`、`id`。
- 基线等级与范围：读题面/附件/评分规则，确认等保级别或自定义清单，区分只读核查与允许整改。
- SSH 生效配置：`systemctl` 查 unit、`sshd -T` 读合并值，回溯主配置与 `sshd_config.d/*.conf`。
- 工具子命令/日志路径以现场 `--help`、手册为准；业务端口/白名单、备份与交付目录、验收格式读题面；改前存原件哈希。

## 3. 解题链条（可复用）
1. 固定现场：`date -Ins`、`uname -a`、`cat /etc/os-release`、`id`，配置 `sha256sum` 备份；工具 `security-reinforce --help`、`security-switch --get`、`secScanner --help` 先看再按检查/扫描/报告执行，无工具转手工。

2. 拆基线：按身份鉴别、访问控制、安全审计、入侵防范、网络服务、文件权限、日志时间分组，逐项记“命令/期望/当前/证据”。

3. 账号与口令：`awk -F: '$3==0{print $1}' /etc/passwd`；`awk -F: '$2==""{print $1}' /etc/shadow`；`chage -l "$USER"`；`grep -E '^PASS_' /etc/login.defs`；`grep -REn 'pam_(pwquality|faillock)' /etc/pam.d/`。判据：无多余 UID 0/空口令，长度/复杂度/有效期/锁定符合题面；PAM 需 `deny` 与 `unlock_time`。

4. SSH 看 `sshd -T | grep -Ei 'permitrootlogin|passwordauth|permitempty|maxauthtries'`；判据：root/口令/空口令登录、尝试次数、超时符合题面；有可用密钥再禁口令。

5. 特权与权限：`find / -xdev -perm -4000 -ls 2>/dev/null`；`find / -xdev -perm -0002 -ls 2>/dev/null`；`stat -c '%a %U:%G %n' /etc/shadow /etc/ssh/sshd_config`。判据：`shadow` 不可被普通用户读、关键文件不可非授权写；SUID 逐个解释业务必要性。

6. 服务/网络：`systemctl list-unit-files --state=enabled; ss -lntup; firewall-cmd --list-all || iptables -S`；判据：无未授权 telnet/ftp、管理口不对全网、默认拒绝且放行有理由。

7. 审计/时间：`systemctl is-active auditd; auditctl -l; ausearch -m USER_LOGIN -i | tail -5; timedatectl`；判据：active、规则覆盖敏感文件/特权命令、日志有新增、时间一致。

8. 结论按权重给合规/部分合规/不合规；高风险优先：空口令、UID 0、root 远程登录、关键文件可写、审计关闭、防火墙失效。麒麟专项：`security-switch --get` 看 KySEC、`getstatus` 看执行控制与文件保护。

9. 允许整改才动手：备份 `$BACKUP_DIR`、一次改一项；口令改 `/etc/login.defs`、`pwquality.conf` 与 PAM；SSH 设 `PermitRootLogin no`、`PasswordAuthentication no`、`PermitEmptyPasswords no`；防火墙仅放行 SSH/业务端口；改 sshd 先 `sshd -t` 再 reload；复验出 Before/After 表并确认管理通道/业务端口未断，例外项单列补偿。

## 4. 复用边界（相似题怎么套）
- 复用子链：系统指纹→账号/口令→SSH→SUID/权限→服务/端口/防火墙→审计/时间→复验。
- 按本题重读：基线等级与分值、整改范围、业务端口、SSH unit/配置片段、工具子命令、PAM 版本。
- 变体：提权题别只交加固建议漏 shell/flag；systemd 持久化题查异常 unit；容器内分宿主与命名空间；Debian/Ubuntu 不套 security-reinforce。

## 5. 常见坑
- 改 PAM/sshd 前先读帮助、备份、开备用会话，只读题不写入；改 passwd/shadow/PAM 后 sudo 可能失效，保留原终端另开会话验证。
- 只读 `sshd_config` 会被 `sshd_config.d`、Match 块或默认值误导，须看 `sshd -T`；`-t` 只校验语法不防锁死。
- 注释行不是生效配置；`PermitRootLogin prohibit-password` 与 `no` 风险不同；UID 0 不只 root；空口令看 `/etc/shadow`。
- `find /` 加 `-xdev`；区分 `/tmp` 1777 与世界可写；KySEC/安全中心≠SELinux，`getenforce` 无输出≠开关状态。
- 审计规则存在≠有日志：查日志增长、`journalctl` 与时间同步，不为“干净”清空日志；时间统一时区。

## 6. 检索关键词（本仓库）
- `search_skill("信创 Linux 安全基线 麒麟 openEuler 加固")`、`search_skill("KySEC security-reinforce")`
- `search_knowledge("麒麟加固 账号 SSH 审计")`、`search_knowledge("openEuler 加固 PAM firewalld")`
