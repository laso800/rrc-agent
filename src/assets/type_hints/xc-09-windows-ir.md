---
id: xc-windows-ir
title: 数字中国 决赛 Windows 日志应急与 Hayabusa 时间线
kind: xinchuang
triggers: Windows 应急、EVTX、evtx、Hayabusa、wevtutil、Security.evtx、Sysmon、PowerShell 日志、RDP 登录、7045、4698、4688、4624、4625、1102、日志清除、USN Journal、Prefetch、入侵时间线
---
# 题型卡 · 数字中国 决赛 Windows 日志应急与 Hayabusa 时间线

## 1. 识别信号
- 线索：Windows 镜像、Security/System/Application.evtx、Sysmon、PowerShell 日志、RDP、Defender、Hayabusa/wevtutil/Get-WinEvent，要还原登录/提权/执行/持久化/横向/清日志时间线。
- 关键事件：4624 登录成功(2 交互/3 网络/10 RDP)、4625 失败、4672 特权、4688 进程创建、7045 服务安装、4698 计划任务、4103/4104 PowerShell、1102 清日志、4720 建号、4728/4732 加组、4781 改名；
    RDP 21 成功/24 断开/1149 认证成功。
- 常见问题：最早失陷/攻击者 IP/恶意账号/执行命令/落地文件/持久化/外联，常要时间线表、证据行、结论、整改。
- 先确认时区/通道/审计：4688 无命令行、PowerShell 无 4104 可能是审计未开，需其他日志/文件补，不能判“无攻击”。

## 2. 先读源码/题面，取本题参数
- 证据路径/形态：离线 EVTX 目录、磁盘镜像或活机；只读副本，$OUT 只写输出。
- 主机/时间窗/时区：TimeCreated UTC/本地偏移、Get-TimeZone/镜像配置、题面起止时间。
- 关注对象/工具/输出：题面账号/IP/进程/告警作 IOC 起点；Hayabusa 可执行/规则目录/版本先 help csv-timeline；输出格式与列名以题面为准。

## 3. 解题链条（可复用）
1. 固定证据：记采集时间、主机名、时区、sha256sum/大小；离线只读副本、活机先导出，绝不 Clear-EventLog/wevtutil cl。
2. 盘点/导出：找 *.evtx、归档、Sysmon、PowerShell、RDP、任务计划、Defender；
    活机 wevtutil el 列通道，wevtutil epl "<通道>" "$OUT\<通道>.evtx"；原始日志在 C:\Windows\System32\winevt\Logs。
3. 总时间线：& "$HAYABUSA" help csv-timeline；& "$HAYABUSA" csv-timeline -d "$LOG_DIR" -o "$OUT\timeline.csv"；
    路径 Tool\hayabusa-4.4.0-win-x64\hayabusa-4.4.0-win-x64.exe；先看 CSV 表头/规则版本，列名与时间字段随版本变；工具结论回查原始 EVTX。
4. 原始事件：wevtutil qe "<通道>" /f:text /q:"*[System[EventID=4688]]"；
    python-evtx：from Evtx.Evtx import Evtx; with Evtx.Evtx(r"$EVTX_PATH") as log: for rec in log.records(): xml=rec.xml()，解 EventID/TimeCreated/Computer/EventData/Data；保留 RecordID 与原路径。
5. 登录/RDP：4624 看 Logon Type、来源 IP、工作站名、登录进程、时间区分攻击与运维；4625 看失败次数/来源；4672 特权；RDP 21/24/1149 对终端服务通道，与 4624 Type 10 交叉。
6. 执行/持久化：4688 父子进程、命令行、哈希、异常路径（%TEMP%、下载、PowerShell/cmd/wmic/certutil），命令行缺失查 Sysmon；7045 服务名/ImagePath/启动类型、4698 任务名/动作/触发器/运行账号，与磁盘/注册表/任务计划目录互证。
10. 串联时间线：初始访问/登录→提权/账号组变更→进程执行→落地文件→服务/计划任务持久化→横向/RDP/共享→外联或清理；
    每条写时间（统一时区）、主机、用户、来源 IP/工作站、进程/服务/任务、结果、原始证据位置（通道+RecordID/文件）。
11. 补证/缺口：1102 或断档记时间与执行者，补查其他通道、USN Journal（fsutil usn readjournal <盘符>:）、Prefetch、ConsoleHost_history.txt、注册表 SAM 键修改时间、Web 日志。
12. 报告/处置：结论表、完整时间线、IOC、整改建议；关键结论至少原始 EVTX 字段或两个独立来源；活机先只读保存进程/服务/计划任务/账号证据，再按授权隔离/封禁/改口令，不先删文件或清日志。

## 4. 复用边界（相似题怎么套）
- 按本题重读：日志目录/通道集合、时区、时间窗、审计策略、Hayabusa 版本/列名、目标账号/主机/IP、原始字段、问题与输出格式。
- 变体：Linux 用 auth/audit/journald；内存/注册表/PE/流量各走工具链；单个 4624 不编完整入侵链；域环境看域控/域账号事件；找 flag 先定位时间窗/账号/事件再扩展，不只交大 CSV。

## 5. 常见坑
- EVTX 与 CSV 时间时区可能不同，先统一保留原值；只跑 Hayabusa 不读原日志（规则未覆盖/列名变会漏误）。
- 4624 不代表被入侵，要看 Logon Type/账号/来源/登录进程/时间/后续；4625 看频率与来源；4688 无命令行、4104 缺失常是采集限制。
- RDP 21/24/1149 分属不同通道；4728 全局组、4732 本地组不同，4781 改名非新建要追 SID；1102 不必然恶意，需结合执行者/时间/其他通道。
- 7045/4698 路径与动作可能编码含引号，只提取静态证据不执行；Import-Csv 先看真实表头，字段含逗号/换行依赖正确引号解析。
- wevtutil epl 通道名/文件锁可能失败，保留错误不删锁日志；只查 Security.evtx 会漏 Sysmon/PowerShell/RDP/任务计划；被清时找 USN/Prefetch/ConsoleHost/注册表时间。
- 报告只贴 EventID 不可复核；不泄露无关账号口令/个人信息；不把 Hayabusa Level 当最终定性。

## 6. 检索关键词（本仓库）
- search_skill("Windows 应急响应 EVTX Hayabusa 事件日志 时间线取证")、search_knowledge("Windows Hayabusa csv-timeline evtx 应急")、search_knowledge("Windows 日志清除 USN Journal Prefetch")、search_knowledge("RDP 1149 4624 4688 7045")
- 知识台搜「Hayabusa csv-timeline」「Evtx.Evtx record.xml()」「Windows 1102 日志清除」「7045 服务安装」「4698 计划任务」；
    playbook xinchuang/07-windows-hayabusa-ir.md；skill forensics/SKILL.md。
