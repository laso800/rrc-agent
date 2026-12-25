# openGauss 账号锁定与登录失败策略

适用：信创安全场景「openGauss 账号多次失败被锁」「登录失败处理」「锁定/解锁」。

## 一、锁定策略参数
| 参数 | 默认 | 说明 |
|---|---|---|
| `failed_login_attempts` | 10 | 连续登录失败多少次后锁定账户 |
| `password_lock_time` | 1 | 锁定时长，单位：天 |
| `password_effect_time` / `password_min_length` 等 | — | 口令有效期/复杂度（安全策略） |

- **两者都为正数才生效**；任一为 0 则关闭锁定限制。主备节点上用户锁定状态**独立**（只在执行 `ALTER USER` 的节点生效）。
- 查询：`SHOW failed_login_attempts; SHOW password_lock_time;`；`SELECT name,setting FROM pg_settings WHERE name IN ('failed_login_attempts','password_lock_time');`

## 二、配置方法（gs_guc）
```bash
# 实例级（-D 指定数据目录示例）
gs_guc reload -D /gaussdb/data/dbnode -c "failed_login_attempts=10"
gs_guc reload -N all -I all -c "password_lock_time=1"
```
- 锁定后：用管理员执行 `ALTER USER joe ACCOUNT LOCK;` 手动锁定；解锁 `ALTER USER joe ACCOUNT UNLOCK;`；也可等待 `password_lock_time` 到期自动解锁。

## 三、排查步骤（账号被锁）
1. `SHOW failed_login_attempts;`、`SHOW password_lock_time;` 看是否启用与阈值。
2. 查审计/运行日志找失败来源：`pg_query_audit(...)` 中登录失败事件、`$GAUSSLOG/pg_log/` 中 `password authentication failed` / `account ... locked` 字样；`grep -Ei 'failed|locked' $GAUSSLOG/pg_log/*.log | tail -50`。
3. 查来源 IP：`ss -tnp | grep 5432`、`/var/log/secure`，区分业务口令过期/密码错误与暴力破解。
4. 若确认被锁：`ALTER USER <user> ACCOUNT UNLOCK;`；如口令泄露立即 `ALTER USER <user> PASSWORD '<新口令>';`。
5. 加固：不符基线时用 `gs_guc reload` 设置 `failed_login_attempts=5~10`、`password_lock_time=1`；定期清理无用账号；限制 `pg_hba.conf` 来源网段（`hostssl ... scram-sha-256`）。

## 四、答题要点
锁定参数 = `failed_login_attempts`（默认 10）+ `password_lock_time`（默认 1 天），0 关闭；`gs_guc reload -D ... -c` 修改；`ALTER USER ... ACCOUNT LOCK/UNLOCK`；主备锁定状态独立；升级验证：错误口令达到阈值→再次登录被拒→解锁/等到期恢复。
