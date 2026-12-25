---
id: xc-db-advanced
title: 国产数据库进阶（神通 / 南大通用 / 瀚高 / 达梦 UDF 与提权）
kind: xinchuang
triggers: 国产数据库、神通、Oscar、南大通用、GBase、8a、8s、瀚高、HighGo、达梦、DM8、disql、UTL_FILE、UDF、提权、数据库加固、数据库核查
---
# 题型卡 · 国产数据库进阶（神通 / 南大通用 / 瀚高 / 达梦 UDF 与提权）

## 1. 识别信号

- 题面出现：神通（Oscar/`isql`）、南大通用 GBase（8a 用 `gccli`/`mysql`，8s 用 `dbaccess`/`onstat`）、瀚高 HighGo（`psql`）、达梦 DM（`disql`、`V$DM_INI`、`UTL_FILE`）。
- 典型问法：数据库加固核查、普通账号提权到管理员/执行命令、UDF 或系统包利用、默认口令/权限过大/审计未开。
- 库系：达梦/神通 Oracle 风格，瀚高 PG 系，GBase 8a MySQL 系，8s Informix 系。

## 2. 先读源码/题面，取本题参数

- 从题面/连接串/配置文件读：库类型与版本、地址端口、管理员与普通账号、目标库/目录、允许的操作；配置文件如达梦 `dm.ini`、瀚高 `postgresql.conf`/`pg_hba.conf`。
- 默认端口、口令不猜，以本题文档/题面为准；只读核查不改数据。
- 客户端：`disql`（达梦）、`ksql`/`gsql`/`psql`（PG 系）、`mysql`/`gccli`（GBase 8a）、`dbaccess`（GBase 8s）、`isql`（神通）；驱动：`dmPython`、`psycopg2`、`pymysql`。
- 口令含 `@`、`/` 等特殊字符要转义或交互输入；输出落盘留证。

## 3. 解题链条（可复用）

1. 指纹：`ss -lntp`；`ps -ef | grep -iE 'dmserver|postgres|gbase|oscar|highgo'`；SQL 端 `SELECT version();`（达梦 `SELECT * FROM V$VERSION;`）。
2. 通用核查（记录值与证据）：版本补丁；账号与默认口令；角色权限（`DBA_ROLE_PRIVS`、`DBA_SYS_PRIVS`、`\du`、`SHOW GRANTS;`）；`PUBLIC`/schema 默认权限；监听与远程访问（`pg_hba.conf` 的 `trust` 改口令/证书）；口令策略；审计开关；日志与备份权限；传输加密（SSL/TLCP/国密）。
3. 分库核查：
   - 达梦：`SELECT * FROM V$DM_INI WHERE PARA_NAME IN ('PWD_POLICY','ENABLE_MAC','ENABLE_AUDIT');`；三权分立 `SYSDBA`/`SYSSSO`/`SYSAUDITOR` 是否分设；审计 `SP_SET_ENABLE_AUDIT(1)`（详见知识库）；改参数 `SP_SET_PARA_VALUE(<scope>,'<参数>',<值>)` 先记原值。
   - 瀚高：`psql -h <host> -p <port> -U <user> -d <db>`；`SHOW listen_addresses; SHOW password_encryption;`；`pg_hba.conf` 中 `host all all 0.0.0.0/0 trust` 属高危，改 `scram-sha-256`；`REVOKE CREATE ON SCHEMA public FROM PUBLIC;`。
   - GBase 8a：`mysql/gccli -h <host> -P <port> -u <user> -p`；`SELECT user(); SHOW GRANTS; SHOW VARIABLES LIKE 'secure_file_priv'; SHOW VARIABLES LIKE 'plugin_dir';`；MPP 集群用 `gcadmin` 看节点状态。
   - GBase 8s：`dbaccess <db> -` 执行 SQL，`onstat -` 看实例；系统库 `sysmaster`。
   - 神通：`isql` 或图形客户端连接，系统视图多与 Oracle 同名（`DBA_USERS` 等）。
4. UDF/提权（先判权限再动手）：
   - 判据：是否 DBA/superuser（达梦 `DBA_ROLE_PRIVS`；瀚高 `pg_user.usesuper`；MySQL 系 `SHOW GRANTS;` 含 `ALL`/`FILE`/`SUPER`）；能否建函数、用 `UTL_FILE`/`COPY ... PROGRAM`；插件/安装目录是否可写。
   - 瀚高/PG 系：superuser 可 `COPY (SELECT '') TO PROGRAM '<cmd>';`、`pg_read_file('<path>')`、`pg_ls_dir('<dir>')`；C 函数 `CREATE FUNCTION f RETURNS int AS '<abs>/lib.so','sym' LANGUAGE C STRICT;`（`nm -D` 核符号）。
   - MySQL 系（GBase 8a）：`FILE` 权限可 `INTO OUTFILE` 写文件；root 可把 `.so` 放 `plugin_dir` 后 `CREATE FUNCTION f RETURNS STRING SONAME 'udf.so'; SELECT f('<cmd>');`（需写 `mysql.func`）。
   - 达梦：有 DBA 且版本支持时按手册语法注册 Java/外部函数执行命令或读写文件；低权限看 `DBA_ROLE_PRIVS`/`DBA_SYS_PRIVS` 有无可借权角色与 `UTL_FILE` 权限。
   - 整改：删测试函数/账号，回收权限，改口令，开审计，补补丁，记回滚语句。

## 4. 复用边界（相似题怎么套）

- 看客户端与视图判库系，套第 3 步对应分支；不要把 PG 语法套到达梦/GBase。
- 问「加固核查」→ 第 3.2 清单给命令与判据；问「提权」→ 第 3.4 按判据选路径；问「UDF」→ 先答权限前提再给加载步骤。
- 题给账号就用它；没给就从源码/题面/配置文件读；默认口令/端口以题面为准。

## 5. 常见坑（真实踩过）

- 不同库语法/视图不通用：`\du`、`pg_read_file` 在达梦不存在；`V$DM_INI` 在 PG 不存在；GBase 8s 不是 MySQL 语法。
- `disql` 连接串里口令含特殊字符要正确加引号；达梦对象大小写敏感、需带 schema 前缀。
- 改参数/授权前先记原值，写操作前确认不是比赛数据。
- UDF 的 `.so` 必须与数据库主机架构、版本一致，`nm -D` 确认导出符号；`plugin_dir` 不可写或 `secure_file_priv` 限制时换思路。
- GBase 8a 是 MPP 集群，确认执行节点与客户端差异；`gccli`/`mysql` 行为可能不同。
- 别暴力破解生产库；测完清理测试对象并留证。

## 6. 检索关键词

`search_knowledge("达梦 DM8 PWD_POLICY 三权分立 UTL_FILE 提权 瀚高 HighGo GBase 神通 国产数据库")`；`search_skill("国产数据库 加固 提权")`；playbook：`xinchuang/08-domestic-database.md`；旧卡：xc-02、xc-03。
