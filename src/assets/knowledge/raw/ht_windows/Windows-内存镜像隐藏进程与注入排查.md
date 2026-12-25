# Windows 内存镜像：隐藏进程、进程注入与异常外联排查

适用：Windows 应急/取证「内存镜像分析」「隐藏进程/注入」「外联型恶意代码」；CTF 内存取证题。

## 一、工具与准备
- **Volatility 3**（推荐）：`vol -f memory.raw windows.pslist` 等；Volatility 2：`vol.py -f memory.raw --profile=Win10x64_19041 pslist`。
- 先确认镜像信息：`vol -f memory.raw windows.info`（系统版本/构建）；保留镜像只读副本与 `sha256sum`。
- 常用插件：`windows.pslist`（活动进程链表）、`windows.psscan`（扫描池标签找隐藏/已退出进程）、`windows.pstree`、`windows.cmdline`、`windows.dlllist`、`windows.ldrmodules`、`windows.malfind`、`windows.netscan`、`windows.handles`、`windows.svcscan`、`windows.hashdump`、`windows.filescan`、`windows.registry.userassist`、`windows.cmdscan`、`windows.envars`。

## 二、排查步骤
1. **隐藏进程**：对比 `pslist` 与 `psscan`：
   - `psscan` 有、`pslist` 无 → 进程被从活动链表摘除（DKOM 隐藏）或已退出（看退出时间）；
   - `pstree` 中孤儿/父进程不一致；`cmdline` 为空或异常；`svcscan` 中服务可执行路径指向临时目录。
2. **注入/代码异常**：`malfind` 找 `PAGE_EXECUTE_READWRITE` 内存并含 MZ/PE 头的 VAD（可能注入代码/反射 DLL）；`dlllist` 看可疑 DLL 路径；`ldrmodules` 找未链接 DLL（unlinked）；`handles` 看异常对象/互斥量。
3. **外联**：`netscan` 列出 TCP/UDP 连接与监听，关注异常外网 IP/端口、不常见进程的连接；`svcscan` 看服务。
4. 结合用户态/注册表：`userassist`（GUI 程序执行记录）、`cmdscan`/`consoles`、`filescan`（临时目录的可疑文件）、`hashdump`（凭据是否被转储）。
5. 提取 IOC：进程名/PID/PPID、命令行、内存路径、DLL、远端 IP、落地文件路径、时间线（进程创建时间）。

## 三、判定与处置
- 典型结论：`psscan` 发现 `pslist` 无的 `svchost.exe`/随机名进程 + `malfind` 命中 RWX 注入 + `netscan` 连陌生 IP → 隐藏进程/注入/外联，结合 `cmdline`/`svcscan` 定位持久化。
- 留证：保存插件输出、内存偏移、进程/连接表、哈希；截图。清除需结合主机侧（终止进程、删服务/计划任务/启动项、隔离文件）。
- 答题模板：镜像信息 → pslist/psscan 对比（隐藏进程）→ malfind/dlllist（注入）→ netscan（外联）→ 时间线/IOC → 结论与处置。

## 四、注意
- 只读挂载/复制镜像，不污染原始证据；记录工具版本与命令；`vol3` 插件名随版本可用 `vol -f x.raw windows --help` 查看。
