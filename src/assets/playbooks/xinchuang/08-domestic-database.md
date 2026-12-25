# 国产数据库安全检查（达梦/金仓/openGauss/OceanBase/TiDB）

## 适用特征

- 题目给国产数据库（达梦 DM8、人大金仓 KingbaseES、openGauss、OceanBase、TiDB）。
- 要求：弱口令、权限、SQL 注入、UDF/系统包、备份、通信加密。
- 端口/账号以题目环境和官方文档为准，不要凭记忆猜。

## 前置检查

1. 确认产品/版本/端口。
2. 用题目给账号；没有不要暴力破解。
3. 备份/只读检查；写操作前确认。
4. 记录证据（版本、账号、权限、配置）。

## 常见产品/端口（以官方为准）

| 产品 | 常见端口 | 备注 |
|---|---|---|
| 达梦 DM8 | 5236 | SYSDBA/SYSSSO/SYSAUDITOR |
| 金仓 KingbaseES | 54321 | 默认账号以安装为准 |
| openGauss | 5432/15432 | 默认账号以安装为准 |
| OceanBase | 2881/2883 | 租户/集群 |
| TiDB | 4000/10080 | MySQL 协议 |

## 通用检查

```sql
SELECT version();
SELECT current_user;
-- 账号/权限（按产品视图调整）
SELECT * FROM DBA_USERS;
SELECT * FROM DBA_ROLE_PRIVS;
-- 数据库/表
SELECT * FROM DBA_TABLES;
```

- 弱口令/默认口令。
- 远程访问/监听地址。
- public 权限、文件读写、UDF、系统包（达梦 `UTL_FILE`）。
- 备份/导出/日志文件权限。
- 通信加密/SSL。

## 达梦专用

```sql
SELECT * FROM V$VERSION;
SELECT * FROM V$DM_INI WHERE PARA_NAME='PWD_POLICY';
SELECT USERNAME, ACCOUNT_STATUS FROM DBA_USERS;
```

- 三权分立：SYSDBA/SYSSSO/SYSAUDITOR。
- `UTL_FILE` 权限（历史命令执行风险）。
- 端口 5236、备份文件、dm.ini。

## 金仓/openGauss

- PostgreSQL 兼容：`psql`/`psycopg2` 可连（按驱动/版本）。
- 检查：弱口令、远程访问、public schema 权限、扩展/函数、备份文件。
- openGauss 默认端口/账号以官方文档为准。

## Python 连接

```python
import pymysql
# MySQL/TiDB/OceanBase MySQL 模式
conn = pymysql.connect(host="target", port=4000, user="root", password="***", database="test")
cur = conn.cursor()
cur.execute("SELECT version()")
print(cur.fetchone())
```

- 达梦用 `dmPython`（需 DM 客户端库）；金仓/openGauss 用 `psycopg2`。

## 判据/分支

| 现象 | 下一步 |
|---|---|
| 默认/弱口令 | 登录查权限/数据 |
| public 权限过大 | 提权/读写文件 |
| UDF/系统包可写 | 命令执行/文件读写 |
| 备份文件泄露 | 下载/还原/找 flag |
| 通信未加密 | 抓包/中间人（授权） |

## 常见坑

- 端口/账号因产品/版本不同；不要猜。
- 驱动/协议不同；MySQL 协议不等于所有国产库。
- 写操作可能破坏比赛数据；默认只读。
- 不要暴力破解生产库。

## 参考

- `reference/XinChuang/pages/Dameng-*.html`
- `src/assets/knowledge/raw/xinchuang/索引-达梦安全检查.md`
- `src/assets/skills/xinchuang/SKILL.md`
