---
id: xc-dameng
title: 达梦 DM8 数据库安全检查
kind: xinchuang
triggers: 达梦、DM8、disql、5236、SYSDBA、SYSSSO、SYSAUDITOR、dm.ini、V$DM_INI、PWD_POLICY、UTL_FILE、三权分立、审计开启、账号锁定、ENABLE_ENCRYPT、COMM_ENCRYPT_NAME
---
# 题型卡 · 达梦 DM8 数据库安全检查

## 1. 识别信号
- 线索：达梦 DM8、disql、dmserver、默认端口 5236、SYSDBA/SYSSSO/SYSAUDITOR、dm.ini、V$DM_INI、DBA_USERS。
- 任务：默认/弱口令、账号状态、口令策略、三权分立、登录失败锁定、UTL_FILE、审计与日志、备份/日志权限、通信加密/端口、版本补丁。
- 邻类：金仓/openGauss 用 ksql/gsql 与 sys_/pg_ 视图、54321/5432/15432，勿套达梦表；MySQL 走 mysql 协议；TongWeb 归 Web 中间件题。
- 三链分开：账号锁=用户级 LIMIT 资源限制；审计没开=审计开关与权限；加密=ENABLE_ENCRYPT/COMM_ENCRYPT_NAME。

## 2. 先读源码/题面，取本题参数
- 地址/端口/实例：读题面连接信息与 dm.ini 的 PORT_NUM、INSTANCE_NAME；默认 5236 仅线索。
- 账号口令/授权：读题面凭据，区分 SYSDBA、SYSSSO、SYSAUDITOR 与业务用户；只读题交核查证据，整改题先备份记原值。
- 检查项/验收：读题面清单、评分项、附件，定口令/锁定/审计/UTL_FILE/加密或综合；按题面出 Before/After、SQL、证据或报告。
- 原值/版本：查 V$DM_INI、V$PARAMETER 与 dm.ini 原文并记来源；V$VERSION 定补丁范围。
- 专项：审计看 AUD_PATH、SYSAUDITOR.SYSAUDIT；锁定看用户资源限制与 DBA_USERS；加密看 ENABLE_ENCRYPT、V$CIPHERS 与证书。

## 3. 解题链条（可复用）
1. 定位实例：ps -ef | grep '[d]mserver'、ss -lntp | grep dmserver，find / -name dm.ini 2>/dev/null；记实例名、数据目录、属主与端口。
2. 只读取证：存 dm.ini 副本、sha256sum、监听与版本输出，不改参数。
3. 连接：disql "$DB_USER/$DB_PASS@$TARGET:$PORT"；口令交互输入不落日志；连不上先查监听、服务、防火墙与客户端版本。
4. 版本与基础面：SELECT * FROM V$VERSION; V$PARAMETER 查 PORT_NUM、PWD_POLICY、ENABLE_ENCRYPT、COMM_ENCRYPT_NAME、AUD_PATH；对照索引-信创CVE.md 定升级范围。
5. 账号/角色/三权分立：SELECT USERNAME,ACCOUNT_STATUS FROM DBA_USERS; 查 DBA_ROLE_PRIVS/DBA_SYS_PRIVS 核对 SYSSSO/SYSAUDITOR 分设、默认账号弱口令、SYSDBA 是否滥用。
6. 口令策略：PWD_POLICY 位掩码默认 15（31 另含策略 5），按版本手册解释，不唯 15/31；PWD_MIN_LEN 默认 8 按基线核对。
7. 失败锁定：用户级 LIMIT 资源限制（非 dm.ini 全局开关）；查用户资源限制/账号状态，整改如 ALTER USER "<USER>" LIMIT FAILED_LOGIN_ATTEMPTS 5, PASSWORD_LOCK_TIME 30;，解锁依版本。
8. UTL_FILE：查版本系统权限/对象视图核对执行权与 PUBLIC 调用权、可触达文件系统；只做无害检查/题面允许读取，不写系统文件。
9. 审计与日志：查 ENABLE_AUDIT 运行时值（V$DM_INI 可能查不到，多由过程设置不在 dm.ini）；查 SYSAUDITOR.SYSAUDIT 与 AUD_PATH（默认 SYSTEM_PATH/audit/）的 AUDIT_GUID_*.log 及新增。
10. 开审计（仅题面要求时）：具 AUDIT DATABASE 权限账号执行 SP_SET_ENABLE_AUDIT(1);（0 关/1 普通/2 实时）；核 AUDIT_SPACE_LIMIT（0 不限、静态需重启）与 AUDIT_KEEP_DAYS；改后登录确认新日志。
11. 通信加密：查 ENABLE_ENCRYPT、COMM_ENCRYPT_NAME、V$CIPHERS；整改按版本用 SP_SET_PARA_VALUE(2,'ENABLE_ENCRYPT',1) 与 SP_SET_PARA_STRING_VALUE(2,'COMM_ENCRYPT_NAME','<算法>')。
    静态参数改后需重启（先记原值/回滚方案），查 V$PARAMETER 复测连接，证书/密钥权限最小化。
12. 输出矩阵：项—原值—证据—风险—整改—复验，覆盖账号/口令/三权/锁定/UTL_FILE/审计/加密/版本与备份日志权限。

## 4. 复用边界（相似题怎么套）
- 可复用：实例定位→只读取证→disql→DBA_USERS/V$DM_INI→审计/加密/权限核查→Before/After 复验。
- 按本题重读：端口/实例、账号口令、版本、参数原值、审计级别/锁定阈值、是否允许重启改配置。
- 变体：金仓/openGauss 换 ksql/gsql 与 sys_/pg_ 视图；纯注入要取数据/提权，别只交基线报告；攻击证明题先指纹版本再选漏洞链。

## 5. 常见坑
- 默认端口 5236、参数名随版本有差异，不是证据，须从题面/实例确认。
- ENABLE_AUDIT 不在 dm.ini 不代表未开审计，查运行时状态、审计员配置与实际审计文件。
- 账号锁定是用户 LIMIT 资源限制，非 PWD_POLICY 或 dm.ini 全局开关；解锁语法依版本；PWD_POLICY 口径易混，不唯 15/31。
- UTL_FILE 不写敏感路径；口令含 @/引号时 disql 连接串易错，报告不打印明文口令。
- 只读核查不执行 SP_SET_*、ALTER USER、重启；SYSDBA 能查全库不等于权限合规，三权分立需分验三类角色。

## 6. 检索关键词（本仓库）
- search_skill("达梦 DM8 disql 数据库安全检查")、search_knowledge("达梦 审计开启 ENABLE_AUDIT 账号锁定")
- 知识台搜「达梦 DM8 默认端口 5236」；playbook xinchuang/02-dameng-tongweb-check.md
