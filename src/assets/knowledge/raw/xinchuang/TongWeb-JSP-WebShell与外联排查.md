# TongWeb（东方通）JSP WebShell 与外联排查

适用：信创安全场景「TongWeb 中间件发现 JSP WebShell + 异常外联」；应急响应「中间件 webshell 定位、确认、清除、留证」。

## 一、定位可疑 JSP / class
```bash
# TongWeb 安装目录常见：/opt/TongWeb*、/usr/local/TongWeb*；应用部署目录以现场为准
find / -xdev -type f \( -name '*.jsp' -o -name '*.jspx' -o -name '*.jspf' -o -name '*.class' \) \
     -mmin -240 -ls 2>/dev/null | head -50
ls -lt <TongWeb 应用目录>/... | head      # 按 mtime 找新落地/被改文件
# 典型 WebShell 特征（静态）
grep -RIlE 'Runtime\.getRuntime|ProcessBuilder|ScriptEngineManager|defineClass|ClassLoader|' \
     -e 'request\.getParameter\(.{0,30}\)' -e 'base64_decode|eval\(|exec\(|cmd\.exe|/bin/sh|/bin/bash' \
     <webapps 目录> 2>/dev/null
```
- 常见位置：应用 `WEB-INF/classes`（class 型/Filter/Servlet 型内存马）、`webapps/ROOT/`、上传目录、静态资源目录、TongWeb 自带示例应用。
- 常见特征：短小混淆 JSP（`<% ... %>` 一行）、参数名随机、`request.getParameter("xxx")` 后接 `Runtime.getRuntime().exec`、`ProcessBuilder`、`defineClass`、反射调用 `ClassLoader`、`javax.script.ScriptEngineManager`；Filter/Servlet 型无文件落地内存马需看进程与 class 加载。
- 关联检查：访问日志/审计日志中该 JSP 的访问时间、请求参数、来源 IP、响应大小；`stat` 看 mtime/ctime/atime。

## 二、确认与留证
1. **不要立即删除**：先复制样本到隔离目录（如 `/tmp/quarantine/<hash>.jsp`），`sha256sum`、`stat` 留时间；截图/记录访问日志。
2. 确认 WebShell 类型与功能（读文件/命令执行/上传/代理）；检查同目录/同批次是否多个（按 mtime 聚类、关键词全盘扫）。
3. 查进程与网络外联：
   ```bash
   ps -ef --forest | grep -Ei 'tongweb|java' | head -20
   ss -antp | grep -E 'ESTAB|SYN' | head -30          # 找 java 进程的境外/陌生 IP
   lsof -p <java_pid> -i -n -P | head -30              # 连接与监听
   ls -l /proc/<java_pid>/cwd /proc/<java_pid>/exe
   cat /proc/<java_pid>/cmdline | tr '\0' ' '
   ```
   记录异常外联的远端 IP:端口、协议、时间、持续时长（看 `ss`/`netstat` 或边界/防火墙日志，`conntrack`）。
4. 回溯入侵路径：上传点（应用上传接口）、反序列化、任意文件写、弱口令后台；查 TongWeb 日志、应用日志、OS `auth.log/secure`。

## 三、处置
1. 留证后摘除/隔离：按赛事规程先确认是否允许停服务/断网；停用该应用或切流量；把 Webshell 移动到隔离目录；清除恶意 class/Filter/Servlet 需重启 TongWeb 生效并复核。
2. 修补入口与凭据：修补上传/反序列化漏洞；修改后台与 DB 口令；轮换可能泄露的 AK/SK。
3. 阻断外联：防火墙/安全组屏蔽恶意 IP；`iptables -I OUTPUT -d <ip> -j DROP`（按现场）；清理 webshell 留下的持久化（cron、systemd、启动脚本）。
4. 复核：重新全盘扫同特征；`ss -antp` 无异常外联；访问日志无该 webshell 新请求；应用回归正常。
5. 报告：时间线（落地 mtime→访问→外联→处置）、样本哈希、IOC（IP/域名/URL/参数名）、处置动作与验证结果。

## 四、答题要点
先给「按 mtime 找新 JSP + 关键词扫 Runtime/ProcessBuilder」定位；再「复制样本+哈希/时间/日志留证」；再「ss -antp / lsof / /proc 查外联与进程」；最后清除+补入口+改密+阻断+复核。
