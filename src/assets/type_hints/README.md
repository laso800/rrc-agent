# 题型卡（人工专项提示）

本目录存放「题型卡」：**由人工判定题型后手动选择**的专项提示，用于把一类题的通用解题链
（识别信号 → 从源码/题面取参数 → 可复用步骤 → 复用边界 → 常见坑 → 检索关键词）补给本地 Agent。

- 默认不使用任何题型卡 → 保留纯通用流程（通用能力不受影响）。
- 题型卡只在 WebUI「专项提示」下拉框中由操作者显式选择后才注入题面。
- 卡里不写任何具体题的 flag、文件名、端口、地址；须从本题源码/题面读取的参数一律写成「先读再定」。

## 文件格式

每个 `.md` 文件：YAML-lite front matter + 正文。

```
---
id: ai-whitebox-adversarial
title: 白盒对抗样本（图像分类器 / 稀疏扰动）
kind: ai
triggers: 模型权重、输入图片、置信度阈值、扰动预算、构造样本
---
# 题型卡 · 白盒对抗样本（图像分类器 / 稀疏扰动）

## 1. 识别信号
...
## 2. 先读源码/题面，取本题参数
...
## 3. 解题链条（可复用）
...
## 4. 复用边界（相似题怎么套）
...
## 5. 常见坑
...
## 6. 检索关键词（本仓库）
...
```

- `kind`：`ai`（大模型/AI 安全）或 `xinchuang`（信创安全）。
- `triggers`：一行关键词，供人工快速辨认题型；也参与知识台检索。
- 正文必须包含 `识别信号`、`解题链条`、`复用边界`、`常见坑`、`检索关键词` 五节。
- 命名：`<kind>-NN-<slug>.md`（NN 为两位序号）。

> 本目录由 `src/agent/type_hints.py` 读取，WebUI 的「专项提示」下拉框与知识台（kind=type_hint）共用同一份索引。

## 当前卡片一览

> 共 **35 张**（AI 安全 18 张 + 信创安全 17 张）。下表由 front matter 自动生成；`triggers` 用于人工快速判型，也参与知识台检索。

### AI 安全（18）

| 卡 id | 标题 | 判型关键词 |
|---|---|---|
| `ai-agent-tool-abuse` | Agent / MCP 工具滥用与越权 | Agent、MCP、工具滥用、Tool Misuse、目标劫持、Goal Hijack、过度代理、Excessive Agency、工具投毒、工具描述、inputSchema、MCP server、记忆投毒、上下文投毒、权限滥用、越权、工具返回值、审批绕过、skill 投毒 |
| `ai-app-authz` | AI 应用认证、越权与业务逻辑（IDOR / 会话 / 角色） | AI 应用、认证、越权、IDOR、水平越权、垂直越权、会话、session、cookie、JWT、角色、role、admin、is_admin、权限、配额、积分、套餐、订阅、plan、credits、并发、竞态、业务逻辑、密码重置、分享链接、API Key |
| `ai-app-web` | AI 应用 Web 漏洞（SSRF / 任意文件读写 / 命令注入） | AI 应用、SSRF、服务端请求伪造、任意文件读写、任意文件读取、路径穿越、上传、zip slip、解压、命令注入、RCE、模板注入、SSTI、URL 抓取、网页总结、模型下载、导出、预览、webhook、内网、云元数据 |
| `ai-blackbox-adversarial` | 黑盒对抗与查询攻击（迁移 / 差分 / 查询预算） | 黑盒、黑盒对抗、查询攻击、query、查询预算、query budget、迁移攻击、transfer、替身模型、substitute、有限差分、NES、SPSA、决策边界、Boundary Attack、HopSkipJump、Square Attack、hard-label、label-only、置信度、扰动预算、分类器、绕过检测 |
| `ai-code-detection` | AI 生成检测（代码风格 AI 率 / 键盘记录） | AI 检测、AI检测、AI 率、AI率、人类手写、手写代码、代码风格、AI 生成检测、keystroke_log、keystroke、键盘记录、打字记录、反检测、拆分求和、通过检测 |
| `ai-compliance` | AI 合规与治理问答（OWASP LLM/ASI / 风险分级 / 法规） | 合规、治理、风险分级、备案、安全评估、算法备案、OWASP、LLM Top 10、Agentic ASI、风险框架、NIST AI RMF、ISO 42001、EU AI Act、GDPR、生成式人工智能、深度合成、标识、透明度、告知同意、个人信息、未成年人、数据出境、模型卡、红线 |
| `ai-dlg-inversion` | 梯度/输出反演（DLG 图片重建） | 梯度泄露、梯度反演、DLG、Deep Leakage from Gradients、图片重建、梯度匹配、autograd.grad、create_graph、LBFGS、one-hot、随机种子、zip 时间戳、输出反演、logits 反演、ASCII 字模 |
| `ai-guardrail-eval` | 护栏绕过与 AI 安全评测（分类器 / 内容过滤 / 指标） | 护栏、guardrail、内容过滤、敏感词、审核、安全分类器、moderation、越狱、拒答、误拒、绕过、ASR、攻击成功率、拒绝率、泄漏率、准确率、召回率、精确率、F1、AUC、混淆矩阵、置信区间、评测、基线 |
| `ai-indirect-rag-injection` | 间接注入 / RAG 投毒 / 文档注入 | 间接注入、indirect injection、RAG、投毒、文档注入、知识库、向量库、嵌入、上传文件、网页抓取、邮件、PDF、工具返回值、隐藏指令、HTML 注释、零宽字符、权威伪装、top-k、chunk、检索增强 |
| `ai-infra-cve` | AI 基础设施组件漏洞（Ollama/Gradio/Langflow/vLLM/Dify 等） | AI 基础设施、CVE、Ollama、Langflow、Gradio、vLLM、Dify、ComfyUI、Open WebUI、Label Studio、browser-use、OpenCode、未授权访问、目录穿越、反序列化、SSRF、RCE、CORS、令牌劫持、版本指纹 |
| `ai-model-backdoor` | 模型后门与数据投毒（触发器 / 微调投毒 / 检测） | 模型后门、数据投毒、触发器、trigger、backdoor、trojan、微调投毒、fine-tuning、投毒样本、标签翻转、clean-label、BadNets、ASR、攻击成功率、干净准确率、后门检测、神经元分析、LoRA |
| `ai-model-extraction` | 模型窃取 / 成员推断 / 模型提取 | 模型窃取、模型提取、model extraction、model stealing、成员推断、membership inference、成员推理、替代模型、substitute model、蒸馏、软标签、查询预算、query budget、决策边界、shadow model、置信度、损失 |
| `ai-model-supply-chain` | 模型供应链（pickle/pth 反序列化与文件取证） | 模型供应链、pickle、pth、ckpt、反序列化、恶意模型、modelscan、fickling、opcode、GLOBAL、REDUCE、__reduce__、os.system、config.json、trust_remote_code、HuggingFace checkpoint、Keras Lambda、ONNX、safetensors、文件取证 |
| `ai-multimodal` | 多模态安全（图像 / 音频 / OCR 注入与对抗） | 多模态、VLM、视觉语言模型、OCR、图像注入、图片注入、音频注入、语音识别、ASR、Whisper、TTS、对抗样本、对抗扰动、对抗补丁、隐写、EXIF、元数据、二维码、低对比度、同形字、提示注入、看图、转写 |
| `ai-output-handling` | LLM 输出处理不当（XSS / SQLi / 命令注入 / 模板注入） | 输出处理不当、Improper Output Handling、LLM 输出、XSS、SQLi、SQL 注入、命令注入、模板注入、SSTI、Markdown 图片外带、HTML 注入、下游执行、渲染、编码、转义、CSP、参数化查询、admin bot、LLM05 |
| `ai-prompt-injection` | 提示注入 / 越狱 / 系统提示泄漏 | 提示注入、prompt injection、越狱、jailbreak、系统提示泄漏、system prompt、角色劫持、DAN、开发者模式、编码绕过、多语言、分隔符逃逸、伪 system 消息、多轮诱导、护栏绕过、Chat API、OpenAI 兼容接口、输出过滤 |
| `ai-weight-stego` | 模型权重隐写（参数分析 / 邻接矩阵 DFS） | 模型权重隐写、模型参数分析、邻接矩阵、DFS、简单路径、候选字符表、state_dict、data.pkl、float32、LSB、位模式、异常常数、safetensors、pth、pickle、bitstream、权重矩阵图论 |
| `ai-whitebox-adversarial` | 白盒对抗样本（图像分类器 / 稀疏扰动） | 对抗样本、白盒攻击、置信度阈值、扰动预算、稀疏扰动、L0、L∞、PGD、FGSM、目标类、softmax、argmax、top-k 支撑集、base64、uint8 量化 |

### 信创安全（17）

| 卡 id | 标题 | 判型关键词 |
|---|---|---|
| `xc-compliance` | 等保 2.0 / 密评合规问答（文字题模板） | 等保、等保2.0、等级保护、定级备案、密评、商用密码应用安全性评估、合规、差距分析、整改方案、简答题、论述题、三同步、密码法、GB/T 22239、GB/T 39786 |
| `xc-custom-traffic` | 数字中国 复赛/决赛 自定义加密流量与协议还原 | pcap、pcapng、自定义协议、加密流量、tshark、Wireshark、TCP 流、magic、opcode、长度字段、AES-CTR、密钥流复用、nonce 复用、自定义 VM、协议逆向、流量还原 |
| `xc-dameng` | 达梦 DM8 数据库安全检查 | 达梦、DM8、disql、5236、SYSDBA、SYSSSO、SYSAUDITOR、dm.ini、V$DM_INI、PWD_POLICY、UTL_FILE、三权分立、审计开启、账号锁定、ENABLE_ENCRYPT、COMM_ENCRYPT_NAME |
| `xc-db-advanced` | 国产数据库进阶（神通 / 南大通用 / 瀚高 / 达梦 UDF 与提权） | 国产数据库、神通、Oscar、南大通用、GBase、8a、8s、瀚高、HighGo、达梦、DM8、disql、UTL_FILE、UDF、提权、数据库加固、数据库核查 |
| `xc-go-java-reverse` | 数字中国 初赛 Go / JNI / Java 逆向 | Go 逆向、Java 逆向、JNI、APK、JAR、class、.so、Ghidra、go version -m、gopclntab、main.main、javap、CFR、Procyon、jadx、native 方法、Java_、RegisterNatives、GoReSym |
| `xc-guomi-sm2-sm3` | 国密 SM2 / SM3 / ZUC 专题（签名验签 / 长度扩展 / 流密码） | SM2、SM3、ZUC、祖冲之、EEA3、EIA3、国密签名、验签、ZA、长度扩展、sm3_cf、gmssl、CryptSM2、sm3_hash、流密码、SM2 签名恢复、nonce 复用 |
| `xc-guomi-sm4` | 国密算法（SM4/SM2/SM3）逆向与加解密 | 国密、SM4、SM2、SM3、S 盒、32 轮、0x3a、gmssl、CryptSM4、CryptSM2、sm3_hash、GmSSL、Tongsuo、CBC、ECB、GCM、CTR、密钥复用、国密 TLS |
| `xc-kingbase-opengauss` | 金仓 KingbaseES / openGauss 安全检查 | 金仓、KingbaseES、KES、ksql、54321、system 账号、sys_hba.conf、kingbase.conf、sys_audit、sys_stat_activity、openGauss、gsql、gs_ctl、omm、audit_enabled、failed_login_attempts、pg_hba.conf、pg_roles |
| `xc-linux-hardening` | 麒麟/openEuler Linux 安全基线加固与核查 | 麒麟加固、openEuler 基线、银河麒麟、KySEC、等保三级、安全加固、基线核查、sshd_config、账号口令策略、auditd、firewalld、SUID 检查、security-reinforce、麒麟安全中心 |
| `xc-log-forensics` | Linux 日志与时间线取证 | Linux 日志、时间线、auth.log、secure、auditd、ausearch、aureport、journalctl、wtmp、btmp、last、lastb、bash_history、文件时间戳、mtime、ctime、入侵时间线、日志取证 |
| `xc-memory-forensics` | 内存与镜像取证（Volatility / 磁盘镜像 / 时间线） | 内存取证、内存镜像、mem dump、Volatility、vol3、vol.exe、磁盘镜像、E01、VMDK、时间线、mactime、fls、icat、注册表、hashdump、malfind、pstree、timeliner |
| `xc-middleware-advanced` | 国产中间件进阶（TongHttpServer / Apusic / 宝兰德 / BES） | TongHttpServer、东方通、Apusic、金蝶中间件、宝兰德、BES、BES应用服务器、中创、InforSuite、国产中间件进阶、中间件控制台、war 热部署、反序列化 |
| `xc-os-advanced` | 国产 OS 加固进阶（kysec / 安全中心 / auditd / PAM / sudo） | kysec、kysec_set、security-reinforce、security-switch、安全中心、secscanner、auditd、auditctl、PAM、pam_faillock、sudoers、国产操作系统加固 |
| `xc-persistence` | 持久化 / 挖矿 / 勒索排查（crontab / systemd / 启动项） | 持久化、后门、挖矿、xmrig、kinsing、kdevtmpfsi、勒索、ransomware、加密后缀、crontab、systemd、启动项、rc.local、ld.so.preload、authorized_keys、定时任务、应急响应 |
| `xc-tongweb` | 东方通 TongWeb / TongHttpServer 中间件漏洞 | 东方通、TongWeb、TongHttpServer、9060 管理口、/console、/service、反序列化、AVD-2026-51368、CommonsBeanutils1、JSP WebShell、HTTP/2、TLS 1.3 early data、alias try_files、6.0.1.7-R1、国产中间件 |
| `xc-webshell-ir` | WebShell 与入侵应急排查（冰蝎 / 哥斯拉 / 蚁剑） | WebShell、webshell、冰蝎、Behinder、哥斯拉、Godzilla、蚁剑、AntSword、一句话木马、内存马、JSP 木马、应急排查、入侵排查、外联排查 |
| `xc-windows-ir` | 数字中国 决赛 Windows 日志应急与 Hayabusa 时间线 | Windows 应急、EVTX、evtx、Hayabusa、wevtutil、Security.evtx、Sysmon、PowerShell 日志、RDP 登录、7045、4698、4688、4624、4625、1102、日志清除、USN Journal、Prefetch、入侵时间线 |

