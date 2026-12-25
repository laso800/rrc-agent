---
id: xc-os-advanced
title: 国产 OS 加固进阶（kysec / 安全中心 / auditd / PAM / sudo）
kind: xinchuang
triggers: kysec、kysec_set、security-reinforce、security-switch、安全中心、secscanner、auditd、auditctl、PAM、pam_faillock、sudoers、国产操作系统加固
---
# 题型卡 · 国产 OS 加固进阶（kysec / 安全中心 / auditd / PAM / sudo）

## 1. 识别信号

- 出现麒麟 kysec / kysec_set / security-switch / security-reinforce / 安全中心，或要求核查整改 PAM、sudo、auditd。
- 动词是「加固 / 核查 / 整改 / 基线」：产出应为「检查命令 → 判据 → 加固命令 → 复验证据」。
- openEuler/UOS 同类工具为 secscanner、secaide、sechkrootkit、SELinux；先确认发行版再选工具。

## 2. 先读源码/题面，取本题参数

- 发行版：`cat /etc/os-release; cat /etc/kylin-release 2>/dev/null; uname -a`。
- 工具用法：`security-reinforce --help; security-switch --help; secscanner --help`；子命令、项编号、check/fix/restore 参数以本机 `--help` 与题目文档为准。
- 从题面取基线项、期望值、报告格式，列成「项 → 文件/命令 → 期望值」表。
- 先备份并留保底会话：`cp -a /etc/pam.d /root/bak_pam; cp -a /etc/sudoers /root/bak_sudoers; cp -a /etc/security /root/bak_security`。

## 3. 解题链条（可复用）

1. 资产：`id; cat /etc/os-release; ps -ef | grep -Ei 'kysec|auditd|secscanner' | grep -v grep; systemctl is-active auditd`。
2. KySEC/安全中心：`getstatus`、`kysec_get`、`security-switch --get` 记录执行控制、文件保护、模块防卸载、进程防杀状态（以 `--help` 为准）；`security-reinforce check` 看差距，再按题面范围 `fix`/`setstatus`/`kysec_set`，逐项改、逐项复验；服务器以命令行工具为准。
3. openEuler：`secscanner check basic|euler|level3` 按题面选档，`fix`/`restore` 先确认范围；`systemctl status secaide sechkrootkit`；配置 `/etc/secScanner/secscanner.cfg`。
4. auditd：查 `auditctl -s; auditctl -l`；临时加 `auditctl -w /etc/passwd -p wa -k passwd_watch`（shadow、sudoers 同理）；持久化写入 `/etc/audit/rules.d/<name>.rules` 后 `augenrules --load` 再 `auditctl -l` 复核；回放 `ausearch -i -k passwd_watch`、`aureport -au -i`、`aureport -x`。
5. PAM：`grep -REv '^\s*#|^\s*$' /etc/security/pwquality.conf /etc/security/pwquality.conf.d/` 看口令复杂度；`grep -nE 'pam_faillock|pam_tally2' /etc/pam.d/system-auth /etc/pam.d/password-auth`，须 auth 段有 preauth/authfail、account 段有对应行；`faillock --user <user>` 查看、`--reset` 解锁（老版本用 pam_tally2）。测试账号验证，不拿 root 试锁。
6. sudo：`visudo -c; sudo -V | head; sudo -l; grep -REv '^\s*(#|$)' /etc/sudoers /etc/sudoers.d`；判据：NOPASSWD/ALL、sudoers.d 可写、`!use_pty`、`!env_reset`、危险 env_keep、`timestamp_timeout=-1`、无 logfile。加固写入 `/etc/sudoers.d/` 并经 `visudo -f` 校验：`Defaults use_pty`、`Defaults env_reset`、`Defaults secure_path="..."`、`Defaults timestamp_timeout=5`、`Defaults logfile="/var/log/sudo.log"`；只授权必需命令。
7. 输出 Before/After 表 + 命令回显或配置片段；不动无关业务。

## 4. 复用边界（相似题怎么套）

- 只问 auditd → 走第 4 步，`-k` 关键字 + `ausearch` 回放。
- 只问口令/账号策略 → pwquality、faillock/pam_tally2，再补 `/etc/login.defs`、`useradd -D`。
- 麒麟题走 kysec/security-reinforce；openEuler/UOS 走 secscanner/SELinux/auditd，不互抄。
- 要「加固脚本」→ 把第 2–6 步写成带检测、备份、失败回滚的 shell。

## 5. 常见坑（真实踩过）

- `getenforce` 无输出 ≠ KySEC 没开；麒麟看 getstatus/kysec_get，勿用 SELinux 结论代替。
- PAM 只加 auth 不加 account，faillock 可能不生效；先确认发行版默认用 faillock 还是 pam_tally2。
- 直接 `security-reinforce fix`/`secscanner fix` 会批量改 sshd/PAM/SELinux；先 `--help`、先备份、先 check，再最小改。
- `auditctl -w` 重启即丢；rules.d 不 `augenrules --load` 不立即生效；`-p w` 漏掉 `a` 会漏属性变更。
- `sudo -l` 有 NOPASSWD 不等于漏洞，看是否越权命令；sudoers 必须 visudo 校验。
- 加固可能踢掉 SSH 会话：`sshd -T` 看主配置与 sshd_config.d 叠加后的最终值，保留当前会话验证。

## 6. 检索关键词

`search_knowledge("kysec security-reinforce auditd pam_faillock sudoers 加固")`；`search_skill("国产 OS 加固 基线")`；playbook：`xinchuang/05-linux-log-forensics.md`、`xinchuang/10-linux-privesc-container.md`。
