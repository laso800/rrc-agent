# 信创安全（离线技能索引）

> 适用：国产 OS/数据库/中间件/国密/信创运维与攻防。
> 参考资产：`reference/XinChuang/`；知识库：`src/assets/knowledge/raw/xinchuang/`。
> 仅限授权比赛/靶场；默认只检查，不自动修改。

## 适用题型

- 麒麟/openEuler 基线加固、账号权限、SSH、审计、防火墙。
- 达梦/金仓/openGauss 默认账号、弱口令、SQL 注入、UTL_FILE、备份文件。
- 东方通 TongWeb/TongHttpServer 控制台、反序列化、HTTP/2/TLS 风险。
- 国密 SM2/SM3/SM4/SM9/ZUC；SM4 逆向/解密。
- Go/JNI/Java 逆向；ARM64/LoongArch 二进制。
- Linux 日志取证、时间线、IOC。
- 自定义 VM 流量、AES-CTR 密钥流复用。

## 麒麟 / openEuler 加固

### 检查项
- SSH：`/etc/ssh/sshd_config`（PermitRootLogin、PasswordAuthentication、Protocol、Ciphers、MaxAuthTries）。
- 账号：空口令、UID 0、重复 UID、过期账号、sudo 权限。
- 密码策略：`/etc/login.defs`、PAM `pwquality`、`faillock`。
- 权限：`umask`、SUID/SGID、world-writable、关键文件权限。
- 服务：关闭 telnet/rlogin/ftp 等；`systemctl list-unit-files`。
- 审计：`auditd`、`journald`、`rsyslog`。
- 防火墙：`firewalld`/`ufw`/`iptables`。
- 麒麟安全：`security-switch`、`security-reinforce`、KySEC、SELinux/AppArmor。

### 常用命令
```bash
# 账号
awk -F: '($3==0){print}' /etc/passwd
awk -F: '($2==""){print}' /etc/shadow
find / -xdev -perm -4000 -type f 2>/dev/null
sudo -l
crontab -l
cat /etc/sudoers

# SSH
grep -Ei 'PermitRootLogin|PasswordAuthentication|MaxAuthTries|Protocol' /etc/ssh/sshd_config
sshd -t

# 网络/服务
ss -lntup
systemctl list-unit-files --state=enabled
firewall-cmd --list-all

# 麒麟
security-switch --get
security-reinforce --help
```

- 参考：`reference/XinChuang/pdf/Kylin-Security-Hardening-Guide.pdf`（184 项）、`reference/XinChuang/pages/Kylin-Security-Center-Manual.md`、`Kylin-Security-Guide.md`。
- 参考：`reference/XinChuang/pages/openEuler-SecHarden-*.html`。

## 达梦 / 金仓 / openGauss

### 达梦 DM8
- 默认账号：SYSDBA（管理员）、SYSSSO（安全员）、SYSAUDITOR（审计员）。
- 检查：
  - 默认口令/弱口令；`PWD_POLICY`（dm.ini）。
  - `UTL_FILE` 等系统包权限（历史命令执行风险）。
  - 端口 5236、备份文件、日志文件、通信加密。
- 工具：`disql`、`dmPython`（需 DM 客户端库）。
- 参考：`reference/XinChuang/pages/Dameng-*.html`。

### 金仓 / openGauss
- 默认端口/账号以官方文档为准；不要凭记忆猜。
- 检查：弱口令、远程访问、public 权限、扩展/函数、备份文件。
- 工具：`ksql`/`gsql`、`psycopg2`（PostgreSQL 兼容场景）。

### MySQL 兼容
- `pymysql` 已装；检查弱口令、`information_schema`、FILE 权限、UDF。

## 东方通 TongWeb / TongHttpServer

- TongWeb：
  - 管理控制台弱口令、默认端口、版本指纹。
  - `/service` 远程调用入口反序列化（CommonsBeanutils1 利用链，参考 AVD-2026-51368）。
  - 文件上传、JSP/WebShell、部署目录权限。
- TongHttpServer：
  - HTTP/2 流量控制内存损坏、TLS 1.3 早期数据 CPU 耗尽、rewrite 堆溢出。
  - 版本识别、官方通告、修复版本。
- 参考：`reference/XinChuang/pages/TongWeb-AVD-2026-51368.html`、`TongHttpServer-Security-Notice.html`。

## 国密 SM2/SM3/SM4

### Python gmssl
```python
from gmssl import sm3, sm4, func

# SM3
print(sm3.sm3_hash(func.bytes_to_list(b"abc")))

# SM4-ECB
key = b"0123456789abcdef"
data = b"0123456789abcdef"
enc = sm4.CryptSM4()
enc.set_key(key, sm4.SM4_ENCRYPT)
ct = enc.crypt_ecb(data)
```

- SM2：`gmssl.sm2.CryptSM2`；SM9/ZUC：GmSSL/Tongsuo。
- SM4 逆向：找 S 盒/轮函数/固定常量 `0x3a` 等；注意字节序（大端/小端）和 ECB/CBC。
- 参考：`reference/XinChuang/GmSSL/`、`reference/AI-Security/writeups/数字中国攻防赛-WriteUp.html`（SM4 逆向题）。

## 达梦 安全检查

- 默认账号：SYSDBA（管理员）、SYSSSO（安全员）、SYSAUDITOR（审计员）。
- 检查：默认/弱口令、`PWD_POLICY`、`UTL_FILE` 权限、端口 5236、远程访问、备份/日志文件、通信加密。
- 工具：`disql`、`dmPython`（需 DM 客户端库）；MySQL 兼容场景用 `pymysql`。
- 参考：`reference/XinChuang/pages/Dameng-*.html`；`src/assets/knowledge/raw/xinchuang/索引-达梦安全检查.md`。

## TongWeb 反序列化

- 目标：东方通 TongWeb 管理控制台/`/service` 远程调用入口。
- 检查：版本指纹、控制台弱口令、`/service` 是否暴露、请求体是否做 Java 反序列化。
- 利用链：CommonsBeanutils1 等（需结合 classpath/JDK）。
- 参考：`reference/XinChuang/pages/TongWeb-AVD-2026-51368.html`；`索引-TongWeb反序列化.md`。
- TongHttpServer：HTTP/2 流量控制、TLS 1.3 早期数据、rewrite 堆溢出；查官方通告版本。

## SM4 逆向

- 识别：128 位分组/密钥、32 轮、S 盒、固定常量、轮函数。
- 关键：字节序、hex/bytes、ECB/CBC/CTR、padding、轮密钥顺序。
- Python：`from gmssl import sm4`；先验证已知明文/密文对，再写解密。
- 参考：`reference/XinChuang/GmSSL/`；`reference/AI-Security/writeups/数字中国攻防赛-WriteUp.html`（ezSM4）；`索引-国密SM4.md`。

## Go / JNI / Java 逆向

- Go：`strings`、`go version -m`、Ghidra 12.2（Go 符号恢复）、函数调用链/路由。
- JNI：`javap -c -p`、CFR/Procyon、jadx（APK）、Ghidra；注意 JNI 层校验与 Java 层绕过。
- Java：`javap`、CFR/Procyon、`jar tf`、`unzip`。
- Ghidra 实际路径：`Tool\ghidra_12.2_PUBLIC\ghidra_12.2_PUBLIC\ghidraRun.bat`。

## Linux 日志取证

- `ausearch`/`aureport`（auditd）、`journalctl`、`/var/log/auth.log`、`/var/log/secure`、`last`、`lastb`。
- 时间线：文件 mtime/ctime/atime、进程启动、登录、cron、systemd。
- IOC：异常 IP、用户、命令、文件、服务、计划任务。
- Windows：hayabusa（evtx）、`wevtutil`。

## 自定义流量 / 协议

- `tshark -r x.pcap -Y ...`、`tshark -r x.pcap -T fields -e ...`。
- 先看协议分布、端口、长度、请求响应；再按字段/字节解析。
- AES-CTR 复用：同密钥流下 `C1 xor C2 = P1 xor P2`。
- 自定义 VM：找指令表、栈/寄存器、opcode 分布；用 Python 模拟。

## 交叉题型（数字中国样本）

- 模型权重隐写（PyTorch `.pth`）。
- SM4 逆向、Go Web 利用链、XXE、AES-CTR、JNI、日志取证、Unicode 规整化、近素数 RSA、自定义 VM 流量。
- 参考：`reference/AI-Security/writeups/数字中国攻防赛-WriteUp.html`。

## 注意

- 国产产品默认口令/端口随版本变化；以题目环境和官方文档为准。
- 加固题默认只检查，fix 前备份；不要误删比赛服务。
- 只在授权靶场使用；不要扫描范围外目标。
