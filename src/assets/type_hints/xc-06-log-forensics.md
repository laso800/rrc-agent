---
id: xc-log-forensics
title: Linux 日志与时间线取证
kind: xinchuang
triggers: Linux 日志、时间线、auth.log、secure、auditd、ausearch、aureport、journalctl、wtmp、btmp、last、lastb、bash_history、文件时间戳、mtime、ctime、入侵时间线、日志取证
---
# 题型卡 · Linux 日志与时间线取证

## 1. 识别信号
- 线索：Linux 镜像/日志、/var/log/secure、auth.log、audit/audit.log、journalctl、wtmp/btmp/lastlog、.bash_history，要求还原何时、谁、从哪、做了什么。
- 常见问题：最早失陷时间、攻击者 IP、新建账号、执行命令、落地文件、持久化、外联、日志是否被清理；答案常要时间线表与证据行。
- 邻类：Windows 应急看 .evtx/Event ID/Hayabusa（xc-windows-ir）；纯 Web 只找单点注入；纯内存/PCAP 以内存或流量为主；基线加固只查配置不还原事件。
- 镜像先确认挂载点 $ROOT 与只读，路径都在 $ROOT 下读，不跑镜像内程序、不对宿主机直接 last/systemctl；
  日志不全或被清时用文件时间、历史、wtmp/btmp、应用/审计残留交叉互证，标明“推断/缺失”。

## 2. 先读源码/题面，取本题参数
- 证据来源/时区/时间窗：题面附件、镜像或主机只读方式；起止时间与时区用 date -u/文件字段核对；日志目录 /var/log、/var/log/audit、journal、用户目录。
- 关注对象/格式：题面给定或证据识别的账号、主机、应用、IP/文件/命令片段作检索起点；auditctl -l/镜像 audit 配置与首段字段；应用日志位置与时间格式。
- 取值占位：START、END、ROOT、OUT、TZ 全部来自题面/环境，不写死。

## 3. 解题链条（可复用）
1. 固定证据：记采集时间、sha256sum 原始镜像/日志、分析机时区；挂载或复制为只读，先列目录/大小/时间再 grep。
2. 统一时间：START/END/ROOT/OUT/TZ 取自题面/环境；用 TZ=UTC 或题面时区归一，记录每个来源时区，比较前先换算。
3. 盘点日志与轮转：find "$ROOT/var/log" -maxdepth 3 -type f -printf '%TY-%Tm-%Td %TH:%TM %s %p\n' | sort；同时看 audit、journal、wtmp/btmp/lastlog、web 日志、~/.bash_history；.gz 用 zgrep。
4. 认证登录：grep -Ei 'Accepted|Failed|Invalid user|sudo:|su:' "$ROOT/var/log/secure" "$ROOT/var/log/auth.log" | tail -150；
    last -Fai -f "$ROOT/var/log/wtmp" | head -60；
    lastb -Fai -f "$ROOT/var/log/btmp" | head -60；活机 journalctl --since "$START" -u ssh -u sshd --no-pager。
5. 审计交叉验证：auditctl -s; auditctl -l；ausearch -i -ts "$START" -te "$END" -m USER_LOGIN,USER_AUTH,EXECVE | head -200；
    aureport -au -i | head -80；ausearch -i -k "$AUDIT_KEY" | head -120；镜像读 $ROOT/var/log/audit/audit.log 与规则；
    看 USER_LOGIN/USER_AUTH 账号来源结果、EXECVE 参数、SYSCALL pid/uid/时间；核时间窗内记录是否轮转截断。
6. 文件落地：find "$ROOT" -xdev -newermt "$START" ! -newermt "$END" -printf '%TY-%Tm-%Td %TH:%TM:%TS %u %m %p\n' | sort | head -200；对命中文件 stat -c '%n mtime=%y ctime=%z'、sha256sum、file；重点 /tmp、/var/tmp、/home、/root、/var/www；mtime 可被 touch 改，ctime 随元数据变，矛盾标出。
7. 持久化核查：活机 ps -eo pid,ppid,user,lstart,cmd --forest、ss -lntup；
    离线查 /etc/crontab、/etc/cron.*、/var/spool/cron、systemd unit/timers、~/.bashrc、authorized_keys、/etc/ld.so.preload、/etc/rc.local，异常项上时间线。
9. 构建时间线：每条为 时间(统一时区)|来源|主机/用户|源 IP/账号|动作/命令|对象|结果|证据位置，按时间排序；
    顺序：初始入口（扫描/爆破/Web）→提权（UID 0、sudo/su、密钥、SUID）→执行落地（EXECVE、history、新文件）→持久化/横向→外带/清理。
10. 反取证检查：~/.bash_history 是否截断/缺尾/符号链接，shell 启动文件是否改 HISTSIZE/重定向历史，journalctl --verify，日志是否断档、轮转缺失、wtmp/btmp 与 auth 矛盾。
11. 报告：最早可信失陷时间、攻击者来源、关键命令、落地文件哈希、持久化点、外联 IOC、证据链与不确定性；每条结论至少两个独立来源或标注单一来源。

## 4. 复用边界（相似题怎么套）
- 按本题重读：时间窗/时区、镜像挂载前缀、日志路径/服务名、应用日志格式、审计规则/字段、可用用户/HOME、初始 IOC、要回答的问题。
- 变体：Windows 用 EVTX/Hayabusa；纯流量以 PCAP 为主、日志旁证；纯加固不编入侵时间线；容器日志在容器层/宿主机 journal/挂载卷；只有单个日志时只做该日志内时间线。

## 5. 常见坑
- 改原始证据或对镜像内系统直接执行 last/systemctl/journalctl，把宿主机日志当镜像日志；离线只读 $ROOT。
- last 读 wtmp 不读 auth.log；btmp 权限不足无输出≠没有失败登录；只信 mtime（可被 touch 伪造），ctime/atime 也非绝对可靠。
- 日志行可被换行注入、UA 可伪造，不 eval 日志内容；不凭一条 Accepted 定失陷；报告推测与事实分开。

## 6. 检索关键词（本仓库）
- search_skill("Linux 日志取证 时间线 auth.log auditd ausearch journalctl")、search_knowledge("Linux 日志取证 auditd journald auth.log 时间线")
- 知识台搜「Linux 日志时间线」「auditd ausearch aureport」；
    playbook xinchuang/05-linux-log-forensics.md、07-windows-hayabusa-ir.md
