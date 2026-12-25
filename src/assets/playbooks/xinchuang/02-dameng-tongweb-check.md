# 达梦 DM8 + TongWeb 安全检查

## 适用特征

- 目标含达梦数据库（端口 5236、`disql`、SYSDBA）或东方通 TongWeb/TongHttpServer。
- 题目要求：弱口令、默认账号、权限、UTL_FILE、反序列化、控制台暴露。
- 信创运维/攻防题常见组合。

## 前置检查

1. 确认目标 IP/端口/版本；不要扫范围外目标。
2. 有账号就用题目给的账号；没有不要暴力破解生产库。
3. TongWeb 先确认产品/版本，再查对应 CVE/通告。
4. 默认只读/只检查；写入/利用前确认授权。

## 达梦 DM8 检查

### 连接

```bash
# 以题目给的账号为准
disql SYSDBA/'"密码"'@192.168.1.10:5236
```

### SQL 检查

```sql
SELECT * FROM V$VERSION;
SELECT USERNAME, ACCOUNT_STATUS FROM DBA_USERS;
SELECT * FROM V$DM_INI WHERE PARA_NAME='PWD_POLICY';
```

### 重点

- 默认账号：`SYSDBA`、`SYSSSO`、`SYSAUDITOR`；默认口令以安装方式/版本为准，不要猜。
- `PWD_POLICY` 密码策略是否过弱。
- `UTL_FILE` 等系统包权限（历史命令执行风险）。
- 端口 5236、监听地址、远程访问。
- 备份/导出/日志文件权限。
- 通信加密是否开启。
- 三权分立是否落实。

### Python（可选）

- MySQL 兼容场景：`pymysql` 已装。
- 达梦：`dmPython` 需要 DM 客户端库；比赛环境若提供，按驱动文档连接。

## TongWeb / TongHttpServer 检查

### 指纹

```bash
curl -i http://target:8080/
curl -i http://target:8080/console
curl -i http://target:8080/service
```

### 重点

- 管理控制台是否暴露、默认/弱口令。
- `/service` 远程调用入口是否无认证、是否对请求体做 Java 反序列化。
- 反序列化利用链：CommonsBeanutils1 等（需 classpath/JDK 匹配）。
- 文件上传、JSP/WebShell、部署目录权限。
- TongHttpServer：HTTP/2 流量控制、TLS 1.3 早期数据、rewrite 堆溢出；查官方通告版本。

### 版本/通告

- 参考 `reference/XinChuang/pages/TongWeb-AVD-2026-51368.html`。
- 参考 `reference/XinChuang/pages/TongHttpServer-Security-Notice.html`。
- 修复版本以官方通告为准。

## 预期输出

- 达梦：账号/策略/权限/端口/加密状态。
- TongWeb：产品/版本/控制台/`/service` 暴露情况。

## 判据/分支

| 现象 | 下一步 |
|---|---|
| 默认/弱口令 | 登录后查权限/数据；不要扩大破坏 |
| `PWD_POLICY` 弱 | 记录为加固项 |
| `UTL_FILE` 可写/可读 | 评估命令执行/文件读写路径 |
| `/service` 无认证 | 查反序列化/已知 CVE |
| 控制台默认口令 | 登录查部署/上传 |
| 版本命中 CVE | 找对应 PoC/修复版本 |

## 常见坑

- 达梦视图/参数名随版本变化；以 `V$VERSION`/官方文档为准。
- 反序列化 payload 依赖 classpath/JDK；不要盲打。
- 商业中间件默认端口/口令因部署而异。
- 不要对生产库做写操作/暴力破解。

## 参考

- `reference/XinChuang/pages/Dameng-*.html`
- `reference/XinChuang/pages/TongWeb-AVD-2026-51368.html`、`TongHttpServer-Security-Notice.html`
- `src/assets/knowledge/raw/xinchuang/索引-达梦安全检查.md`、`索引-TongWeb反序列化.md`
