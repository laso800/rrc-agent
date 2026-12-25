# 国产中间件安全检查（TongWeb/BES/Apusic/InforSuite）

## 适用特征

- 目标使用东方通 TongWeb/TongHttpServer、宝兰德 BES、金蝶 Apusic、InforSuite 等国产中间件。
- 要求：控制台弱口令、反序列化、文件上传、版本 CVE。
- 商业产品，默认端口/口令因部署而异；以题目/官方文档为准。

## 前置检查

1. 指纹：响应头、错误页、控制台、静态资源、版本文件。
2. 确认管理控制台端口/路径。
3. 先查官方通告/本地知识库，再打 PoC。
4. 默认只读/只检查。

## 指纹

```bash
curl -i http://target:8080/
curl -i http://target:8080/console
curl -i http://target:8080/admin
curl -i http://target:8080/service
curl -i http://target:8080/version
```

- 关注 `Server`、`Set-Cookie`、错误页、JS 版本、部署目录。
- TongWeb 常见 8080/9060；BES/Apusic 以部署为准。

## TongWeb 重点

- 管理控制台默认/弱口令。
- `/service` 远程调用入口是否暴露、是否对请求体做 Java 反序列化（CommonsBeanutils1 等）。
- 文件上传、JSP/WebShell、部署目录权限。
- 参考 AVD-2026-51368、官方通告。

## TongHttpServer 重点

- HTTP/2 流量控制内存损坏、TLS 1.3 早期数据 CPU 耗尽、rewrite 堆溢出。
- 版本识别、修复版本（6.0.1.7-R1 及之后，以通告为准）。

## BES / Apusic / InforSuite

- 管理控制台弱口令/未授权。
- 部署应用列表、上传/热部署。
- 反序列化/文件读取/SSRF（按版本）。
- 端口/路径以官方文档为准。

## 测试思路

```bash
# 版本/控制台
curl -i http://target:8080/
curl -i http://target:8080/console
# 反序列化入口（仅授权）
curl -i -X POST http://target:8080/service -H "Content-Type: application/octet-stream" --data-binary @payload.bin
```

- 不要盲打通用 payload；先确认 classpath/JDK/版本。
- 记录请求/响应/版本证据。

## 判据/分支

| 现象 | 下一步 |
|---|---|
| 控制台默认口令 | 登录查部署/上传 |
| `/service` 可访问 | 查反序列化/已知 CVE |
| 文件上传 | 传 JSP/WebShell（授权） |
| 版本命中通告 | 找 PoC/修复版本 |
| 无版本 | 用错误页/JS/默认路径推断 |

## 常见坑

- 商业中间件端口/路径因部署不同。
- 反序列化依赖 classpath/JDK。
- 上传目录可能不可执行。
- 不要对生产服务做破坏性操作。

## 参考

- `reference/XinChuang/pages/TongWeb-AVD-2026-51368.html`
- `reference/XinChuang/pages/TongHttpServer-Security-Notice.html`
- `src/assets/knowledge/raw/xinchuang/索引-TongWeb反序列化.md`
