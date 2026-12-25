# TongWeb 东方通 /service 反序列化 AVD-2026-51368 中间件

> 来源：阿里云漏洞库 AVD-2026-51368、东方通官方安全通告。
> 本地原文：`reference/XinChuang/pages/TongWeb-AVD-2026-51368.html`、`TongHttpServer-Security-Notice.html`

## TongWeb 检查项

- 版本指纹：响应头、错误页、管理控制台、`/console`、默认端口。
- 管理控制台弱口令/默认口令。
- `/service` 远程调用入口是否暴露；是否对不可信请求体执行 Java 反序列化。
- 反序列化利用链：CommonsBeanutils1 等（需结合 classpath）。
- 文件上传、JSP/WebShell、部署目录权限。
- 日志中的异常反序列化请求。

## TongHttpServer 检查项

- 版本：6.0.1.7 及之前存在 HTTP/2 流量控制内存损坏、TLS 1.3 早期数据 CPU 耗尽、rewrite 堆溢出等风险。
- 修复版本：6.0.1.7-R1 及之后（以官方通告为准）。

## 探测思路

```bash
curl -i http://target:8080/
curl -i http://target:8080/service
curl -i http://target:8080/console
```

- 先确认产品/版本，再查对应 CVE/通告；不要直接打通用 payload。
- 反序列化测试需在授权靶场，注意 classpath 和 JDK 版本。

## 注意

- 东方通产品为商业软件，默认口令/端口以官方文档和题目环境为准。
- 不要对范围外目标测试。
