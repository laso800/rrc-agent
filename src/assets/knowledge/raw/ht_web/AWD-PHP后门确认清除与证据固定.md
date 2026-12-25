# AWD：PHP 后门（WebShell）确认、清除与证据固定

适用：AWD/应急「PHP 后门确认清除」「webshell 查杀与证据」；也适用于 PHP 站点入侵。

## 一、定位可疑 PHP 文件
```bash
# 近期被写入/修改的 php（按 mtime；分钟数按题目调整）
find /var/www /var/www/html /usr/share/nginx/html -type f \( -name '*.php' -o -name '*.phtml' -o -name '*.php5' -o -name '*.inc' \) -mmin -240 -ls 2>/dev/null
# 全量静态特征扫描
grep -RIlE 'eval\s*\(|assert\s*\(|system\s*\(|shell_exec\s*\(|passthru\s*\(|popen\s*\(|proc_open\s*\(|exec\s*\(|preg_replace\s*\(.*/e|create_function|call_user_func|base64_decode\s*\(|gzinflate\s*\(|str_rot13\s*\(|$_POST\[|$_REQUEST\[|$_GET\[' /var/www 2>/dev/null | head -50
# 伪装/隐藏：图片马、.htaccess、.user.ini、上传目录
find /var/www -type f \( -name '*.jpg' -o -name '*.png' -o -name '*.gif' -o -name '*.ico' -o -name '.htaccess' -o -name '.user.ini' \) -mmin -240 -ls 2>/dev/null
```
- 可疑特征：单行混淆、变量函数（`$a='sys'.'tem'; $a(...)`）、`$_POST['x']` 直接进 `eval`；`include($_GET[...])`；文件名随机或在 `uploads/`、`tmp/`；`auto_prepend_file`/`.user.ini` 自动加载；`assert` 字符串执行；`preg_replace /e`；`create_function`；数字/十六进制混淆。
- 结合 Nginx/Apache 访问日志：该文件何时被访问、状态码、参数、UA、来源 IP；`stat` 看 mtime/ctime；`sha256sum`。

## 二、确认与固定证据（先别删）
1. 复制样本到隔离目录：`cp -a <webshell> /tmp/quarantine/<sha_prefix>.php`；`sha256sum`、`stat`、记录完整路径/权限/属主。
2. 保存：原始文件内容（或截图）、访问日志相关行、`ps`/网络连接、发现时间与发现者；做时间线（落地→首次访问→操作→外联）。
3. 判定后门功能（命令执行/文件管理/上传/反弹 shell/提权）；检查是否同一时间多个文件、`.user.ini`/`.htaccess` 是否被改。
4. 查持久化：`crontab -l`、`/etc/cron.*`、systemd、`authorized_keys`、`auto_prepend_file`、`/etc/php*/php.ini`。

## 三、清除与复核
1. 先隔离（重命名/移出 web 目录/`chmod 000`）再按流程删除；避免直接 `rm` 破坏现场。
2. 修复入口：上传点校验、文件包含、反序列化、后台弱口令；升级 CMS/插件。
3. 清理同源：全盘再扫特征；检查其他目录/备份/`.git`；改数据库/后台口令。
4. 复核：`curl` 原 URL 404/无后门；`grep` 无命中；日志无新访问；`ps`、`ss -antp` 无异常外联/进程。
5. 提交：按 AWD 平台要求提交 flag/修复说明；证据含 hash、路径、时间线、访问日志、清理命令输出。

## 四、答题要点
按 mtime + 特征 grep 定位 → 复制样本+哈希+日志留证（先不删）→ 确认功能/入口/持久化 → 清除+修漏洞+改密 → 全盘复扫+日志复核 → 提交 flag 与证据。
