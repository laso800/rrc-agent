---
id: xc-middleware-advanced
title: 国产中间件进阶（TongHttpServer / Apusic / 宝兰德 / BES）
kind: xinchuang
triggers: TongHttpServer、东方通、Apusic、金蝶中间件、宝兰德、BES、BES应用服务器、中创、InforSuite、国产中间件进阶、中间件控制台、war 热部署、反序列化
---
# 题型卡 · 国产中间件进阶（TongHttpServer / Apusic / 宝兰德 / BES）

## 1. 识别信号

- 响应头/错误页/控制台标题出现 TongHttpServer、TongWeb、Apusic、宝兰德 BES、InforSuite 等字样；进程名为 java 且启动参数带产品安装路径。
- 题面给的是「管理控制台 + 应用部署 + 中间件版本」，或要求做中间件加固/应急/漏洞验证。
- 常见题眼：未授权 `/service` 类入口、弱口令进控制台、热部署 war、HTTP 服务器版本缺陷、heapdump/日志泄露。

## 2. 先读源码/题面，取本题参数

- 题面/源码给出：产品名、版本、管理端口、应用上下文、目标动词（核查 or 利用）。版本与口令以本题文档/题面为准，不猜「网上默认口令」。
- 本机取运行参数：`ps -ef --forest | grep -Ei 'java|tongweb|tonghttpserver|apusic|bes|infor' | grep -v grep`，重点看 `-Dcatalina.home`/`-Dserver.home`/`-jar` 后的安装目录；`ss -lntp` 取真实监听端口。
- 入口列表从题面/响应/前端 JS 提取，不硬编码端口与路径；端口一律以 `ss` 与题面为准。

## 3. 解题链条（可复用）

1. 指纹与版本：`curl -sS -D - -o /dev/null http://TARGET/ | head -20`，看 `Server` 头、错误页、控制台标题；再 `curl` 候选入口 `/console`、`/admin`、`/login`、`/service`，记录状态码、长度、响应头差异。版本以响应头/配置/版本文件为准，不能凭端口猜。
2. 安装目录与部署面：找到 APP_HOME 后看 `conf/`、`apps/`/`webapps/`、`logs/`、`work/`、`temp/`；`find APP_HOME -type f \( -name '*.jsp' -o -name '*.class' -o -name '*.war' -o -name '*.jar' \) -mtime -7`；`ls -lt APP_HOME/apps APP_HOME/webapps APP_HOME/logs 2>/dev/null`，异常时间落地的 war/jsp/class 是首查。
3. 管理面核查：控制台是否对业务网暴露、是否可弱口令登录（只做 1–2 次受控验证）、是否可上传/热部署应用、会话与登录日志有无异常。未授权部署 = 拿下应用的最短路径，但只在题面允许时动手并先备份。
4. 版本—漏洞面对应：TongHttpServer ≤6.0.1.7 涉及 HTTP/2 流量控制内存损坏、TLS 1.3 early data CPU 耗尽、rewrite 堆溢出（6.0.1.7-R1 及之后修复，均以官方通告为准）：只做版本核对与配置检查，`grep -RniE 'http2|early_data|rewrite|server_tokens|ssl_protocols' /etc/tonghttpserver/ /opt/TongHttpServer*/conf/ 2>/dev/null`，不压测、不打 DoS。TongWeb 的 `/service` 反序列化（AVD-2026-51368，CommonsBeanutils1，视 classpath/JDK）见 xc-04 与官方通告。
5. 反序列化/文件读取面：先只读探测入口返回（200/500 不等于可利用）；`jar tf`/`unzip -l` 看依赖确认 gadget 条件；日志、临时目录、配置备份、`WEB-INF` 是否可被 Web 直接访问；路径穿越只验证到能证明即可。
6. WebShell/内存马：结合 xc-13，看 `logs/` 访问日志里的 POST/上传/异常 UA，`JVM` 启动参数、`jcmd <pid> VM.system_properties`；`jmap -histo` 会 STW 慎用；`WEB-INF/classes` 异常 Filter/Servlet/class 是内存马线索。
7. 整改/处置：升级或打补丁；管理口只绑 127.0.0.1 或防火墙仅放运维网段（`firewall-cmd --permanent --add-rich-rule='rule family="ipv4" source address="<OPS_NET>" port port="<PORT>" protocol="tcp" accept'`，并移除公网端口）；改默认口令、删测试应用与样例；业务目录禁列目录/禁敏感文件；保留样本、日志与时间线。

## 4. 复用边界（相似题怎么套）

- 只给响应头和版本 → 第 1、4 步即可答完版本缺陷与加固。
- 给 war 包/上传接口 → 第 2、3、6 步，主线是「部署落地 → 蚁剑/冰蝎流量 → 入口回溯」。
- TongWeb 基础题转 xc-04；Apusic/宝兰德 BES/InforSuite 题同理套第 1–3、5–7 步，只是目录与入口名不同，从 `ps` 与配置读。
- 写「整改方案」按「风险 → 证据 → 加固动作 → 复验」四段，不编造 CVE/AVD 编号。

## 5. 常见坑（真实踩过）

- TongWeb 与 TongHttpServer 是两个产品，配置面/端口/漏洞不同；TongWeb 端口别套到 TongHttpServer。
- 默认账号存在 ≠ 默认口令可用；只做 1–2 次受控验证并写「以现场为准」。
- 入口返回 200/500 不等于可利用；反序列化依赖 classpath 与 JDK 版本，版本旧不代表一定打通。
- 核查/加固题优先只读；验证漏洞不直接打未知 payload 或部署 war，避免改业务、破坏现场。
- jmap/heapdump 可能含口令与会话且停顿业务；`find -maxdepth` 太浅会漏，优先从进程启动参数取安装目录。
- 6848/6888 等端口只是案例线索；真实端口用 `ss -lntp`，Server 头也可能被改。

## 6. 检索关键词

`search_knowledge("TongHttpServer Apusic 宝兰德 BES InforSuite 控制台 热部署 反序列化 加固")`；`search_skill("国产中间件 基线 应急")`；playbook：`xinchuang/09-domestic-middleware.md`；知识：`TongWeb-JSP-WebShell与外联排查.md`；旧卡：xc-04。
