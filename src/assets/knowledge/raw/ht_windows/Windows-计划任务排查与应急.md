# Windows 计划任务排查与应急（schtasks / 事件 4698）：随机任务名、临时目录脚本、持久化后门枚举

适用：Windows 应急「计划任务持久化」「schtasks 可疑任务定位」；等保「入侵防范」。

## 一、快速枚举
```powershell
# 列出所有任务（含路径/状态/下次运行/作者）
schtasks /query /fo LIST /v
Get-ScheduledTask | Select-Object TaskPath,TaskName,State,Author | Format-Table -AutoSize
# 可疑动作：执行 powershell/cmd/wscript/mshta/rundll32/regsvr32/wmic/curl/bitsadmin 等
Get-ScheduledTask | Where-Object { $_.Actions.Execute -match 'powershell|cmd\.exe|wscript|cscript|mshta|rundll32|regsvr32|wmic|curl|bitsadmin|\\Temp\\|\\AppData\\|ProgramData' } |
  ForEach-Object { $_.TaskPath + $_.TaskName + ' => ' + ($_.Actions | ForEach-Object { $_.Execute + ' ' + $_.Arguments }) }
# 隐藏任务 / 以 SYSTEM 运行 / 最近修改
Get-ScheduledTask | Where-Object { $_.Settings.Hidden -or $_.Principal.UserId -match 'SYSTEM|Administrator' } | Select TaskPath,TaskName,State
Get-ScheduledTask | Get-ScheduledTaskInfo | Sort-Object LastRunTime -Descending | Select-Object -First 15
# 导出 XML 查细节（作者、触发器、动作、隐藏标志）
Export-ScheduledTask -TaskName '<name>' -TaskPath '<path>'
schtasks /query /tn "<任务全路径>" /xml
```
- 文件/注册表位置：`C:\Windows\System32\Tasks\`（任务 XML）、`C:\Windows\Tasks\`；注册表 `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Schedule\TaskCache\Tree`、`\Tasks`。
- 事件日志：Security **4698**（创建计划任务）、4699 删除、4700 启用、4702 更新；TaskScheduler 运营日志 **106**（注册）、**200/201**（动作开始/完成）、**129**（新任务）。
  ```powershell
  wevtutil qe Security /q:"*[System[(EventID=4698)]]" /f:text /c:20
  Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4698} -MaxEvents 20 | Format-List TimeCreated,Message
  Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-TaskScheduler/Operational'; Id=106,200,201} -MaxEvents 30
  ```
- 可疑特征：任务名仿系统（`Microsoft\Windows\...` 但作者/路径不对）；`SYSTEM` 运行；动作带 `-enc`/`-e` base64、`IEX`、`DownloadString`、`mshta http`、`regsvr32 /s /n /u /i:http... scrobj.dll`、`rundll32 javascript:`、`wmic process call create`；触发器每分钟/登录/空闲；指向 `%TEMP%`、`%APPDATA%`、`ProgramData` 下脚本；`Hidden=true`。

## 二、确认与留证
1. `Export-ScheduledTask`/`schtasks /query /xml` 导出任务 XML 保存；记录注册时间（4698）、任务名、路径、作者、动作、触发器、运行账号。
2. 复制 `Actions.Execute` 指向的脚本/二进制到隔离目录，`Get-FileHash -Algorithm SHA256`；`stat` 时间。
3. 查 106/200/201 事件确认**是否实际执行**及执行时间；查子进程/网络（Sysmon 1/3/11 事件、防火墙）。
4. 查同源持久化：Run/RunOnce 注册表、启动文件夹、服务（7045）、WMI Event Subscription、`schtasks` 其他项。

## 三、处置
```powershell
Disable-ScheduledTask -TaskName '<name>' -TaskPath '<path>'
Unregister-ScheduledTask -TaskName '<name>' -TaskPath '<path>' -Confirm:$false
```
- 先停用再删除；隔离 payload；删注册表/文件残留；若反复出现查父进程/其他持久化；清除后复核 `Get-ScheduledTask`、`schtasks`、4698 无新事件。
- 加固：最小权限运行任务；限制创建计划任务的权限；启用 Sysmon/审计策略（4688 命令行、4698）；EDR 告警规则覆盖 mshta/regsvr32/enc。

## 四、答题要点
枚举（`schtasks /query /v`、`Get-ScheduledTask`）→ 筛可疑动作/隐藏/SYSTEM/近期修改 → 事件 4698 + TaskScheduler 106/200 确认创建与执行 → 导出 XML/哈希留证 → 停用删除 + 清 payload + 查同源持久化 + 复核。
