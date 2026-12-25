# 金仓 KingbaseES 审计与 SSL / 三权分立配置

适用：信创安全场景「金仓审计/传输加密检查」；等保「安全审计」「数据保密性」；数据不出库合规。

## 一、审计配置（sys_audit）
- 金仓数据库（KingbaseES）支持在 `kingbase.conf` 中启用审计插件（如 `sys_audit`）并配置审计项；建议同时启用**三权分立**：系统管理员、审计员、安全员分设账号，审计配置与审计日志查看由审计员承担。
- 核查点：
  - `kingbase.conf` 是否加载/开启 `sys_audit`（`grep -i audit kingbase.conf`）；
  - 是否设置审计策略（登录、DDL、DML、特权操作等）与审计日志目录；
  - `sys_log/` 或 `log/` 目录下审计/运行日志是否持续产生（看最近文件时间）；
  - 审计日志空间上限与保留策略，避免被覆盖/写满。
- 具体参数名/视图随 KES 版本不同，以现场版本文档为准：先 `SHOW ALL;` / 查 `sys_settings` 中 `audit%` 项，再对照官方手册确认。

## 二、传输安全（SSL / mTLS / SCRAM）
- `kingbase.conf` 关键参数：
  ```
  listen_addresses = '192.168.1.100'   # 绑定内网 IP；留空=仅本地 Unix socket
  port = 54321                          # 默认端口，建议改
  ssl = on
  ssl_cert_file = 'server.crt'
  ssl_key_file  = 'server.key'
  ssl_ca_file   = 'ca.crt'             # 双向认证（mTLS）时用于校验客户端证书
  ```
- `sys_hba.conf` 强制加密认证（示例）：
  ```
  hostssl all all 192.168.1.0/24 scram-sha-256
  ```
- 认证协议：启用 **SCRAM-SHA-256**（挑战-响应，不传明文口令），优于 md5/明文；高安全场景要求**双向认证 mTLS**（客户端也要证书）。
- 核查：`SHOW ssl;`、`SHOW password_encryption;`、`grep -vE '^\s*#|^\s*$' sys_hba.conf`；连接后用 `SELECT * FROM sys_stat_ssl;`（若视图存在）或服务端日志确认 TLS 生效。

## 三、数据不出库 / 加密与访问控制（结合金仓文章）
- 存储加密：`sysencrypt` 插件（`kingbase.conf` 加载，创建加密扩展）、表空间加密、列级加密；验证加密后表空间文件为密文（`hexdump` 查看非明文）。
- 动态脱敏 + 强制访问控制（MAC，`kingbase.conf` 中 MAC 相关配置，如 `mac_enabled`，以版本为准）；三权分立；口令复杂度/有效期/异常登录锁定。
- 数据不出库验证：开启审计并监控向量/检索类 SQL；检查网络流量确认无数据导出；检查日志中只有查询类 SQL/向量检索指令，无导出命令。

## 四、排错与验收
- 启 SSL 后连接失败：检查证书权限（key 600）、`ssl=on` 是否 `reload`/重启生效、`sys_hba.conf` 改为 `hostssl` 后只剩证书不匹配的客户端。
- 验收清单：`ssl=on` 且 `sys_hba.conf` 无 `trust` 且使用 `hostssl ... scram-sha-256`；默认端口已改、`listen_addresses` 非 `*`；`system` 管理员口令已改；审计日志持续；三权分立账号可用。

## 五、答题要点
审计：`sys_audit` + 三权分立 + 日志留证；传输：`ssl=on` + `hostssl ... scram-sha-256` + mTLS；存储：`sysencrypt`/列加密/脱敏/MAC；检查 `kingbase.conf`、`sys_hba.conf` 与 `SHOW ssl;`。
