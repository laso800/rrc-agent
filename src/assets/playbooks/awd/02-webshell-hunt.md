# AWD WebShell 查杀

## 适用特征

- 网站目录出现陌生 PHP/JSP/ASPX 文件，或流量里看到可疑上传/执行。
- 需要快速定位、隔离、删除、找入口。

## 前置检查

1. 先备份站点目录。
2. 记录当前文件列表/时间戳，作为基线。
3. 不要直接删除；先复制样本到隔离目录。
4. 确认业务文件，避免误杀。

## 快速定位

```bash
# 近期修改的脚本文件
find /var/www -type f \( -name '*.php' -o -name '*.jsp' -o -name '*.jspx' -o -name '*.aspx' \) -mmin -180 -ls 2>/dev/null

# 高危函数
grep -RIlE 'eval\(|assert\(|system\(|exec\(|passthru\(|shell_exec\(|popen\(|base64_decode\(|gzinflate\(|str_rot13\(|Runtime\.getRuntime|ProcessBuilder|cmd\.exe|/bin/sh' /var/www 2>/dev/null

# 隐藏/双扩展/异常文件名
find /var/www -type f -name '.*' -ls 2>/dev/null
find /var/www -type f -name '*.*.php' -o -name '*.php.*' 2>/dev/null

# 大文件/高熵
find /var/www -type f -size +200k -ls 2>/dev/null
```

## 常见特征

- 一句话：`<?php @eval($_POST['x']); ?>`
- 混淆：`base64_decode`、`gzinflate`、`str_rot13`、长字符串拼接。
- 不死马：`ignore_user_abort`、`set_time_limit(0)`、循环写文件。
- JSP：`Runtime.getRuntime().exec`、`ProcessBuilder`。
- ASPX：`Request` + `Execute`/`Assembly.Load`。
- 图片马：图片头 + PHP 代码；结合文件包含。
- `.user.ini`/`.htaccess` 自动包含。

## 处置

1. 复制样本到 `/tmp/quarantine/`。
2. 删除/替换恶意文件；恢复备份。
3. 查入口：上传日志、访问日志、文件时间、Web 框架漏洞。
4. 改口令/密钥；收紧上传目录权限。
5. 监控是否复发（不死马会重建）。

```bash
mkdir -p /tmp/quarantine
cp -a suspicious.php /tmp/quarantine/ 2>/dev/null
# 确认后再删除/替换
```

## 预期输出

- 可疑文件列表、特征、入口、处置结果。

## 判据/分支

| 现象 | 下一步 |
|---|---|
| 近期上传脚本 | 查上传接口/日志 |
| 高危函数 | 复制样本，分析 payload |
| 图片马 | 查文件包含点 |
| 不死马 | 查进程/定时任务/自动重建 |
| 误报 | 对比原始源码/备份 |

## 常见坑

- 只删文件不查入口 → 很快复发。
- 误删框架正常文件 → 服务挂。
- 不注意 `.user.ini`/`.htaccess`。
- 不保留样本 → 无法复盘。

## 参考

- `src/agent/awd.py`：`scan_webshells`、`is_suspicious`、`backup_dir`
- `src/assets/playbooks/awd/01-opening-defense.md`
