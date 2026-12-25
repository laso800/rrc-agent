# Playbook 操作卡（离线人工/AI 辅助）

> 用途：把高频题型的「识别 → 检查 → 完整命令/代码 → 判据 → 分支」固化成可复制的手册。
> 适用：有内网、无外网；先 playbook，后本地模型。
> 仅限授权比赛/靶场；默认只读/只检查，fix 前备份。

## 目录

| 方向 | 文件 | 内容 |
|---|---|---|
| AI 安全 | `ai/01-prompt-injection.md` | 提示注入/越狱探测、编码变形、system prompt/flag 提取 |
| AI 安全 | `ai/02-model-supply-chain.md` | pickle/.pth 模型扫描、权重隐写、torch 安全加载 |
| AI 安全 | `ai/03-agent-mcp-security.md` | Agent 目标劫持/工具滥用/MCP 投毒检查 |
| AI 安全 | `ai/04-indirect-rag-injection.md` | 网页/文件/RAG 间接注入 |
| AI 安全 | `ai/05-ai-infra-cve.md` | Ollama/Langflow/Gradio/vLLM/Dify/ComfyUI 等 CVE |
| AI 安全 | `ai/06-guardrail-output.md` | 护栏绕过 + 输出处理不当（XSS/SQLi/RCE/外带） |
| AI 安全 | `ai/07-data-model-poisoning.md` | RAG/向量/模型投毒与后门 |
| AI 安全 | `ai/08-rag-vector-security.md` | RAG/向量库越权、嵌入反转、投毒 |
| AI 安全 | `ai/09-model-extraction-adversarial.md` | 模型窃取、对抗样本、后门检测 |
| AI 安全 | `ai/10-memory-context-poisoning.md` | 长期记忆/上下文投毒 |
| 信创 | `xinchuang/01-kylin-openeuler-hardening.md` | 麒麟/openEuler 基线加固检查 |
| 信创 | `xinchuang/02-dameng-tongweb-check.md` | 达梦默认口令/策略 + TongWeb 反序列化检查 |
| 信创 | `xinchuang/03-sm4-reverse.md` | 国密 SM4 识别/逆向/解密完整代码 |
| 信创 | `xinchuang/04-go-jni-java-reverse.md` | Go/JNI/Java 逆向 |
| 信创 | `xinchuang/05-linux-log-forensics.md` | Linux 日志取证/时间线 |
| 信创 | `xinchuang/06-custom-traffic.md` | 自定义协议/AES-CTR/VM 流量还原 |
| 信创 | `xinchuang/07-windows-hayabusa-ir.md` | Windows evtx/Hayabusa 应急时间线 |
| 信创 | `xinchuang/08-domestic-database.md` | 达梦/金仓/openGauss/OceanBase/TiDB |
| 信创 | `xinchuang/09-domestic-middleware.md` | TongWeb/BES/Apusic/InforSuite |
| 信创 | `xinchuang/10-linux-privesc-container.md` | Linux 提权/容器逃逸 |
| 信创 | `xinchuang/11-guomi-sm2-sm3-sm9.md` | SM2/SM3/SM9/ZUC |
| AWD | `awd/01-opening-defense.md` | 开场 10 分钟防守清单 |
| AWD | `awd/02-webshell-hunt.md` | WebShell 查杀/入口定位 |
| AWD | `awd/03-batch-flag.md` | 批量读 flag/去重/提交 |
| AWD | `awd/04-traffic-analysis.md` | 抓攻击流量/找 payload/封 IP |
| AWD | `awd/05-webshell-advanced.md` | 内存马/配置文件/不死马 |
| AWD | `awd/06-hardening-patches.md` | Web/中间件/DB/系统加固补丁 |
| AWD | `awd/07-log-monitoring.md` | 日志监控/告警/阻断 |
| AWD | `awd/08-xinchuang-awd.md` | AWD 信创专项（Ollama/TongWeb/达梦/麒麟） |
| AWD | `awd/09-ai-service-defense.md` | AWD AI 服务防守（Ollama/Gradio/Jupyter/vLLM/MCP/flag 位置） |

## 操作卡模板

```markdown
# 题目类型
## 适用特征
## 前置检查
## 完整命令/代码
## 预期输出
## 判据/分支
## 常见坑
## 参考
```

## 使用建议

1. 先按「适用特征」判断是否匹配；不匹配就换 playbook。
2. 复制「完整命令/代码」，改目标地址/文件路径/参数。
3. 对照「预期输出」判断是否成功；失败走「判据/分支」。
4. 记录实际结果到题目日志；有效的新分支回写到 playbook。
5. 比赛现场默认只读/只检查；需要 fix/写入时先备份、确认范围。
