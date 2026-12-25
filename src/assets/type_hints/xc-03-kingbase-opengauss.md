---
id: xc-kingbase-opengauss
title: 金仓 KingbaseES / openGauss 安全检查
kind: xinchuang
triggers: 金仓、KingbaseES、KES、ksql、54321、system 账号、sys_hba.conf、kingbase.conf、sys_audit、sys_stat_activity、openGauss、gsql、gs_ctl、omm、audit_enabled、failed_login_attempts、pg_hba.conf、pg_roles
---
# 题型卡 · 金仓 KingbaseES / openGauss 安全检查

## 1. 识别信号
- 金仓线索：KingbaseES/KES、ksql、system 管理员、54321 端口、sys_hba.conf、kingbase.conf、sys_audit、sys_stat_activity，进程 kingbase。
- openGauss 线索：gsql、gs_ctl、omm 部署用户、audit_enabled、failed_login_attempts、pg_hba.conf，进程 gaussdb。
- 邻类：达梦 disql/V$DM_INI/5236/DBA_USERS 勿混用；MySQL 走 mysql 协议；普通 PostgreSQL 同源但端口、默认账号、审计组件、视图名可能不同。

## 2. 先读源码/题面，取本题参数
- 产品/版本/端口/库：题面、version()、进程名、安装目录与 kingbase.conf/postgresql.conf 的 port、listen_addresses、ss 监听；54321/5432/15432 仅线索。
- 账号口令：题面凭据，区分管理员、审计员与业务账号，不猜默认口令。
- 数据目录/配置：SHOW data_directory、启动参数、find 定位 kingbase.conf、sys_hba.conf 或 pg_*；确认 HBA 生效路径。
- 核查项/授权/验收：题面清单定只读或整改、能否重启；取合法网段、应用名、时间窗、审计目录、failed_login_attempts 等锁定参数、ssl_* 与证书权限、输出格式。

## 3. 解题链条（可复用）
1. 定位/取证：ps -ef | grep -Ei 'kingbase|gaussdb'、ss -lntp 同筛；find / -name kingbase.conf -o -name sys_hba.conf -o -name pg_hba.conf 2>/dev/null；记属主、数据目录与监听。
    存配置副本/哈希与 version() 输出；只读题不改配置、HBA 或数据目录。
2. 连接/基础：金仓 ksql -h "$TARGET" -p "$PORT" -U "$DB_USER" -d "$DB_NAME"，openGauss 换 gsql；口令交互输入；
    SELECT version(); SHOW listen_addresses; SHOW port; SHOW data_directory;
3. 认证/监听：金仓读 kingbase.conf+sys_hba.conf，openGauss 读 pg_*.conf+pg_hba.conf；grep -vE '^\s*(#|$)' "$HBA_FILE" 查 trust、0.0.0.0/0、md5、缺 hostssl。
4. 账号/角色：金仓管理员通常 system，查口令强度、来源、是否共用；openGauss 从题面读。
    SELECT rolname,rolsuper,rolcanlogin FROM sys_roles WHERE rolcanlogin;（openGauss 用 pg_roles）并看普通账号是否被授超管、建角色、文件/外部程序权限。
5. 异常连接：sys_stat_activity/pg_stat_activity 看 pid、usename、client_addr、application_name、state、query，按来源/用户聚合；对照合法网段、HBA、认证日志识别陌生来源与管理员远程。
6. 审计：金仓从 sys_settings/SHOW ALL 筛 audit、sys_audit；openGauss 查 SHOW audit_enabled; 与 pg_settings 中 audit 项；
    查 data_directory 审计目录（如 pg_audit/）的日志增长、权限、轮转，登录一次验证新增记录；on≠有证据。
7. 锁定：查 failed_login_attempts 等参数与认证日志、用户状态、题面阈值，记来源 IP、账号、次数；解锁按版本手册。
8. SSL：SHOW ssl; SHOW ssl_cert_file; SHOW ssl_key_file; SHOW password_encryption; 金仓 sys_stat_ssl、openGauss pg_stat_ssl 看连接加密；
    达标 ssl=on、私钥权限最小、HBA 用 hostssl、优先 scram-sha-256。
9. 收敛/整改（题目要求时）：异常会话留快照后金仓 SELECT sys_terminate_backend(pid); openGauss SELECT pg_terminate_backend(pid); 再备份→改强口令（金仓 ALTER USER system WITH PASSWORD '<强口令>';，语法以版本为准）→限 listen_addresses/端口→ssl=on+hostssl→删 trust/过宽规则；
    按需开审计→重载或重启；保留会话防失联，改后重查 ssl、HBA、活动连接与审计新记录。

## 4. 复用边界（相似题怎么套）
- 可复用：进程/端口/配置定位→只读证据→角色/HBA/监听→活动连接→审计/SSL→整改复验。
- 按本题重读：金仓或 openGauss、端口、数据目录、视图前缀、审计参数、锁定阈值、合法来源、SSL 文件/权限、能否重启。
- 变体：达梦用 disql/V$DM_INI/DBA_USERS；MySQL 按自身语法；纯注入/提权别把基线清单当答案；同机多库按进程/端口/版本定实例。

## 5. 常见坑
- sys_* 与 pg_* 视图/文件名不通用，报错先查配置/进程参数；关系不存在≠没风险。
- 默认端口只是线索；HBA 按顺序匹配，前面宽泛 trust 会让后面规则失效；只 grep 到 hostssl 不代表已强制 SSL。
- listen_addresses=*≠认证可绕过；ssl=on 但证书缺失/私钥权限错会启动/重载失败；静态参数改后未重启不生效。
- 审计 on 但策略未覆盖、日志无新增或写满仍不达标；system 存在≠默认口令可用；踢会话只断当前连接。
- 只读题不执行改口令/踢会话/重启；报告不写明文口令，不伪造输出。

## 6. 检索关键词（本仓库）
- search_skill("金仓 KingbaseES openGauss 数据库安全检查")、search_knowledge("金仓 审计 SSL sys_hba.conf openGauss audit_enabled")
- 知识台搜「金仓 KES system 账号 54321」「openGauss 审计日志 pg_audit」；playbook xinchuang/08-domestic-database.md
