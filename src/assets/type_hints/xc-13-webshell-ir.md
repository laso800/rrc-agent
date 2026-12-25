---
id: xc-webshell-ir
title: WebShell 与入侵应急排查（冰蝎 / 哥斯拉 / 蚁剑）
kind: xinchuang
triggers: WebShell、webshell、冰蝎、Behinder、哥斯拉、Godzilla、蚁剑、AntSword、一句话木马、内存马、JSP 木马、应急排查、入侵排查、外联排查
---
# 题型卡 · WebShell 与入侵应急排查（冰蝎 / 哥斯拉 / 蚁剑）

## 1. 识别信号

- 给的是 Web 目录、中间件日志、流量包或进程列表，要求「找 WebShell / 找入侵路径 / 给 IOC / 给处置步骤」。
- 流量类：固定 URI 上高频 POST、body 为 Base64 或高熵密文、响应固定格式。蚁剑参数多为明文或简单编码；冰蝎常见 AES+Base64；哥斯拉默认 XOR+Base64 或 AES 动态载荷，密钥与参数名从样本读。
- 文件类：JSP/PHP/ASPX 短小混淆，含 `eval`/`assert`/`Runtime.getRuntime`；内存马无落地文件，表现为删文件或重启后仍复现、异常 Filter/Servlet/Listener/Agent。

## 2. 先读源码/题面，取本题参数

- 题面给的范围：Web 根目录 `$ROOT`、日志 `$LOG`、流量 `$PCAP`、中间件安装目录；时间窗、目标主机、允许的处置动作。
- 从样本提取：连接 URL、POST 参数名、请求头、密钥/编码器、时间戳、外联 IP 与端口；这些必须从样本读，不套固定值。
- 只读优先：`sha256sum` 原始文件、复制副本分析；记录时区与输出，便于写时间线。

## 3. 解题链条（可复用）

1. 找异常文件：`find "$ROOT" -type f \( -name '*.jsp' -o -name '*.jspx' -o -name '*.php' -o -name '*.aspx' -o -name '*.ashx' \) -mtime -30 -printf '%TY-%Tm-%Td %TH:%TM %s %p\n' | sort`；再按题面时间窗 `-newermt`/`-mmin`，`stat` 看三时间，`lsattr` 看是否被 `chattr +i`。
2. 关键词初筛：`grep -RIlE 'eval\(|assert\(|system\(|exec\(|passthru\(|shell_exec\(|popen\(|base64_decode\(|gzinflate\(|str_rot13\(|ignore_user_abort|set_time_limit|Runtime\.getRuntime|ProcessBuilder|defineClass|ClassLoader|ScriptEngineManager|getParameter|execute\(' "$ROOT"`；命中后逐个读上下文，区分业务代码与马。
3. 隐蔽形态：`.user.ini`（`auto_prepend_file`）、`.htaccess`、`web.config`、双扩展/图片马（`file`、`xxd` 查尾部）、`.JSP` 大小写、隐藏文件（`.x.jsp`）、`WEB-INF/classes` 新 class、`WEB-INF/lib` 新 jar。
4. 流量/日志判型：`tshark -r "$PCAP" -Y 'http.request.method==POST' -T fields -e ip.src -e http.request.uri -e http.content_length | head`；`tshark --export-objects http,out -r "$PCAP"` 导出对象；对密文 body 用样本里的密钥/脚本解码。访问日志看：固定 URI 高 POST、上传接口后新文件被访问、异常 UA、扫描 404 后出现的 200、管理口异常登录。
   - 蚁剑：POST 参数明文或简单编码，参数名/编码器从样本读。
   - 冰蝎：v3 常见 AES+Base64、密钥由连接密码的 MD5 前 16 位派生、IV 与密文拼接（以样本/版本为准）；v4 的 protocol/key 可配。
   - 哥斯拉：默认 XOR+Base64 或 AES 动态载荷，密钥、参数名从样本读，不背模板。
5. 内存马/无文件：文件 mtime 无异常但行为持续 → 查 JVM 参数（`-javaagent`、`-D...`）、`/proc/<pid>/maps` 可疑 jar/so、`jcmd <pid> VM.system_properties`、heapdump（`jmap`/`jcmd GC.heap_dump` 会 STW，慎用）；重启前先取证。重启后仍复现多半还有落地 agent 或启动脚本。
6. 进程/外联/驻留：`ps -ef --forest`、`ss -antp`、`lsof -p <pid> -i -n -P`、`cat /proc/<pid>/{cmdline,cwd,exe,maps}`；查 crontab/rc.local/systemd/authorized_keys 新条目（详见 xc-14）；查不死马（`ignore_user_abort`+循环写+`pcntl_fork`）。
7. 入口回溯与处置：从日志定位「上传/反序列化/弱口令/文件写入」初始点 → 先复制样本 + sha256 + 时间 + 日志 → 删马/禁入口/封 IOC/改密 → 修补入口 → 复验是否清净 → 写时间线（首次落地 → 首次访问 → 外联 → 横向）。

## 4. 复用边界（相似题怎么套）

- 只给 PCAP → 第 4 步流量判型，导出对象求哈希，并结合访问日志确认。
- 只给日志 → 看 URI/UA/时间模式定位，再回文件系统找对应文件与落地时间。
- 给镜像 → 转 xc-15 挂载只读；问持久化 → 转 xc-14；问国密流量解码 → 转 xc-12/env。
- 问「属于哪种马」→ 按样本的参数、加密与编码特征判定，不靠文件名或单条 UA 下结论。

## 5. 常见坑（真实踩过）

- 只搜 `eval` 会漏 JSP 的 `Runtime.getRuntime().exec`、`ProcessBuilder`、`ScriptEngine`、反射调用；也会把业务代码误报成马。
- 只查最近修改会漏被 `touch` 改回时间的马、藏在原文件里的马；要结合日志访问时间与内容互相印证。
- `find` 的 `-name` 区分大小写，`.JSP` 会漏；`grep -I` 跳过二进制，图片马需另看。
- 内存马不落地：只删 JSP 不删 Filter/Agent 会「删了又出来」；先取证再重启。
- 冰蝎/哥斯拉的密钥、参数名、请求头都可改，必须从样本取；不要拿网上默认密钥硬解。
- POST body 可能被压缩/分块/加密，`http.file_data` 可能截断；用 `follow tcp stream` 或导出补全。
- 删除/杀进程前固定证据（`cp -p`、`sha256sum`、备份日志），不要直接 `rm -rf`；先看 `lsattr`。

## 6. 检索关键词

`search_knowledge("WebShell 冰蝎 哥斯拉 蚁剑 内存马 应急排查")`；`search_skill("WebShell 应急 排查")`；playbook：`awd/02-webshell-hunt.md`、`awd/05-webshell-advanced.md`；知识：`TongWeb-JSP-WebShell与外联排查.md`；旧卡：xc-06、xc-14。
