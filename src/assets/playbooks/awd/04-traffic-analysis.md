# AWD 流量分析（抓攻击流量 / 找 payload）

## 适用特征

- AWD 中需要看对手打了什么、用什么 payload、从哪个 IP 来。
- 有 pcap/镜像流量，或本机可抓包。
- 目标：定位攻击入口、复现 payload、写 WAF/封 IP。

## 前置检查

1. 确认抓包接口/文件；只抓授权范围。
2. 先看协议分层/端口/会话数。
3. 不要把全量 payload 直接打印爆屏；先统计。
4. 记录时间窗口，和日志对齐。

## 抓包/总览

```bash
# 已有 pcap
tshark -r awd.pcap -q -z io,phs
tshark -r awd.pcap -Y "http" -T fields -e ip.src -e ip.dst -e http.request.method -e http.host -e http.request.uri | head -50

# 本机抓包（按题目网卡）
tshark -i <网卡> -f "tcp port 80 or tcp port 443" -w awd.pcap
```

## 找攻击请求

```bash
# SQLi / XSS / 命令执行 / 文件包含 关键字
tshark -r awd.pcap -Y 'http.request.uri contains "union" or http.request.uri contains "select" or http.request.uri contains "eval" or http.request.uri contains "base64" or http.request.uri contains "../"' -T fields -e ip.src -e http.request.uri | head -50

# POST body
tshark -r awd.pcap -Y "http.request.method==POST" -T fields -e ip.src -e http.request.uri -e http.file_data | head -30
```

## 导出对象

```bash
mkdir -p out
tshark -r awd.pcap -Y "http" --export-objects http,out
ls -la out | head
```

- 看上传的文件名/内容；可能是 WebShell/图片马。
- 对比站点目录，找落地文件。

## 统计攻击 IP

```bash
tshark -r awd.pcap -Y "http.request" -T fields -e ip.src | sort | uniq -c | sort -nr | head -20
```

- 高频 IP 可能是扫描器/对手；结合日志确认。
- 封 IP 前确认不是队友/平台。

## 判据/分支

| 现象 | 下一步 |
|---|---|
| 大量 union/select | 找注入点/表名/flag |
| POST 上传 | 导出文件，查 WebShell |
| 文件包含 | 看包含路径/伪协议 |
| 命令执行 | 看命令/回显 |
| 加密流量 | 找 key/证书/已知明文 |

## 常见坑

- 抓包接口选错/混杂模式；确认网卡。
- HTTPS 需要 key/解密；先看是否有 SSLKEYLOGFILE。
- 只看到扫描，不代表攻击成功；结合响应码/日志。
- 不要封队友/平台 IP。

## 参考

- `src/agent/traffic.py`：`analyze_pcap`、`extract_suspicious_from_text`
- `src/assets/playbooks/awd/02-webshell-hunt.md`
- `src/assets/playbooks/awd/07-log-monitoring.md`
