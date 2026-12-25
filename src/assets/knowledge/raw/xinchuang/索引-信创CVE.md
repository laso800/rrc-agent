# 信创 CVE 索引（麒麟/openEuler/达梦/东方通）

> 用途：信创产品漏洞线索，按「产品 + 版本 + 漏洞类型」检索。
> 注意：版本/影响范围以官方通告为准；不要凭记忆猜默认口令/端口。
> 本地资料：`reference/XinChuang/`；比赛环境以题目为准。

## 麒麟 / openEuler

| 产品/组件 | 漏洞线索 | 影响/利用 | 备注 |
|---|---|---|---|
| 麒麟 V10/V11 内核 | CVE-2026-31431 | Linux 内核权限提升 | 官方通告/补丁；影响多个麒麟版本 |
| 麒麟安全防护组件 | CVE-2026-98442 | 授权验证机制不完善 | 特定条件下影响系统安全 |
| 麒麟 内核 SCSI | CVE-2026-23296 | 中风险 | 以麒麟安全公告为准 |
| openEuler | 周更新公告 | 每周修复多个 CVE | `openEuler update_YYYYMMDD`；按包/版本查 |

## 达梦 DM8

| 漏洞线索 | 影响 | 利用/检查 | 备注 |
|---|---|---|---|
| 达梦命令执行（CNVD-2026-71014820 等） | V8.1.3.145 之前 | 系统包/UTL_FILE 权限；升级/禁用 UTL_FILE | 以官方/CNVD 为准 |
| 默认账号 SYSDBA/SYSSSO/SYSAUDITOR | 弱口令/默认口令 | `PWD_POLICY`、三权分立 | 不要暴力破解 |
| 通信加密 | 未加密可被抓包 | 检查 SSL/TLS | 官方通信加密文档 |

## 东方通 TongWeb / TongHttpServer

| 漏洞线索 | 影响 | 利用/检查 | 备注 |
|---|---|---|---|
| TongWeb `/service` 反序列化（AVD-2026-51368） | 未授权 CommonsBeanutils1 RCE | 检查 `/service` 暴露/请求体反序列化 | 需 classpath/JDK |
| TongHttpServer HTTP/2 流量控制 | 内存损坏风险 | 版本 6.0.1.7 及之前 | 修复 6.0.1.7-R1+ |
| TongHttpServer TLS 1.3 早期数据 | CPU 资源耗尽 | 版本 6.0.1.0-6.0.1.7 | 官方通告 |
| TongHttpServer rewrite | 堆缓冲区溢出 | 特定 rewrite 指令 | 2026-05 通告 |

## 其他国产组件

| 产品 | 线索 | 备注 |
|---|---|---|
| Apache Kylin（OLAP，不是麒麟 OS） | SQL 注入 CVE-2026-108776（4.0.0-5.0.4） | 注意别和银河麒麟混淆 |
| 金仓/openGauss/OceanBase/TiDB | 按版本查官方安全公告 | 默认端口/账号以文档为准 |
| 宝兰德 BES / 金蝶 Apusic / InforSuite | 控制台弱口令/反序列化/上传 | 商业产品，按部署/版本查 |

## 使用建议

1. 先指纹/版本，再查本索引/官方通告。
2. 只打与版本匹配的 PoC；不要盲打。
3. 记录证据（版本、请求、响应）。
4. 防守：升级/关入口/加白名单/改口令/网络隔离。

## 参考

- `reference/XinChuang/pages/TongWeb-AVD-2026-51368.html`
- `reference/XinChuang/pages/TongHttpServer-Security-Notice.html`
- `reference/XinChuang/pages/Dameng-*.html`
- `reference/XinChuang/pages/Kylin-*.md`
- 麒麟安全公告：https://support.kylinos.cn/
- openEuler 安全公告：https://mailweb.openeuler.org/
