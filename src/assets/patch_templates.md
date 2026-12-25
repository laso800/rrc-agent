# AWD 加固补丁模板（防御核心，赛前预制）

> 用途：AWD 开局/发现漏洞后，快速定位修复点。每条是「漏洞 → 最小改动加固」。

## 1. SQL 注入
- 现象：`id=1'` 报错 / `union select` 出数据
- 加固：字符串拼接 SQL 改为参数化（PDO prepare / mysqli prepare）；
  或对输入 `addslashes` / `mysqli_real_escape_string`。
- 最小补丁示例（PHP）：`$id = intval($_GET['id']);`（对整型参数强转）

## 2. 文件上传
- 现象：可上传 .php / 双扩展名绕过
- 加固：白名单后缀（只允许图片/文档）；上传目录禁执行（.htaccess: `php_flag engine off`）；
  文件重命名随机名，去掉用户可控路径。

## 3. 命令注入
- 现象：`ping=127.0.0.1;id` 执行成功
- 加固：过滤 shell 元字符（`; & | ` $ > < ( )`）；用参数数组代替字符串拼接
  （Python: `subprocess.run([...])`；PHP: `escapeshellarg`）。

## 4. 一句话木马（查杀 + 清除）
- 查杀：扫描 `eval/assert/system/base64_decode` 等危险函数（已封装 `agent/awd.py` 的 scan_webshells）
- 清除：删除木马文件 + 检查最近修改文件（`agent/ir.py` 的 file_timeline）

## 5. 弱口令
- 加固：批量改密码（SSH/数据库/后台）；禁用不必要账户；限制登录来源。

## 6. 权限收紧
- 上传/缓存目录设只读；数据库账户最小权限；关掉危险 PHP 函数（disable_functions）。

## 7. 文件包含（LFI）
- 现象：`page=../../etc/passwd`
- 加固：白名单限定可包含文件；禁用用户可控的 include 路径。
