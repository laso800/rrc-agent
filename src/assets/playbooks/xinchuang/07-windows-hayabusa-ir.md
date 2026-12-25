# Windows 事件日志取证（Hayabusa）

## 适用特征

- 题目给 Windows 主机/evtx 日志/内存镜像，要求找入侵、横向、持久化、flag。
- 信创/应急响应中常见 Windows 终端与国产化混合环境。

## 前置检查

1. 确认日志目录/evtx 文件；复制只读分析。
2. 确认时间范围/时区。
3. 不要修改原始 evtx。
4. 可用 hayabusa 生成 CSV 时间线，再用 Excel/Python 筛选。

## Hayabusa 快速时间线

```bat
Tool\hayabusa-4.4.0-win-x64\hayabusa-4.4.0-win-x64.exe csv-timeline -d <日志目录> -o timeline.csv
```

- 先看 `help csv-timeline` 确认参数。
- 关注：登录、进程创建、服务安装、计划任务、PowerShell、WMI、LSASS、RDP、USB。

## 关键事件

| Event ID | 含义 |
|---|---|
| 4624/4625 | 登录成功/失败 |
| 4672 | 特权登录 |
| 4688 | 进程创建 |
| 7045 | 服务安装 |
| 4698 | 计划任务 |
| 4103/4104 | PowerShell 模块/脚本块 |
| 1102 | 日志清除 |
| 4720/4728/4732 | 账号/组变更 |

## 快速筛选

```powershell
# CSV 里筛关键字（按实际列名调整）
Import-Csv timeline.csv | Where-Object { $_.Details -match 'powershell|cmd|whoami|mimikatz|psexec' } | Select-Object -First 50
```

## 时间线

- 登录 → 执行 → 持久化 → 横向 → 外带。
- 关注：
  - 异常 IP/用户名/时间；
  - 新服务/计划任务；
  - PowerShell 编码命令；
  - 远程创建服务/计划任务；
  - 日志清除。

## 预期输出

- 攻击者 IP、账号、命令、持久化、横向路径、flag。

## 判据/分支

| 现象 | 下一步 |
|---|---|
| 暴力破解 | 找成功登录 |
| 新服务/任务 | 查二进制/命令 |
| PowerShell 编码 | base64 解码 |
| 日志清除 | 用其他日志/内存补 |
| 横向 | 查远程服务/共享/RDP |

## 常见坑

- evtx 被覆盖/清除；用内存/EDR/流量补。
- 时区不一致；统一时间。
- Hayabusa 规则版本不同；先看输出列。
- 不要直接改原始日志。

## 参考

- `Tool/hayabusa-4.4.0-win-x64/`
- `src/agent/ir.py`、`src/agent/troubleshoot.py`
- `src/assets/skills/xinchuang/SKILL.md`
