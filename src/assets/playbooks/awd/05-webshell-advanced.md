# AWD WebShell 进阶（内存马 / 配置文件 / 不死马）

## 适用特征

- 基础查杀找不到，但服务行为异常/对手仍能执行命令。
- 可能是内存马、`.user.ini`/`.htaccess`、图片马、JSP/ASPX、不死马。

## 前置检查

1. 备份站点/配置。
2. 记录当前进程/端口/文件基线。
3. 不要直接重启服务；先取证。
4. 确认框架/中间件版本。

## 配置文件型

```bash
find /var/www -name '.user.ini' -o -name '.htaccess' -o -name 'web.config' -ls 2>/dev/null
grep -RIlE 'auto_prepend_file|auto_append_file|AddType|SetHandler|php_value' /var/www 2>/dev/null
```

- `.user.ini` 的 `auto_prepend_file` 可自动包含恶意文件。
- `.htaccess` 可把图片当 PHP 执行。
- 检查是否被加入陌生路径/文件。

## 图片马 / 双扩展

```bash
find /var/www -type f \( -name '*.jpg' -o -name '*.png' -o -name '*.gif' \) -size +50k -ls 2>/dev/null
grep -RIlE '<\?php|Runtime\.getRuntime|ProcessBuilder|eval\(' /var/www --include='*.jpg' --include='*.png' 2>/dev/null
```

- 结合文件包含/解析漏洞利用。
- 不要只看扩展名。

## 内存马 / 无文件

- PHP：`php -r`、`assert`、`create_function`、`preg_replace /e`、`auto_prepend_file`。
- Java：Filter/Servlet/Listener/Agent/Valve 型内存马；查 `web.xml`、`class` 加载、JVM 参数。
- 查近期 class/jar 变化、JVM 启动参数、临时目录。
- 无法从文件确认时，重启服务/换干净容器，再观察是否复发。

```bash
ps aux | grep -Ei 'java|php-fpm|nginx|apache'
ls -la /tmp /var/tmp /dev/shm 2>/dev/null
find /var/www -name '*.class' -o -name '*.jar' -mmin -240 -ls 2>/dev/null
```

## 不死马

- 特征：`ignore_user_abort(true)`、`set_time_limit(0)`、循环写文件、`pcntl_fork`。
- 会删除后自动重建；只删文件不够。
- 处理：
  1. 找进程/父进程/启动方式；
  2. 停服务/换容器；
  3. 清 cron/systemd/启动脚本；
  4. 恢复干净代码；
  5. 改口令/密钥。

## JSP/ASPX 快速特征

```bash
grep -RIlE 'Runtime\.getRuntime|ProcessBuilder|defineClass|ClassLoader' /var/www --include='*.jsp' 2>/dev/null
grep -RIlE 'Assembly\.Load|ProcessStartInfo|Request\[|Execute\(' /var/www --include='*.aspx' 2>/dev/null
```

## 判据/分支

| 现象 | 下一步 |
|---|---|
| .user.ini/.htaccess 异常 | 删除/恢复，查写入入口 |
| 图片马 | 查文件包含/解析 |
| 内存马 | 重启/换容器，查 JVM/进程 |
| 不死马 | 杀进程/清启动项/换容器 |
| 反复复发 | 入口未堵，查上传/包含/弱口令 |

## 常见坑

- 只删文件不杀进程/清启动项 → 复发。
- 重启服务不等于清内存马；要换干净进程/容器。
- 误删框架配置 → 服务挂。
- 不取证 → 无法复盘。

## 参考

- `src/agent/awd.py`：`scan_webshells`、`is_suspicious`
- `src/assets/playbooks/awd/01-opening-defense.md`
- `src/assets/playbooks/awd/02-webshell-hunt.md`
