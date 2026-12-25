# AWD 加固补丁 / 服务防护

## 适用特征

- AWD 防守阶段，需要快速加固 Web/中间件/数据库，减少被拿分。
- 题目允许修改服务配置/代码。
- 默认只检查；fix 前备份、确认影响。

## 前置检查

1. 备份配置/代码/数据库。
2. 确认服务/版本/业务端口。
3. 先修高风险（弱口令、上传、RCE），再谈性能。
4. 不要关闭业务必需功能。

## Web / Nginx

```nginx
# 禁止执行上传目录脚本（按业务调整）
location ~* ^/uploads/.*\.(php|jsp|aspx|sh)$ { deny all; }
# 隐藏版本
server_tokens off;
# 限制方法
if ($request_method !~ ^(GET|POST|HEAD)$) { return 405; }
```

- 上传目录只读/不可执行。
- 关闭目录列表；限制敏感路径。
- 备份原配置后 reload：
  ```bash
  nginx -t && nginx -s reload
  ```

## PHP

```ini
; php.ini 关键项（按业务）
disable_functions = exec,passthru,shell_exec,system,proc_open,popen,putenv
open_basedir = /var/www:/tmp
expose_php = Off
```

- 禁用危险函数可能影响业务；先确认。
- 上传目录禁止 PHP 解析。

## Java / Tomcat / TongWeb

- 删除默认应用/管理页；改默认口令。
- 关闭不必要的 AJP/远程部署。
- 反序列化：升级/加白名单/关 `/service`。
- 上传目录不可执行 JSP。

## MySQL / Redis

```sql
-- 改弱口令；删除匿名/远程 root
DROP USER IF EXISTS ''@'localhost';
-- 按业务收紧权限
```

```bash
# Redis 绑定/密码/禁用危险命令（按版本）
requirepass <strong>
rename-command FLUSHALL ""
rename-command CONFIG ""
```

## 系统层

```bash
# SSH 防爆破（确认有密钥/其他账号）
# 防火墙只放行必要端口
# 文件权限
chmod 600 /etc/shadow
# 关闭调试/备份文件外泄
find /var/www -name '*.bak' -o -name '*.zip' -o -name '*.sql' -ls 2>/dev/null
```

## 回滚

- 保留 `.bak` 配置；记录每次改动。
- 服务异常时立即恢复并 reload。
- 不要同时改多个关键项。

## 判据/分支

| 现象 | 下一步 |
|---|---|
| 上传可执行 | 禁解析/移目录 |
| 弱口令 | 改强口令/限来源 |
| 反序列化 | 升级/关入口/白名单 |
| 备份泄露 | 移出 Web 根/删 |
| 加固后业务挂 | 回滚最近改动 |

## 常见坑

- 禁用函数过猛 → 业务挂。
- 改 SSH/防火墙锁死自己。
- 只改一处，其他入口仍通。
- 不备份 → 无法回滚。

## 参考

- `src/assets/patch_templates.md`
- `src/assets/playbooks/awd/01-opening-defense.md`
- `src/assets/playbooks/awd/07-log-monitoring.md`
