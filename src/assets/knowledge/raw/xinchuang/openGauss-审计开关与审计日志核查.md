# openGauss 审计开关与审计日志核查（疑似关闭排查）

适用：信创安全场景「openGauss 审计疑似被关闭」「核查审计开关与审计日志」；等保「安全审计」。

## 一、关键参数（库内查询）
```sql
SHOW audit_enabled;              -- 审计进程开关：on/off（默认 on）
SHOW audit_directory;            -- 审计文件目录，默认 pg_audit（相对数据目录）
SHOW audit_rotation_size;        -- 单个审计文件大小上限
SHOW audit_rotation_interval;    -- 审计文件切换时间间隔
SHOW audit_space_limit;          -- 审计文件占用空间上限（示例 1024MB）
SHOW audit_file_remain_threshold;
SHOW unified_audit;              -- 统一审计相关（随版本）
SELECT name, setting, source, sourcefile, pending_restart
  FROM pg_settings WHERE name LIKE 'audit%';   -- 参数来源与是否待重启
```
- `audit_enabled` 控制**审计进程**开关：on 开启 / off 关闭；默认 on。用 `gs_guc reload ... -c "audit_enabled=off"` 会关闭审计进程，正常运维不应关闭。
- `audit_directory` 默认 `pg_audit`（相对数据目录，如 `/gaussdb/data/dbnode/pg_audit`）；**om 部署**的审计日志位于 `$GAUSSLOG/pg_audit/<实例名>`（如 `/var/log/gaussdb/用户名/pg_audit`）。
- 文件切换与上限：`audit_rotation_size`、`audit_rotation_interval`、`audit_space_limit`（设置示例：`gs_guc reload -N all -I all -c "audit_space_limit=1024MB"`）、`audit_file_remain_threshold`。

## 二、核查步骤（审计疑似被关闭）
1. 查开关：`SHOW audit_enabled;` 若为 `off` → 审计进程已被关闭。
2. 查审计目录与文件时间线：
   ```bash
   ls -lt /gaussdb/data/dbnode/pg_audit 2>/dev/null | head
   ls -lt $GAUSSLOG/pg_audit/<实例名> 2>/dev/null | head   # om 部署
   ```
   看审计文件是否在某时刻后断档；用 `pg_query_audit` 查询审计记录：
   ```sql
   SELECT * FROM pg_query_audit('2026-12-01 00:00:00','2026-12-02 00:00:00');
   ```
3. 查配置与操作痕迹：`pg_settings.source/sourcefile`；`postgresql.conf` 中 `audit_enabled`；`gs_guc`、`gs_om` 操作日志；`$GAUSSLOG` 下运行日志、OS 的 `/var/log/secure`（谁登录执行了关闭命令）。
4. 记录「关闭时刻」：审计记录最后一条的时间 + 审计文件 mtime 异常时间 + 配置修改时间，三者交叉定位。

## 三、重新开启与加固
```bash
gs_guc reload -N all -I all -c "audit_enabled=on"     # 重新开启审计进程
gs_guc reload -N all -I all -c "audit_space_limit=1024MB"
```
- 统一审计（细粒度）：`CREATE RESOURCE LABEL auditlabel ADD TABLE(t1,t2);` + `CREATE AUDIT POLICY audit_select_policy ACCESS SELECT ON LABEL(auditlabel) FILTER ON ROLES(usera);`；也可对 `PRIVILEGES ALTER, DROP ON LABEL(...) FILTER ON IP(local)` 等设置策略。
- 开启后执行一次登录/查询，确认审计目录出现新文件且 `pg_query_audit` 可查到；留存处置前后 `SHOW audit_enabled` 与目录截图/哈希。
- 建议：`audit_enabled=on` 为基线；审计目录单独分区并设空间上限；限制能登录 OS 修改配置的账号；定期备份审计日志。

## 四、答题要点
先 `SHOW audit_enabled`（on=开/off=关）；审计目录 `pg_audit`（默认）或 `$GAUSSLOG/pg_audit/<实例>`；用文件时间线+`pg_query_audit` 定位关闭时间；`gs_guc reload ... -c "audit_enabled=on"` 重开并验证。
