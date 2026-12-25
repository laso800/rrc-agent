# 工具清单（Agent 可用工具登记）

> 作用：告诉 Agent「系统有哪些工具、在哪、怎么调用」，避免它到处 `where` 瞎找。
> 维护：每装/移一个工具，往这里加一行，并把关键项同步进 `agent/profiles.py` 的「工具告知」。

## ✅ 已统一到 Tool 目录（便携工具，已移动）

路径都在 `D:\Rapid Response Collective Agent\Tool\` 下（2026-11-17 经 tools_selftest.py 实测修正）：

| 工具 | 相对路径 | 调用方式 | 状态 |
|---|---|---|---|
| yafu | `Tool\yafu-1.34\yafu-x64.exe` | `yafu-x64.exe "factor(N)"` | ✅ 实测可跑 |
| exiftool | `Tool\exiftool-13.59_64\exiftool(-k).exe` | `exiftool(-k).exe <文件>`（注意 exe 名带括号和 -k） | ✅ 实测可跑（v13.59） |
| sqlmap | `Tool\sqlmap\` | `python sqlmap.py --batch -u URL`（**必须加 --batch**，否则等按键挂起） | ✅ 实测可跑（1.10.11） |
| RsaCtfTool | `Tool\RsaCtfTool\` | 先 `set PYTHONPATH=Tool\RsaCtfTool\src` 再 `python -m RsaCtfTool ...` | ✅ 实测可跑（新版包结构） |
| dirsearch | `Tool\dirsearch\` | `python dirsearch.py -u URL` | ✅ 实测可跑 |
| StegSolve | `Tool\StegSolve-1.4.jar` | `java -jar StegSolve-1.4.jar`（GUI，Agent 不直接调） | ✅ jar 在、java 可用 |
| binwalk | `Tool\binwalk-master\` | ⚠️ **暂不可用**：这是 binwalk v3（Rust 源码），本机无 cargo 未构建；走 Docker 沙箱（forensics 镜像含 binwalk） | ⚠️ 源码未构建 |
| hayabusa | `Tool\hayabusa-4.4.0-win-x64\hayabusa-4.4.0-win-x64.exe` | `hayabusa.exe csv-timeline -d <目录> -o out.csv`（Windows 事件日志分析） | ✅ 实测可跑（v4.4.0，2026-11-17 下载预编译版） |
| Ghidra | `Tool\ghidra_12.2_PUBLIC\ghidra_12.2_PUBLIC\ghidraRun.bat` | GUI 逆向，需 JDK（本机 Java 26 ✅） | ✅ 已解压（注意多一层目录） |
| CFR | `Tool\cfr\cfr-0.152.jar` | `java -jar Tool\cfr\cfr-0.152.jar <class/jar> > out.java`（Java 反编译） | ✅ 实测可跑（0.152） |
| nmap | （本机无） | 走 Docker 沙箱（沙箱内有 nmap 7.94） | ✅ 沙箱 |

## ✅ 系统安装类（留在原处，勿移动）

| 工具 | 路径 | 用途 | 状态 |
|---|---|---|---|
| SageMath 9.3 | `C:\Users\ZhuanZ\AppData\Local\SageMath 9.3` | 数论、因子分解 | ✅ 实测可跑。调用：`runtime\bin\bash.exe -l -c '"/opt/sagemath-9.3/local/bin/sage" -c "..."'`（注意 Sage 语法挑剔，优先 sympy/yafu） |
| Wireshark / tshark | `D:\jisuanjiwangluo\Wireshark\` | 流量抓包分析 | ✅ tshark 4.6.4 实测可跑 |
| 010 Editor | `D:\010 Editor\` | 十六进制编辑（GUI） | ✅ 存在 |
| Ghidra | `Tool\ghidra_12.2_PUBLIC\ghidra_12.2_PUBLIC\ghidraRun.bat`（便携） | 逆向（GUI，需 JDK，本机 Java 26 ✅） | ✅ 已解压 |

## ✅ Python 库

gmpy2 · pycryptodome · sympy · z3-solver · volatility3 · openai · python-dotenv · requests · gmssl · pymysql · flask · PyJWT · psycopg2 · redis · paramiko（`import` 即可；项目 `.venv` 已装，2026-11-26 实测）

## ✅ 人用工具（GUI，Agent 不直接调）

| 工具 | 路径 | 用途 |
|---|---|---|
| RSATool2v17 | `C:\Users\ZhuanZ\Desktop\RSATool2v17.exe` | RSA 手动计算 |

## ✅ Docker

- docker 29.9.3 可用；镜像 `ctf-sandbox:base` **当前不存在**（需重新 `docker build -t ctf-sandbox:base sandbox/`，2026-11-17 实测）
- 沙箱内含：nmap 7.94 / gdb / pwntools / z3 / pycryptodome / requests

## ⬇️ 待下载（记着，你有空再下）

- **nmap** Windows 版（可选，Docker 沙箱已有）
- **hayabusa 预编译 release**（应急日志分析，源码版需 Rust 构建）
- **Ghidra 重装**（逆向 GUI，或走 Docker 沙箱 radare2）

## 说明

- 便携工具已统一到 `Tool`，系统安装类留原处（移动会破坏依赖）。
- AI 安全靶场/工具源码在 `reference/AI-Security/`（PwnzzAI/AIGoat/Agentic GOAT/PyRIT/garak/modelscan/fickling/AgentDojo 等）；信创资料在 `reference/XinChuang/`。
- 本清单 2026-11-17 经 `src/tools_selftest.py` 逐项实测修正；2026-11-26 增补 CFR/AI/信创/venv 依赖。以后工具变动后跑一遍自检并更新本清单。
- SQL Server / MySQL / MATLAB / CrypTool 等低频工具不登记。
