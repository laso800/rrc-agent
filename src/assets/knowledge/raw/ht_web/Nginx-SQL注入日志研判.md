# Nginx 访问日志：SQL 注入攻击研判（union select / sleep）

适用：Web 应急/CTF「Nginx 日志发现 SQL 注入」「判断是否成功」；日志分析题。

## 一、日志格式与提取
- 常见 combined：`$remote_addr - $remote_user [$time_local] "$request" $status $body_bytes_sent "$http_referer" "$http_user_agent"`；`$request` 如 `GET /news.php?id=1%20union%20select... HTTP/1.1`。
- 先看日志样本：`head -3 /var/log/nginx/access.log`；确定字段位置后 awk。
```bash
# 来源 IP 请求量 Top
awk '{print $1}' access.log | sort | uniq -c | sort -rn | head -20
# 典型 SQLi 特征（URL 编码需解码；先 grep 原文再 urldecode）
grep -iE 'union.*select|union%20select|sleep\(|sleep%28|benchmark\(|extractvalue|updatexml|information_schema|load_file|into%20outfile|into outfile|or%20.1.=.1|or 1=1|%27|order%20by' access.log | head -50
# 解码 URL 便于看 payload（python 示例）
python3 - <<'EOF'
import re,urllib.parse
for l in open('/var/log/nginx/access.log',errors='ignore'):
    if re.search(r'union|sleep|benchmark|information_schema', l, re.I):
        print(urllib.parse.unquote(l.strip())[:300])
EOF
```
- 统计攻击面：攻击 IP Top、被攻击 URI、状态码分布（200/500/403/404）、时间范围、请求次数、UA（sqlmap/curl/浏览器）。
- 判断是否成功：注入请求返回 200 且响应长度明显变化（需有 response size 字段/慢查询）；后续出现拿权限：webshell 落地/访问（`/uploads/...php`）、`into outfile` 写文件、管理员登录成功、`load_file('/etc/passwd')` 回显；配合 auth.log、Nginx error.log、文件 mtime、`webshell` 扫描。

## 二、处置
1. 留证：保存攻击日志片段、payload 原文与解码、来源 IP、时间线、状态码；截图。
2. 阻断：封禁攻击 IP（确认非队友/平台/授权扫描）；WAF/规则拦截 `union select`、时间盲注等。
3. 修复：漏洞参数化查询/预编译；最小数据库权限；关闭报错回显。
4. 查后门：`find /var/www -type f -mmin -240 -ls`；webshell 特征 grep；检查是否被写入文件/外联。
5. 复核：重放/测试注入失效；日志无新攻击；页面正常。

## 三、答题要点
`awk` 聚合来源 IP → grep 注入特征（union select/sleep/benchmark）→ urldecode 看 payload → 状态码/响应判断成功与否 → 追查 webshell/外联/日志 → 封禁+修复+复核。
